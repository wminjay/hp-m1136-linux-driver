from copy import deepcopy
import unittest
from unittest.mock import Mock, patch

from tools import scan_strip_reconnect as admission


BEFORE_BOOT = 'a' * 32
AFTER_BOOT = 'b' * 32
HELD = 'lock-acknowledged-release-unconfirmed'
LEASE = [6, 700]
TERMINAL = 1000


def kernel(message, *, realtime=1100, monotonic=40):
    return dict(MESSAGE='usb 1-1.3: ' + message, __REALTIME_TIMESTAMP=str(realtime),
                __MONOTONIC_TIMESTAMP=str(monotonic))


class StripReconnect(unittest.TestCase):
    def setUp(self):
        legacy = dict(LoadState='loaded', UnitFileState='enabled', Triggers='', TriggeredBy='', Job='')
        original = {unit: dict(legacy, ActiveState='active') for unit in admission.legacy.UNITS}
        units = {name: dict(unit, ActiveState='inactive') for name, unit in original.items()}
        units.update({name: dict(ActiveState='inactive', Job='') for name in admission.legacy.INDEPENDENT_UNITS})
        self.window = dict(schema='m1136-strip-recovery-evidence-v1', restoration_authorized=False,
                           package_sha256='c' * 64, child_sha256='d' * 64, address=5, boot_id=BEFORE_BOOT,
                           node_identity=[1, 2, 3], original_units=original, lease_identity=LEASE,
                           monotonic_usec=[10, 20, 30], terminal_journal_realtime_usec=TERMINAL)
        self.observed = dict(lease_identity=tuple(LEASE), lease_changed_usec=900, units=units,
                             address=6, boot_id=BEFORE_BOOT, census=dict(node_identity=(1, 4, 6, 999),
                             scan_port_identity=(7, 8), scan_interface_identity=(((7, 9), (7, 10), (7, 11)), None)))
        self.rows = [kernel('USB disconnect, device number 5', monotonic=35),
                     kernel('new high-speed USB device number 6 using dwc_otg')]
        self.configure_phase('scan')

    def configure_phase(self, phase, **fields):
        settings = phase == 'scan-settings'
        query = phase == 'scan-query'
        stage = 'qualification' if settings else 'capture'
        self.window.update(root_reported_pending_lease=phase, last_reported_intent=phase,
                           last_child_accepted_phase=None if settings else 'qualification',
                           qualification=None, capture=None)
        result = dict(result='scan-not-completed', scan_may_have_started=not settings and not query,
                      native_pending=False, local_closed=True, query_local_closed=True,
                      protocol_ownership='none' if query else HELD)
        self.window[stage] = dict(result, **fields)
        self.observed['lease_marker'] = (phase + '\n').encode()

    def verify(self, after=None):
        observer = Mock(side_effect=[self.observed, self.observed if after is None else after])
        with (patch.object(admission.legacy, 'current_boot_id', return_value=self.observed['boot_id']),
              patch.object(admission.legacy, 'kernel_connections', side_effect=lambda *args: iter(self.rows))):
            return admission.verify_reconnect(self.window, observe=observer)

    def test_all_three_retained_phases_with_genuine_post_failure_reconnect(self):
        for phase in ('scan-settings', 'scan-query', 'scan'):
            with self.subTest(phase=phase):
                self.configure_phase(phase)
                result = self.verify()
                self.assertEqual(result['retained_phase'], phase)
                self.assertEqual(result['connection'], dict(boot_id=BEFORE_BOOT, attached_monotonic_usec=40))
                self.assertFalse(result['restoration_authorized'])

    def test_unknown_or_open_host_context_never_admits(self):
        for update in (dict(native_pending=True), dict(local_closed=False), dict(query_local_closed=False)):
            with self.subTest(update=update):
                self.configure_phase('scan', **update)
                with self.assertRaisesRegex(ValueError, 'settled local host context'):
                    self.verify()
        self.window['capture'] = None
        with self.assertRaisesRegex(ValueError, 'settled local host context'):
            self.verify()

    def test_inspection_without_terminal_file_time_or_lease_inode_is_ineligible(self):
        for field in ('terminal_journal_realtime_usec', 'lease_identity'):
            with self.subTest(field=field), patch.dict(self.window, {field: None}):
                with self.assertRaisesRegex(ValueError, 'Terminal strip journal time and pinned lease identity'):
                    self.verify()

    def test_requires_exact_retained_marker_inode_and_idle_states(self):
        for key, value in (('lease_marker', b'scan-query\n'), ('lease_identity', (6, 701)),
                           ('lease_changed_usec', TERMINAL + 1)):
            with self.subTest(key=key):
                altered = dict(self.observed, **{key: value})
                with self.assertRaisesRegex(ValueError, 'retained strip lease changed'):
                    self.verify(after=altered)
        for field, value in (('ActiveState', 'active'), ('Job', 'start')):
            after = deepcopy(self.observed)
            after['units']['m1136-cupsd.service'][field] = value
            with self.assertRaisesRegex(ValueError, 'must be idle'):
                self.verify(after=after)
        after = deepcopy(self.observed)
        after['units']['cups.service']['UnitFileState'] = 'disabled'
        with self.assertRaisesRegex(ValueError, 'configuration changed'):
            self.verify(after=after)

    def test_does_not_relabel_retained_phase_or_require_start_for_failed_lock(self):
        self.configure_phase('scan', scan_may_have_started=False, protocol_ownership='possible')
        self.assertEqual(self.verify()['retained_phase'], 'scan')
        self.window['last_reported_intent'] = 'scan-query'
        with self.assertRaisesRegex(ValueError, 'does not match the last reported intent'):
            self.verify()

    def test_rejects_reconnect_before_terminal_and_same_connection(self):
        self.rows[-1] = kernel('new high-speed USB device number 6 using dwc_otg', monotonic=25)
        with self.assertRaisesRegex(ValueError, 'postdate the stopped window'):
            self.verify()
        self.observed['address'] = self.window['address']
        with self.assertRaisesRegex(ValueError, 'original USB connection'):
            self.verify()

    def test_inflight_detach_needs_native_no_device_and_later_attachment(self):
        self.rows[0] = kernel('USB disconnect, device number 5', realtime=800, monotonic=15)
        with self.assertRaisesRegex(ValueError, 'No current detach'):
            self.verify()
        self.configure_phase('scan', transport_backend_error='native:-10;libusb:-4;release:0')
        self.assertEqual(self.verify()['new_address'], 6)
        self.configure_phase('scan-settings', transport_backend_error='native:-10;libusb:-4;release:0')
        with self.assertRaisesRegex(ValueError, 'No current detach'):
            self.verify()

    def test_reboot_alone_fails_but_later_identified_disconnect_and_attach_pass(self):
        self.observed['boot_id'] = AFTER_BOOT
        self.rows = [kernel('new high-speed USB device number 7 using dwc_otg', realtime=1001, monotonic=12),
                     kernel('New USB device found, idVendor=03f0, idProduct=042a,', monotonic=13),
                     kernel(f'SerialNumber: {admission.legacy.USB_SERIAL}', monotonic=14)]
        with patch.object(admission.legacy, 'rotated_usb_history', return_value=[]):
            with self.assertRaisesRegex(ValueError, 'No current detach'):
                self.verify()
        self.rows.extend([kernel('USB disconnect, device number 7', monotonic=15),
                          kernel('new high-speed USB device number 6 using dwc_otg'),
                          kernel('New USB device found, idVendor=03f0, idProduct=042a,', monotonic=41),
                          kernel(f'SerialNumber: {admission.legacy.USB_SERIAL}', monotonic=42)])
        self.assertEqual(self.verify()['connection']['boot_id'], AFTER_BOOT)

    def test_final_census_rejects_replacement_and_allows_ctime_change(self):
        after = deepcopy(self.observed)
        after['census']['node_identity'] = (1, 4, 6, 1001)
        self.assertEqual(self.verify(after=after)['new_address'], 6)
        after['census']['scan_port_identity'] = (7, 200)
        with self.assertRaisesRegex(ValueError, 'Host state changed'):
            self.verify(after=after)
