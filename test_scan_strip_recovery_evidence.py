import hashlib
from pathlib import Path
import tempfile
import unittest

import test_scan_strip_once as modeled
from driver_reimplementation.scanner_capture_profile import GRAY_1200_STRIP
from tools import scan_strip_recovery_evidence as evidence
from tools.scan_capture_package import encoded
from tools.scan_strip_package import TEMPLATE_PIN


STRIP = GRAY_1200_STRIP
PACKAGE = 'a' * 64
IDENTITY = dict(boot_id='b' * 32, address=5, node_identity=[6, 140, 48387, 1234],
                port_identity=[18, 21298], interface_identity=[[[18, 2], [18, 3], [18, 4]], None])


def events(*records):
    return [dict(sequence=index, event=event, **fields) for index, (event, fields) in enumerate(records)]


def phase(profile, *, pending=False, released=False, started=False, configuration=False):
    return dict(plan=dict(profile=profile, settings_sha256=STRIP.set_sha256, template_sha256=TEMPLATE_PIN),
                result='scan-cancelled-and-closed' if released else 'scan-not-completed',
                protocol_ownership='none' if released else 'lock-acknowledged-release-unconfirmed',
                scan_may_have_started=started, native_pending=pending, local_closed=not pending,
                query_local_closed=True, manifest_sha256='c' * 64,
                configuration_only=configuration, configuration_complete=configuration and released)


class StripRecoveryEvidence(unittest.TestCase):
    def setUp(self):
        self.identity = dict(IDENTITY)
        self.connection = ('connection', dict(boot_id=IDENTITY['boot_id'], node_identity=IDENTITY['node_identity'][:3],
                                               port_identity=IDENTITY['port_identity']))
        self.begin = [self.connection, ('qualification-intent', {})]
        self.qualified = self.begin + [('qualification-return', {}),
                                       ('qualification-verified', dict(classification=evidence.ACKNOWLEDGED))]
        self.child = dict(schema='m1136-strip-child-v1', profile=STRIP.capture, address=5,
                          template_sha256=TEMPLATE_PIN, library_sha256='d' * 64, output='/synthetic/scan-strip-run',
                          classification='unknown-ownership', events=events(*self.begin), qualification=None,
                          capture=None, error=dict(type='ValueError', message='synthetic evidence'))

    def inspect(self, *, code=4, pin=PACKAGE, child_pin=None, extra=(), paused=None, stderr=b'',
                lease_identity=None, stopped_fields=None):
        raw = encoded(self.child)
        child_hash = hashlib.sha256(raw).hexdigest()
        units = {unit: dict(ActiveState='inactive' if unit == 'airsaned.service' else 'active', Job='')
                 for unit in evidence.UNITS}
        begin = dict(self.identity, package_sha256=PACKAGE, units=units)
        stopped = dict(child_spawned=True, pending_lease='scan-settings')
        if lease_identity is not None:
            begin['lease_identity'] = lease_identity
            stopped.update(lease_identity=lease_identity, spawn_attempted=True, monotonic_usec=30)
        stopped.update(stopped_fields or {})
        rows = events(('window-begin', begin),
                      ('stop-intent', dict(unit='cups.service')), ('stop-intent', dict(unit='cups.path')),
                      ('paused-census', self.identity if paused is None else paused),
                      ('child-spawn-intent', dict(monotonic_usec=10)),
                      ('child-wait-return', dict(returncode=code, stdout_bytes=len(raw), stderr_bytes=len(stderr),
                                                 monotonic_usec=20)),
                      *extra, ('window-stopped', stopped))
        journal = b''.join(map(encoded, rows))
        return evidence.inspect_receipts(journal, raw, stderr, package_sha256=pin,
                                         child_sha256=child_hash if child_pin is None else child_pin)

    def test_first_intent_does_not_claim_a_persisted_lease_or_authorize_restore(self):
        result = self.inspect()
        self.assertEqual((result['first_reported_intent'], result['last_reported_intent']), ('scan-settings', 'scan-settings'))
        self.assertIsNone(result['last_child_accepted_phase'])
        self.assertIsNone(result['qualification'])
        self.assertEqual(result['root_reported_pending_lease'], 'scan-settings')
        self.assertIs(result['restoration_authorized'], False)

    def test_configure_release_unconfirmed_is_distinct_from_failed_acquisition(self):
        self.child.update(events=events(*self.begin, ('qualification-return', {})),
                          qualification=phase(STRIP.configuration, configuration=True))
        result = self.inspect()
        self.assertEqual(result['last_reported_intent'], 'scan-settings')
        self.assertIsNone(result['last_child_accepted_phase'])
        self.assertFalse(result['qualification']['scan_may_have_started'])
        self.assertIsNone(result['capture'])

    def test_acquisition_query_then_possible_start(self):
        self.child.update(events=events(*self.qualified, ('capture-intent', {})),
                          qualification=phase(STRIP.configuration, released=True, configuration=True))
        result = self.inspect()
        self.assertEqual(result['last_reported_intent'], 'scan-query')
        self.assertEqual(result['last_child_accepted_phase'], 'qualification')
        self.assertEqual(result['last_child_accepted_classification'], evidence.ACKNOWLEDGED)
        self.child.update(events=events(*self.qualified, ('capture-intent', {}), ('capture-lock-intent', {}),
                                       ('capture-return', {})),
                          capture=phase(STRIP.capture, pending=True, started=True))
        result = self.inspect()
        self.assertEqual(result['last_reported_intent'], 'scan')
        self.assertTrue(result['capture']['scan_may_have_started'])
        self.assertTrue(result['capture']['native_pending'])
        self.assertFalse(result['restoration_authorized'])

    def test_rejects_wrong_pins_wait_and_connection(self):
        for kwargs in (dict(code=2), dict(pin='1' * 64), dict(child_pin='f' * 64), dict(stderr=b'failure'),
                       dict(paused=dict(self.identity, port_identity=[18, 54321])),
                       dict(extra=(('known-child-cleanup', {}),))):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.inspect(**kwargs)

    def test_usb_node_ctime_may_change_between_root_censuses(self):
        paused = dict(self.identity, node_identity=[*self.identity['node_identity'][:3], 9999])
        del paused['address']
        self.assertEqual(self.inspect(paused=paused)['last_reported_intent'], 'scan-settings')

    def test_rejects_capture_without_accepted_qualification_or_start_without_lock(self):
        self.child.update(events=events(*self.begin, ('capture-intent', {})))
        with self.assertRaisesRegex(ValueError, 'lacks accepted qualification'):
            self.inspect()
        self.child.update(events=events(*self.qualified, ('capture-intent', {}), ('capture-return', {})),
                          qualification=phase(STRIP.configuration, released=True, configuration=True),
                          capture=phase(STRIP.capture, started=True))
        with self.assertRaisesRegex(ValueError, 'START lacks capture lock intent'):
            self.inspect()

    def test_rejects_symlink_control_directory_before_reading_receipts(self):
        with tempfile.TemporaryDirectory() as temporary:
            control = Path(temporary) / 'root-control'
            control.symlink_to(temporary, target_is_directory=True)
            with self.assertRaises(OSError):
                evidence.inspect(control, package_sha256=PACKAGE, child_sha256='1' * 64)

    def test_recorded_reconnect_inputs_require_matching_lease_and_terminal_receipt(self):
        result = self.inspect(lease_identity=[1, 2])
        self.assertEqual(result['lease_identity'], [1, 2])
        self.assertEqual(result['monotonic_usec'], [10, 20, 30])
        for field, value in (('lease_identity', [1, 3]), ('spawn_attempted', False), ('monotonic_usec', 9)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.inspect(lease_identity=[1, 2], stopped_fields={field: value})

    def test_actual_child_receipt_for_missing_configuration_release(self):
        child = modeled.StripChild()
        child.setUp()
        self.addCleanup(child.doCleanups)
        code, self.child = child.execute(release=False)
        boot, node, port = modeled.IDENTITY
        self.identity.update(boot_id=boot, address=4, node_identity=list(node), port_identity=list(port))
        result = self.inspect(code=code)
        self.assertEqual(result['last_reported_intent'], 'scan-settings')
        self.assertEqual(result['qualification']['protocol_ownership'], 'lock-acknowledged-release-unconfirmed')
        self.assertFalse(result['restoration_authorized'])
