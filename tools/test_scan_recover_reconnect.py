"""Model retry boundaries without changing USB or service state."""
from contextlib import ExitStack, contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from driver_reimplementation.scanner_transport import ClaimResult, CloseResult, WriteResult
from driver_reimplementation.scanner_transport_simulation import ManualClock, ScriptedBackend
from driver_reimplementation.scanner_wire import WireHeader, MAGIC
from driver_reimplementation.usb_lease import UsbLease
from tools import scan_recover_reconnect as recovery, scan_reconnect_probe


class ScanProbeTests(unittest.TestCase):
    def test_runtime_requires_root_owned_readable_regular_files(self):
        with TemporaryDirectory() as directory:
            probe = Path(directory) / 'scan-reconnect-probe'
            library = probe.with_name('libscan_usb_linux.so')
            with patch.object(recovery, 'SCAN_PROBE', probe):
                with self.assertRaisesRegex(ValueError, 'runtime unavailable.*scan-reconnect-probe'):
                    recovery.require_scan_probe_runtime()
                probe.touch(mode=0o555)
                lstat = Path.lstat
                owner = 0

                def info(path):
                    return SimpleNamespace(st_mode=lstat(path).st_mode, st_uid=owner)

                with patch.object(Path, 'lstat', info):
                    with self.assertRaisesRegex(ValueError, 'runtime unavailable.*libscan_usb_linux'):
                        recovery.require_scan_probe_runtime()
                    library.symlink_to(probe)
                    with self.assertRaisesRegex(ValueError, 'Invalid SCAN recovery runtime.*libscan_usb_linux'):
                        recovery.require_scan_probe_runtime()
                    library.unlink()
                    library.touch(mode=0o644)
                    recovery.require_scan_probe_runtime()
                    owner = 1000
                    with self.assertRaisesRegex(ValueError, 'Invalid SCAN recovery runtime.*scan-reconnect-probe'):
                        recovery.require_scan_probe_runtime()
                    owner = 0
                    probe.chmod(0o775)
                    with self.assertRaisesRegex(ValueError, 'Invalid SCAN recovery runtime.*scan-reconnect-probe'):
                        recovery.require_scan_probe_runtime()

    def test_scan_marker_replaces_the_complete_query_marker(self):
        with TemporaryDirectory() as directory, (Path(directory) / 'lease').open('w+b') as stream:
            lease = UsbLease(stream.fileno())
            lease.begin('scan-query')
            self.assertEqual(os.pread(stream.fileno(), 32, 0), b'scan-query\n')
            lease.begin('scan')
            self.assertEqual(os.pread(stream.fileno(), 32, 0), b'scan\n')

    def test_probe_child_uses_scanner_service_groups_and_inherits_only_lease(self):
        account = SimpleNamespace(pw_uid=106, pw_gid=114)
        permissions = {'lp': SimpleNamespace(gr_gid=7), 'scanner': SimpleNamespace(gr_gid=112)}
        rejected = subprocess.CompletedProcess([], 2, b'', b'')
        with patch.object(recovery.pwd, 'getpwnam', return_value=account), patch.object(
                recovery.grp, 'getgrnam', side_effect=permissions.__getitem__), patch.object(
                recovery.subprocess, 'run', return_value=rejected) as child:
            with self.assertRaisesRegex(ValueError, 'scan lease retained'):
                recovery.require_scan_settings(6, 13)
        self.assertEqual(child.call_args.args[0][1:], ('--address', '6', '--lease-fd', '13'))
        self.assertEqual(child.call_args.kwargs['pass_fds'], (13,))
        self.assertEqual(child.call_args.kwargs['timeout'], 45)
        self.assertEqual((child.call_args.kwargs['user'], child.call_args.kwargs['group']), (106, 114))
        self.assertEqual(child.call_args.kwargs['extra_groups'], (7, 112))

    def test_parent_reports_known_stage_and_timeout(self):
        with patch.object(recovery.pwd, 'getpwnam', return_value=SimpleNamespace(pw_uid=106, pw_gid=114)), \
                patch.object(recovery.grp, 'getgrnam', return_value=SimpleNamespace(gr_gid=7)), \
                patch.object(recovery.subprocess, 'run') as child:
            cases = (
                (2, b'read\n', b'', 'settings reply read failed'),
                (2, b'close\n', b'', 'USB interface release unconfirmed'),
                (2, b'read\n', b'other output', 'after USB reconnect; scan lease retained'),
                (2, b'unexpected child output\n', b'', 'after USB reconnect; scan lease retained'),
                (0, b'read\n', b'', 'after USB reconnect; scan lease retained'),
            )
            for code, stdout, stderr, expected in cases:
                with self.subTest(code=code, stdout=stdout, stderr=stderr):
                    child.return_value = subprocess.CompletedProcess([], code, stdout, stderr)
                    with self.assertRaisesRegex(ValueError, expected):
                        recovery.require_scan_settings(6, 13)
            child.return_value = subprocess.CompletedProcess([], 0, b'', b'')
            recovery.require_scan_settings(6, 13)
            child.side_effect = subprocess.TimeoutExpired('probe', 45, output=b'partial child output')
            with self.assertRaisesRegex(ValueError, 'timed out after USB reconnect; scan lease retained'):
                recovery.require_scan_settings(6, 13)

    def verify(self, reply, *, trailing=b'', **script):
        clock = ManualClock()
        backend = ScriptedBackend(clock, incoming=reply, **script)
        backend.retained_spill = trailing
        backend.possibly_inflight = False
        self.backend = backend
        scan_reconnect_probe.verify_settings(backend, clock)

    def test_only_get_settings_is_submitted(self):
        reply = WireHeader((MAGIC, 6, 0, 0, 0, 100, 0, 0)).to_wire() + bytes(100)
        self.verify(reply)
        writes = [row[1] for row in self.backend.events if row[0] == 'write']
        self.assertEqual(writes, [WireHeader((MAGIC, 6, 0, 0, 0, 0, 0, 0)).to_wire()])
        self.assertEqual(self.backend.events[-1][0], 'close')

    def test_unusable_settings_or_uncertain_close_rejects_the_probe(self):
        reply = WireHeader((MAGIC, 6, 0, 0, 0, 100, 0, 0)).to_wire() + bytes(100)
        with self.assertRaisesRegex(scan_reconnect_probe.ProbeError, '^read$'):
            self.verify(b'')
        self.assertEqual(self.backend.events[-1][0], 'close')
        with self.assertRaisesRegex(scan_reconnect_probe.ProbeError, '^reply$'):
            self.verify(reply, trailing=b'x')
        with self.assertRaisesRegex(scan_reconnect_probe.ProbeError, '^close$'):
            self.verify(reply, closes=(CloseResult(False),))
        with self.assertRaisesRegex(scan_reconnect_probe.ProbeError, '^close$'):
            self.verify(b'', closes=(CloseResult(False),))

    def test_claim_and_write_faults_report_stage_without_further_io(self):
        with self.assertRaisesRegex(scan_reconnect_probe.ProbeError, '^claim$'):
            self.verify(b'', claims=(ClaimResult(None, False),))
        self.assertEqual([event[0] for event in self.backend.events], ['claim'])
        with self.assertRaisesRegex(scan_reconnect_probe.ProbeError, '^write$'):
            self.verify(b'', writes=(WriteResult(12),))
        self.assertEqual([event[0] for event in self.backend.events], ['claim', 'write', 'close'])
        with self.assertRaisesRegex(scan_reconnect_probe.ProbeError, '^write$'):
            self.verify(b'', writes=(WriteResult(None, settled=False),))
        self.assertEqual([event[0] for event in self.backend.events], ['claim', 'write'])


class KernelConnectionTests(unittest.TestCase):
    @contextmanager
    def journal(self, *events, boot_start=50):
        rows = [dict(MESSAGE=event, __REALTIME_TIMESTAMP=str(100 + index),
                     __MONOTONIC_TIMESTAMP=str(200 + index), _BOOT_ID='b' * 32)
                for index, event in enumerate(events)]
        with patch.object(recovery, 'command', return_value='\n'.join(map(json.dumps, rows))), \
             patch.object(recovery, 'current_boot_id', return_value='b' * 32), \
             patch.object(recovery, 'boot_started_usec', return_value=boot_start):
            yield

    def test_detach_must_follow_failed_scan(self):
        with self.journal('usb 1-1.3: USB disconnect, device number 6',
                          'usb 1-1.3: new high-speed USB device number 7 using dwc_otg'):
            with self.assertRaisesRegex(ValueError, 'No current detach'):
                recovery.reconnect(6, 7, 100)
            self.assertEqual(recovery.reconnect(6, 7, 99),
                             dict(boot_id='b' * 32, attached_monotonic_usec=201))

    def test_same_boot_no_device_window_accepts_active_detach_and_settled_reattach(self):
        with self.journal('usb 1-1.3: USB disconnect, device number 6', 'unrelated',
                          'usb 1-1.3: new high-speed USB device number 7 using dwc_otg'):
            expected = dict(boot_id='b' * 32, attached_monotonic_usec=202)
            self.assertEqual(recovery.reconnect(6, 7, 101, 'b'*32, (199, 201)), expected)
            for window in ((200, 201), (198, 199), (199, 202)):
                with self.subTest(window=window), self.assertRaisesRegex(ValueError, 'No current detach'):
                    recovery.reconnect(6, 7, 101, 'b'*32, window)

    def test_early_enumeration_invalidates_detach_during_failed_scan(self):
        with self.journal('usb 1-1.3: USB disconnect, device number 6',
                          'usb 1-1.3: new high-speed USB device number 7 using dwc_otg',
                          'usb 1-1.3: USB disconnect, device number 7',
                          'usb 1-1.3: new high-speed USB device number 8 using dwc_otg'):
            with self.assertRaisesRegex(ValueError, 'No current detach'):
                recovery.reconnect(6, 8, 101, 'b'*32, (199, 201))

    def test_window_uses_monotonic_bounds_only_for_verified_no_device(self):
        control = SimpleNamespace(name='root-control', lstat=lambda: SimpleNamespace(
            st_mode=stat.S_IFDIR | 0o700, st_uid=0))
        result = dict(result='scan-not-completed', native_pending=False, scan_may_have_started=True,
                      protocol_ownership='lock-acknowledged-release-unconfirmed')
        events = [dict(event='window-begin', units=dict.fromkeys(recovery.UNITS)),
                  dict(event='child-spawn-intent', address=6, boot_id='b'*32, monotonic_usec=199),
                  dict(event='child-wait-return', returncode=2, stderr_bytes=0, monotonic_usec=201),
                  dict(event='window-stopped', child_spawned=True)]
        for error, window in (('native:-7;libusb:-4;release:0', (199, 201)),
                              ('native:-7;libusb:-7;release:0', None), (None, None)):
            with self.subTest(error=error):
                raw = json.dumps(dict(result, transport_backend_error=error)).encode()
                events[2]['stdout_bytes'] = len(raw)
                log = '\n'.join(json.dumps(dict(row, sequence=index)) for index,row in enumerate(events)).encode()
                with patch.object(recovery, 'root_receipt',
                                  side_effect=[(raw, 100_000), (log, 101_000)]):
                    fact = recovery.inspect_window(control, hashlib.sha256(raw).hexdigest())
                self.assertEqual(fact[-1], window)

    def test_intervening_disconnect_invalidates_stale_attach(self):
        with self.journal('usb 1-1.3: USB disconnect, device number 6',
                          'usb 1-1.3: new high-speed USB device number 7 using dwc_otg',
                          'usb 1-1.3: USB disconnect, device number 7',
                          'usb 1-1.3: new high-speed USB device number 8 using dwc_otg'):
            with self.assertRaisesRegex(ValueError, 'No current detach'):
                recovery.reconnect(6, 7, 99)
            self.assertEqual(recovery.reconnect(6, 8, 99)['attached_monotonic_usec'], 203)

    def test_boot_enumeration_alone_cannot_recover_the_lease(self):
        with self.journal('usb 1-1.3: new high-speed USB device number 4 using dwc_otg',
                          recovery.USB_IDENTIFIERS, recovery.USB_SERIAL_EVENT, boot_start=100):
            with self.assertRaisesRegex(ValueError, 'No current detach'):
                recovery.reconnect(6, 4, 99)

    def test_boot_recovery_requires_the_matching_printer_before_and_after_detach(self):
        initial = 'usb 1-1.3: new high-speed USB device number 4 using dwc_otg'
        current = 'usb 1-1.3: new high-speed USB device number 6 using dwc_otg'
        detach = 'usb 1-1.3: USB disconnect, device number 4'
        identity = (recovery.USB_IDENTIFIERS, recovery.USB_SERIAL_EVENT)
        with self.journal(initial, *identity, detach, current, *identity, boot_start=100):
            expected = dict(boot_id='b'*32, attached_monotonic_usec=204)
            self.assertEqual(recovery.reconnect(6, 6, 99), expected)
            self.assertEqual(recovery.reconnect(6, 6, 99, 'a'*32), expected)
            with self.assertRaisesRegex(ValueError, 'No current detach'):
                recovery.reconnect(6, 6, 104, 'a'*32)
        with self.journal(initial, recovery.USB_IDENTIFIERS, 'usb 1-1.3: SerialNumber: different',
                          detach, current, *identity):
            with self.assertRaisesRegex(ValueError, 'No current detach'):
                recovery.reconnect(6, 6, 99, 'a'*32)
        with self.journal(initial, *identity, detach, current, recovery.USB_IDENTIFIERS):
            with self.assertRaisesRegex(ValueError, 'No current detach'):
                recovery.reconnect(6, 6, 99, 'a'*32)

    def test_management_recovery_requires_a_paired_reconnect_after_the_marker(self):
        initial = 'usb 1-1.3: new high-speed USB device number 4 using dwc_otg'
        detach = 'usb 1-1.3: USB disconnect, device number 4'
        current = 'usb 1-1.3: new high-speed USB device number 5 using dwc_otg'
        identity = (recovery.USB_IDENTIFIERS, recovery.USB_SERIAL_EVENT)
        with self.journal(initial, *identity):
            with self.assertRaisesRegex(ValueError, 'No current detach'):
                recovery.pending_connection(4, 98)
        with self.journal(initial, *identity, detach, current, *identity):
            self.assertEqual(recovery.pending_connection(5, 102),
                             dict(boot_id='b' * 32, attached_monotonic_usec=204))
            with self.assertRaisesRegex(ValueError, 'No current detach'):
                recovery.pending_connection(5, 103)
        with self.journal(initial, *identity, detach, current, identity[0],
                          'usb 1-1.3: SerialNumber: another-device'):
            with self.assertRaisesRegex(ValueError, 'No current detach'):
                recovery.pending_connection(5, 102)


    def test_rotated_journal_uses_kernel_ring_only_for_old_usb_identity(self):
        boot = 'b' * 32
        old = 'usb 1-1.3: new high-speed USB device number 4 using dwc_otg'
        detach = 'usb 1-1.3: USB disconnect, device number 4'
        new = 'usb 1-1.3: new high-speed USB device number 5 using dwc_otg'
        identity = (recovery.USB_IDENTIFIERS, recovery.USB_SERIAL_EVENT)
        messages = (old, *identity, detach, new, *identity)
        rows = [dict(MESSAGE=message, __REALTIME_TIMESTAMP=str(100 + i),
                     __MONOTONIC_TIMESTAMP=str(200 + i), _SOURCE_MONOTONIC_TIMESTAMP=str(300 + i))
                for i, message in enumerate(messages)]
        ring = '\n'.join(f'[    0.{300 + i:06}] {message}' for i, message in enumerate(messages))
        with patch.object(recovery, 'kernel_connections', return_value=rows[3:]), \
             patch.object(recovery, 'command', return_value=ring), \
             patch.object(recovery, 'current_boot_id', return_value=boot):
            self.assertEqual(recovery.pending_connection(5, 102),
                             dict(boot_id=boot, attached_monotonic_usec=204))
            with self.assertRaisesRegex(ValueError, 'No current detach'):
                recovery.pending_connection(5, 103)

        for journal, kernel_log in (
                (rows[4:], ring),
                (rows[3:], ring + '\n[    0.000310] usb 1-1.3: USB disconnect, device number 5'),
                (rows[3:], ring.replace('[    0.000303]', '[    0.000309]')),
                (rows[3:], ring.replace(recovery.USB_SERIAL_EVENT, 'usb 1-1.3: SerialNumber: other', 1))):
            with patch.object(recovery, 'kernel_connections', return_value=journal), \
                 patch.object(recovery, 'command', return_value=kernel_log), \
                 self.assertRaisesRegex(ValueError, 'No current detach'):
                recovery.connection_identity(boot, recovery.reboot_connection(boot, 5, 102))

    def test_same_boot_rotated_journal_falls_back_to_verified_kernel_ring(self):
        boot = 'b' * 32
        identity = (recovery.USB_IDENTIFIERS, recovery.USB_SERIAL_EVENT)
        messages = (
            'usb 1-1.3: new high-speed USB device number 4 using dwc_otg',
            *identity,
            'usb 1-1.3: USB disconnect, device number 4',
            'usb 1-1.3: new high-speed USB device number 5 using dwc_otg',
            *identity,
            'usb 1-1.3: USB disconnect, device number 5',
            'usb 1-1.3: new high-speed USB device number 6 using dwc_otg',
            *identity,
        )
        rows = [dict(MESSAGE=message, __REALTIME_TIMESTAMP=str(100 + i),
                     __MONOTONIC_TIMESTAMP=str(200 + i), _SOURCE_MONOTONIC_TIMESTAMP=str(300 + i))
                for i, message in enumerate(messages)]
        ring = '\n'.join(f'[    0.{300 + i:06}] {message}' for i, message in enumerate(messages))
        # Journal only retains the later power-cycle (disconnect 5 -> attach 6).
        retained = rows[7:]
        with patch.object(recovery, 'current_boot_id', return_value=boot), \
             patch.object(recovery, 'kernel_connections', return_value=retained), \
             patch.object(recovery, 'command', return_value=ring):
            self.assertEqual(recovery.reconnect(4, 6, 102, scan_boot=boot),
                             dict(boot_id=boot, attached_monotonic_usec=208))
            with self.assertRaisesRegex(ValueError, 'No current detach'):
                recovery.reconnect(4, 6, 107, scan_boot=boot)
            with self.assertRaisesRegex(ValueError, 'pre-failure USB address'):
                recovery.reconnect(6, 6, 102, scan_boot=boot)


class ManagementRecoveryTests(unittest.TestCase):
    def setUp(self):
        mocks = self.enterContext(ExitStack())
        root = Path(mocks.enter_context(TemporaryDirectory()))
        self.lease = root / 'usb.lease'
        self.lease.write_bytes(b'management\n')
        self.lease.chmod(0o660)
        info = self.lease.stat()
        self.since = max(info.st_mtime_ns, info.st_ctime_ns) // 1000
        self.connection = dict(boot_id='b' * 32, attached_monotonic_usec=200)
        self.legacy = {unit: dict(ActiveState='inactive', Job='') for unit in recovery.UNITS}
        actual_fstat = os.fstat

        def root_lease(fd):
            detail = actual_fstat(fd)
            return SimpleNamespace(st_uid=0, st_gid=detail.st_gid, st_ino=detail.st_ino, st_dev=detail.st_dev,
                                   st_nlink=detail.st_nlink, st_mode=detail.st_mode, st_mtime_ns=detail.st_mtime_ns,
                                   st_ctime_ns=detail.st_ctime_ns)

        mocks.enter_context(patch.object(recovery, 'LEASE', self.lease))
        mocks.enter_context(patch.object(recovery, 'address', return_value=5))
        self.journal = mocks.enter_context(patch.object(recovery, 'pending_connection', return_value=self.connection))
        mocks.enter_context(patch.object(recovery, 'states', return_value=self.legacy))
        mocks.enter_context(patch.object(recovery, 'Path', return_value=SimpleNamespace(
            stat=lambda: SimpleNamespace(st_mode=stat.S_IFCHR))))
        mocks.enter_context(patch.object(recovery.os, 'uname', return_value=SimpleNamespace(nodename='printpi')))
        mocks.enter_context(patch.object(recovery.os, 'geteuid', return_value=0))
        mocks.enter_context(patch.object(recovery.os, 'fstat', side_effect=root_lease))
        mocks.enter_context(patch.object(recovery.grp, 'getgrnam', return_value=SimpleNamespace(gr_gid=info.st_gid)))
        self.holders = mocks.enter_context(patch.object(recovery.subprocess, 'run',
                                                         return_value=subprocess.CompletedProcess([], 1, b'', b'')))

    def test_check_is_read_only_and_restore_uses_same_inode(self):
        checked = recovery.recover_pending('management', False)
        self.assertEqual(self.lease.read_bytes(), b'management\n')
        self.journal.assert_called_with(5, self.since)
        restored = recovery.recover_pending('management', True)
        self.assertEqual(restored, dict(checked, restored=True))
        self.assertEqual(self.lease.stat().st_ino, restored['lease_inode'])
        self.assertEqual(self.lease.read_bytes(), b'')

    def test_refuses_other_leases_and_locked_management(self):
        for marker in (b'scan\n', b'print\n', b'', b'management\nextra'):
            self.lease.write_bytes(marker)
            with self.assertRaisesRegex(ValueError, 'pending management lease'):
                recovery.recover_pending('management', True)
            self.assertEqual(self.lease.read_bytes(), marker)
        self.lease.write_bytes(b'management\n')
        with self.lease.open('rb') as stream:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError):
                recovery.recover_pending('management', True)
        self.assertEqual(self.lease.read_bytes(), b'management\n')

    def test_refuses_legacy_activity_usb_holder_or_changed_reconnect(self):
        self.legacy['cups.service']['ActiveState'] = 'active'
        with self.assertRaisesRegex(ValueError, 'legacy services idle'):
            recovery.recover_pending('management', True)
        self.legacy['cups.service']['ActiveState'] = 'inactive'
        self.holders.return_value = subprocess.CompletedProcess([], 0, b'1234', b'')
        with self.assertRaisesRegex(ValueError, 'USB hold check failed'):
            recovery.recover_pending('management', True)
        self.holders.return_value = subprocess.CompletedProcess([], 1, b'', b'')
        self.journal.side_effect = [self.connection, dict(self.connection, attached_monotonic_usec=300)]
        with self.assertRaisesRegex(ValueError, 'connection changed'):
            recovery.recover_pending('management', True)
        self.assertEqual(self.lease.read_bytes(), b'management\n')

    def test_scan_query_check_is_read_only_and_restore_requires_probe(self):
        self.lease.write_bytes(b'scan-query\n')
        independent = {unit: {'ActiveState': 'inactive'} for unit in recovery.INDEPENDENT_UNITS}
        with patch.object(recovery, 'independent_states', return_value=independent), patch.object(
                recovery, 'require_scan_probe_runtime') as runtime, patch.object(
                recovery, 'require_scan_settings', side_effect=ValueError('SCAN settings exchange failed')) as probe:
            self.assertFalse(recovery.recover_pending('scan-query', False)['restored'])
            probe.assert_not_called()
            runtime.assert_not_called()
            runtime.side_effect = ValueError('SCAN recovery runtime unavailable')
            with self.assertRaisesRegex(ValueError, 'runtime unavailable'):
                recovery.recover_pending('scan-query', True)
            probe.assert_not_called()
            self.assertEqual(self.lease.read_bytes(), b'scan-query\n')
            runtime.side_effect = None
            with self.assertRaisesRegex(ValueError, 'SCAN settings exchange failed'):
                recovery.recover_pending('scan-query', True)
            self.assertEqual(self.lease.read_bytes(), b'scan-query\n')
            probe.side_effect = None
            self.assertTrue(recovery.recover_pending('scan-query', True)['restored'])
        self.assertEqual(self.lease.read_bytes(), b'')

    def test_scan_query_cannot_clear_active_scan_or_run_with_independent_service(self):
        self.lease.write_bytes(b'scan\n')
        with self.assertRaisesRegex(ValueError, 'pending scan-query lease'):
            recovery.recover_pending('scan-query', True)
        self.lease.write_bytes(b'scan-query\n')
        independent = {unit: {'ActiveState': 'active'} for unit in recovery.INDEPENDENT_UNITS}
        with patch.object(recovery, 'independent_states', return_value=independent), patch.object(
                recovery, 'require_scan_settings') as probe:
            with self.assertRaisesRegex(ValueError, 'independent services idle'):
                recovery.recover_pending('scan-query', True)
            probe.assert_not_called()
        self.assertEqual(self.lease.read_bytes(), b'scan-query\n')


class IndependentSetupTests(unittest.TestCase):
    def test_spool_data_refused_but_cancelled_job_history_allowed(self):
        config = {unit: dict(LoadState='loaded', UnitFileState='static', DropInPaths='',
                             FragmentPath=f'/lib/systemd/system/{unit}') for unit in recovery.INDEPENDENT_UNITS}
        template = b'\0'*100
        digest = hashlib.sha256(template).hexdigest().encode('ascii')
        receipts = {'sane-template.bin': template, 'sane-template.sha256': digest}
        spool = SimpleNamespace(lstat=lambda: SimpleNamespace(st_mode=stat.S_IFDIR, st_uid=0),
                                iterdir=lambda: iter((Path('c00001'),)))
        with patch.object(recovery, 'INDEPENDENT_SPOOL', spool), patch.object(
                recovery, 'root_receipt', side_effect=lambda _, name, _mode: (receipts[name], 0)):
            recovery.validate_independent_setup(config)
            spool.iterdir = lambda: iter((Path('c00001'), Path('d00002-001')))
            with self.assertRaisesRegex(ValueError, 'already has queued document files'):
                recovery.validate_independent_setup(config)
            receipts['sane-template.sha256'] = b'wrong'
            with self.assertRaisesRegex(ValueError, 'template and digest differ'):
                recovery.validate_independent_setup(config)


class ReconnectRetryTests(unittest.TestCase):
    def setUp(self):
        mocks = self.enterContext(ExitStack())
        root = Path(mocks.enter_context(TemporaryDirectory()))
        self.control = root / 'root-control'
        self.control.mkdir(mode=0o700)
        self.lease = root / 'usb.lease'
        self.lease.write_bytes(b'scan\n')
        self.lease.chmod(0o660)
        self.digest = 'a' * 64
        self.connection = dict(boot_id='b' * 32, attached_monotonic_usec=200)
        self.original = {unit: dict(ActiveState='active', LoadState='loaded',
                                    UnitFileState='enabled', Triggers='', TriggeredBy='')
                         for unit in recovery.UNITS}
        self.original['cups.path']['ActiveState'] = 'inactive'
        self.current = {unit: dict(row, ActiveState='inactive') for unit, row in self.original.items()}
        self.independent = {unit: {'ActiveState': 'inactive'} for unit in recovery.INDEPENDENT_UNITS}
        since = time.time_ns() // 1000 + 1000000
        inode = self.lease.stat().st_ino
        fstat = os.fstat

        def lease_info(fd):
            info = fstat(fd)
            if info.st_ino != inode:
                return info
            return SimpleNamespace(st_uid=0, st_gid=info.st_gid, st_ino=info.st_ino, st_dev=info.st_dev,
                                   st_nlink=info.st_nlink, st_mode=info.st_mode, st_mtime_ns=info.st_mtime_ns,
                                   st_ctime_ns=info.st_ctime_ns)

        def root_receipt(control, name):
            return (control / name).read_bytes(), 0

        for name, value in dict(LEASE=self.lease, address=lambda: 7, reconnect=lambda *_: self.connection,
                                inspect_window=lambda *_: (6, since, self.original, None, None), root_receipt=root_receipt,
                                states=lambda: {unit: row.copy() for unit, row in self.current.items()},
                                independent_states=lambda: {unit: row.copy() for unit, row in self.independent.items()},
                                validate_independent_setup=lambda _: None,
                                Path=lambda _: SimpleNamespace(stat=lambda: SimpleNamespace(st_mode=stat.S_IFCHR)),
                                command=self.command).items():
            mocks.enter_context(patch.object(recovery, name, value))
        mocks.enter_context(patch.object(recovery.os, 'uname', return_value=SimpleNamespace(nodename='printpi')))
        mocks.enter_context(patch.object(recovery.os, 'geteuid', return_value=0))
        mocks.enter_context(patch.object(recovery.os, 'fstat', side_effect=lease_info))
        mocks.enter_context(patch.object(recovery.grp, 'getgrnam',
                                        return_value=SimpleNamespace(gr_gid=self.lease.stat().st_gid)))
        mocks.enter_context(patch.object(recovery.subprocess, 'run',
                                        return_value=subprocess.CompletedProcess([], 1, b'', b'')))
        self.runtime_check = mocks.enter_context(patch.object(recovery, 'require_scan_probe_runtime'))
        self.settings_probe = mocks.enter_context(patch.object(recovery, 'require_scan_settings'))
        self.starts = []
        self.stops = []
        self.fail_during_start = False
        self.since = since

    def command(self, executable, action, *units):
        self.assertEqual(executable, '/usr/bin/systemctl')
        if action == 'stop':
            self.stops.append(units)
            for unit in units:
                self.independent[unit]['ActiveState'] = 'inactive'
            return
        independent = action == '--job-mode=fail'
        if independent:
            action, *units = units
            with self.lease.open('rb') as lease:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.assertEqual(action, 'start')
        units = tuple(units)
        self.starts.append(units)
        for unit in units:
            (self.independent if independent else self.current)[unit]['ActiveState'] = 'active'
            if self.fail_during_start:
                raise OSError('Lost service control response')

    def run_recovery(self, restore=True, *, independent=False):
        return recovery.run(self.control, self.digest, restore, independent=independent)

    def test_completed_restore_can_be_repeated_and_probed(self):
        self.assertFalse(self.run_recovery(restore=False)['restored'])
        self.settings_probe.assert_not_called()
        result = self.run_recovery()
        self.assertTrue(result['restored'])
        completed = self.control / 'reconnect-restored.json'
        receipt_inode = completed.stat().st_ino
        self.assertEqual(self.run_recovery(), result)
        self.assertEqual(self.run_recovery(restore=False), result)
        self.assertEqual(completed.stat().st_ino, receipt_inode)
        self.assertEqual(self.starts, [('airsaned.service', 'cups.service', 'cups.socket')])
        self.settings_probe.assert_called_once()
        self.runtime_check.assert_called_once()

    def test_readonly_pending_check_requires_both_service_sets_paused(self):
        for unit, row, key, value in (
                ('m1136-airsaned.service', self.independent, 'ActiveState', 'active'),
                ('m1136-cupsd.service', self.independent, 'Job', '99'),
                ('cups.socket', self.current, 'Job', '99')):
            with self.subTest(unit=unit, key=key), patch.dict(row[unit], {key: value}):
                for restore in (False, True):
                    with self.assertRaisesRegex(ValueError, 'Pause printer and scanner services'):
                        self.run_recovery(restore=restore)
        with patch.dict(self.independent, {}, clear=True):
            with self.assertRaisesRegex(ValueError, 'Pause printer and scanner services'):
                self.run_recovery(restore=False)
        self.assertFalse(self.run_recovery(restore=False)['restored'])
        self.assertEqual(self.lease.read_bytes(), b'scan\n')
        self.assertEqual(list(self.control.iterdir()), [])
        self.assertFalse(self.starts)
        self.settings_probe.assert_not_called()

    def test_readonly_pending_check_rejects_reconnect_during_holder_check(self):
        def fuser(*args, **kwargs):
            self.connection = dict(self.connection, attached_monotonic_usec=300)
            return subprocess.CompletedProcess(args, 1, b'', b'')

        with patch.object(recovery.subprocess, 'run', side_effect=fuser):
            with self.assertRaisesRegex(ValueError, 'USB connection changed during recovery'):
                self.run_recovery(restore=False)
        self.assertEqual(self.lease.read_bytes(), b'scan\n')
        self.assertEqual(list(self.control.iterdir()), [])
        self.assertFalse(self.starts)
        self.settings_probe.assert_not_called()

    def test_readonly_pending_check_rejects_a_unit_job_queued_during_holder_check(self):
        def fuser(*args, **kwargs):
            self.independent['m1136-cupsd.service']['Job'] = '99'
            return subprocess.CompletedProcess(args, 1, b'', b'')

        with patch.object(recovery.subprocess, 'run', side_effect=fuser):
            with self.assertRaisesRegex(ValueError, 'services changed during recovery'):
                self.run_recovery(restore=False)
        self.assertEqual(self.lease.read_bytes(), b'scan\n')
        self.assertEqual(list(self.control.iterdir()), [])
        self.assertFalse(self.starts)
        self.settings_probe.assert_not_called()

    def test_readonly_pending_check_rejects_a_lease_rewrite_during_holder_check(self):
        def fuser(*args, **kwargs):
            self.lease.write_bytes(b'print\n')
            return subprocess.CompletedProcess(args, 1, b'', b'')

        with patch.object(recovery.subprocess, 'run', side_effect=fuser):
            with self.assertRaisesRegex(ValueError, 'pending scan lease changed'):
                self.run_recovery(restore=False)
        self.assertEqual(self.lease.read_bytes(), b'print\n')
        self.assertEqual(list(self.control.iterdir()), [])
        self.assertFalse(self.starts)
        self.settings_probe.assert_not_called()

    def test_missing_runtime_does_not_consume_the_reconnected_device(self):
        self.runtime_check.side_effect = ValueError('SCAN recovery runtime unavailable')
        self.assertFalse(self.run_recovery(restore=False)['restored'])
        self.runtime_check.assert_not_called()
        with self.assertRaisesRegex(ValueError, 'runtime unavailable'):
            self.run_recovery()
        self.settings_probe.assert_not_called()
        self.assertEqual(self.lease.read_bytes(), b'scan\n')
        self.assertEqual(list(self.control.iterdir()), [])
        self.assertFalse(self.starts)
        self.runtime_check.side_effect = None
        self.assertTrue(self.run_recovery()['restored'])
        self.settings_probe.assert_called_once()

    def test_timeout_followed_by_reconnect_still_requires_settings(self):
        self.settings_probe.side_effect = ValueError('SCAN settings exchange failed')
        with self.assertRaisesRegex(ValueError, 'SCAN settings exchange failed'):
            self.run_recovery()
        self.runtime_check.side_effect = ValueError('SCAN recovery runtime unavailable')
        with self.assertRaisesRegex(ValueError, 'already attempted on this USB connection'):
            self.run_recovery()
        self.settings_probe.assert_called_once()
        self.assertEqual(self.lease.read_bytes(), b'scan\n')
        self.assertFalse(self.starts)
        self.assertFalse((self.control / 'reconnect-intent.json').exists())

    def test_live_detach_requires_settings_before_clearing_lease(self):
        def probe(new, fd):
            self.assertEqual(new, 7)
            self.assertEqual(os.pread(fd, 6, 0), b'scan\n')
            with self.lease.open('rb') as lease, self.assertRaises(BlockingIOError):
                fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
            raise ValueError('SCAN settings exchange failed')

        scan = (6, self.since, self.original, 'b'*32, (100, 110))
        with patch.object(recovery, 'inspect_window', return_value=scan), patch.object(
                recovery, 'require_scan_settings', side_effect=probe) as settings:
            self.assertFalse(self.run_recovery(restore=False, independent=True)['restored'])
            settings.assert_not_called()
            with self.assertRaisesRegex(ValueError, 'SCAN settings exchange failed'):
                self.run_recovery(independent=True)
            self.assertEqual(self.lease.read_bytes(), b'scan\n')
            self.assertFalse(self.starts)
            self.assertFalse((self.control / 'reconnect-intent.json').exists())
            settings.side_effect = None
            self.connection = dict(self.connection, attached_monotonic_usec=900)
            self.assertTrue(self.run_recovery(independent=True)['restored'])
            self.assertEqual(settings.call_count, 2)

    def test_retry_uses_settled_settings_after_losing_the_recovery_intent_write(self):
        save = recovery.save

        def drop_intent(control, name, evidence):
            if name == 'reconnect-intent.json':
                raise OSError('Interrupted before recovery intent publication')
            save(control, name, evidence)

        with patch.object(recovery, 'save', side_effect=drop_intent):
            with self.assertRaisesRegex(OSError, 'before recovery intent publication'):
                self.run_recovery()
        self.assertEqual(self.lease.read_bytes(), b'scan\n')
        self.assertFalse(self.starts)
        self.assertTrue(self.run_recovery()['restored'])
        self.settings_probe.assert_called_once()

    def test_replacement_during_probe_preserves_both_leases(self):
        previous = self.lease.with_name('previous-lease')

        def replace_lease(*_):
            self.lease.rename(previous)
            self.lease.write_bytes(b'scan\n')
            self.lease.chmod(0o660)

        self.settings_probe.side_effect = replace_lease
        with self.assertRaisesRegex(ValueError, 'pending scan lease changed'):
            self.run_recovery()
        self.assertEqual(previous.read_bytes(), b'scan\n')
        self.assertEqual(self.lease.read_bytes(), b'scan\n')
        self.assertFalse(self.starts)
        self.assertEqual(len(list(self.control.glob('*-attempt.json'))), 1)
        self.assertFalse(list(self.control.glob('*-settled.json')))
        self.assertFalse((self.control / 'reconnect-intent.json').exists())

    def test_changed_marker_during_probe_is_not_cleared(self):
        self.settings_probe.side_effect = lambda *_: self.lease.write_bytes(b'print\n')
        with self.assertRaisesRegex(ValueError, 'pending scan lease changed'):
            self.run_recovery()
        self.assertEqual(self.lease.read_bytes(), b'print\n')
        self.assertFalse(self.starts)
        self.assertFalse(list(self.control.glob('*-settled.json')))

    def test_rewritten_marker_after_intent_cannot_reuse_settled_probe(self):
        save = recovery.save
        inode = self.lease.stat().st_ino

        def rewrite_marker(control, name, evidence):
            save(control, name, evidence)
            if name == 'reconnect-intent.json':
                original = self.lease.stat()
                self.lease.write_bytes(b'scan\n')
                os.utime(self.lease, ns=(original.st_atime_ns, original.st_mtime_ns - 1_000_000_000))

        with patch.object(recovery, 'save', side_effect=rewrite_marker):
            with self.assertRaisesRegex(ValueError, 'pending scan lease changed'):
                self.run_recovery()
        self.assertEqual(self.lease.stat().st_ino, inode)
        self.assertEqual(self.lease.read_bytes(), b'scan\n')
        self.assertFalse(self.starts)
        with self.assertRaisesRegex(ValueError, 'Settled SCAN settings probe does not match'):
            self.run_recovery()
        self.settings_probe.assert_called_once()
        self.assertFalse(self.starts)

    def test_reconnect_during_attempt_publication_does_not_probe_new_connection(self):
        save = recovery.save
        previous = self.connection

        def reconnect_after_attempt(control, name, evidence):
            save(control, name, evidence)
            if name.endswith('-attempt.json'):
                self.connection = dict(previous, attached_monotonic_usec=300)

        with patch.object(recovery, 'save', side_effect=reconnect_after_attempt):
            with self.assertRaisesRegex(ValueError, 'USB connection changed during recovery'):
                self.run_recovery()
        self.settings_probe.assert_not_called()
        self.assertEqual(self.lease.read_bytes(), b'scan\n')
        self.assertFalse(self.starts)
        self.assertEqual(len(list(self.control.glob('*-attempt.json'))), 1)
        self.assertFalse(list(self.control.glob('*-settled.json')))
        self.assertFalse((self.control / 'reconnect-intent.json').exists())
        self.assertTrue(self.run_recovery()['restored'])
        self.settings_probe.assert_called_once()

    def test_probe_cannot_settle_after_same_address_reconnect(self):
        def reconnect_after_probe(*_):
            self.connection = dict(self.connection, attached_monotonic_usec=300)

        self.settings_probe.side_effect = reconnect_after_probe
        with self.assertRaisesRegex(ValueError, 'USB connection changed during recovery'):
            self.run_recovery()
        self.assertEqual(self.lease.read_bytes(), b'scan\n')
        self.assertFalse(self.starts)
        self.assertEqual(len(list(self.control.glob('*-attempt.json'))), 1)
        self.assertFalse(list(self.control.glob('*-settled.json')))
        self.assertFalse((self.control / 'reconnect-intent.json').exists())

    def test_reconnect_during_restore_intent_retains_the_lease(self):
        save = recovery.save

        def reconnect_after_intent(control, name, evidence):
            save(control, name, evidence)
            if name == 'reconnect-intent.json':
                self.connection = dict(self.connection, attached_monotonic_usec=300)

        with patch.object(recovery, 'save', side_effect=reconnect_after_intent):
            with self.assertRaisesRegex(ValueError, 'USB connection changed during recovery'):
                self.run_recovery()
        self.assertEqual(self.lease.read_bytes(), b'scan\n')
        self.assertFalse(self.starts)
        self.settings_probe.assert_called_once()
        self.assertTrue((self.control / 'reconnect-intent.json').is_file())
        self.assertFalse((self.control / 'reconnect-restored.json').exists())

    def test_service_job_during_restore_intent_retains_the_lease(self):
        save = recovery.save

        def queue_after_intent(control, name, evidence):
            save(control, name, evidence)
            if name == 'reconnect-intent.json':
                self.independent['m1136-airsaned.service']['Job'] = '99'

        with patch.object(recovery, 'save', side_effect=queue_after_intent):
            with self.assertRaisesRegex(ValueError, 'services changed during recovery'):
                self.run_recovery()
        self.assertEqual(self.lease.read_bytes(), b'scan\n')
        self.assertFalse(self.starts)
        self.settings_probe.assert_called_once()
        self.assertFalse((self.control / 'reconnect-restored.json').exists())
        del self.independent['m1136-airsaned.service']['Job']
        self.assertTrue(self.run_recovery()['restored'])
        self.settings_probe.assert_called_once()

    def test_service_activity_after_probe_prevents_clearing_the_lease(self):
        def activate_service(*_):
            self.current['cups.socket']['ActiveState'] = 'active'

        self.settings_probe.side_effect = activate_service
        with self.assertRaisesRegex(ValueError, 'services changed during recovery'):
            self.run_recovery()
        self.current['cups.socket']['ActiveState'] = 'inactive'
        with self.assertRaisesRegex(ValueError, 'already attempted on this USB connection'):
            self.run_recovery()
        self.settings_probe.assert_called_once()
        self.assertEqual(self.lease.read_bytes(), b'scan\n')
        self.assertFalse(self.starts)

    def test_completion_cannot_clear_a_new_scan(self):
        self.run_recovery()
        self.lease.write_bytes(b'scan\n')
        with self.assertRaisesRegex(ValueError, 'Completed recovery no longer matches'):
            self.run_recovery()
        self.assertEqual(self.lease.read_bytes(), b'scan\n')
        self.assertEqual(len(self.starts), 1)

    def test_retry_only_starts_the_units_still_missing(self):
        self.fail_during_start = True
        with self.assertRaisesRegex(OSError, 'Lost service control response'):
            self.run_recovery()
        self.assertEqual(self.lease.read_bytes(), b'')
        self.assertFalse((self.control / 'reconnect-restored.json').exists())
        self.fail_during_start = False
        self.assertTrue(self.run_recovery()['restored'])
        self.assertEqual(self.starts[-1], ('cups.service', 'cups.socket'))

    def test_receipt_cannot_be_reused_after_address_is_recycled(self):
        self.run_recovery()
        self.connection = dict(self.connection, attached_monotonic_usec=900)
        with self.assertRaisesRegex(ValueError, 'Existing recovery receipt does not match'):
            self.run_recovery()
        self.assertEqual(len(self.starts), 1)

    def test_reconnect_changes_before_lease_clear(self):
        next_connection = dict(self.connection, attached_monotonic_usec=900)
        with patch.object(recovery, 'reconnect', side_effect=[self.connection, next_connection]):
            with self.assertRaisesRegex(ValueError, 'USB connection changed during recovery'):
                self.run_recovery()
        self.assertEqual(self.starts, [])
        self.assertEqual(self.lease.read_bytes(), b'scan\n')

    def test_legacy_completed_receipt_remains_readable(self):
        result = self.run_recovery()
        del result['connection']
        intent = dict(result)
        del intent['restored']
        (self.control / 'reconnect-intent.json').write_text(json.dumps(intent))
        (self.control / 'reconnect-restored.json').write_text(json.dumps(result))
        self.assertEqual(self.run_recovery(), result)

    def test_concurrent_recovery_cannot_pass_the_control_lock(self):
        fd = os.open(self.control, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError):
                self.run_recovery()
            self.assertEqual(self.lease.read_bytes(), b'scan\n')
            self.assertEqual(self.starts, [])
        finally:
            os.close(fd)

    def test_receipt_is_exclusive_and_has_private_permissions(self):
        name = 'reconnect-intent.json'
        recovery.save(self.control, name, {'test': 1})
        with self.assertRaises(FileExistsError):
            recovery.save(self.control, name, {'test': 2})
        path = self.control / name
        self.assertEqual(json.loads(path.read_bytes()), {'test': 1})
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(list(self.control.iterdir()), [path])

    def test_independent_recovery_starts_only_the_two_new_units(self):
        result = self.run_recovery(restore=False, independent=True)
        self.assertFalse(result['restored'])
        self.assertEqual(self.lease.read_bytes(), b'scan\n')
        self.assertEqual(list(self.control.iterdir()), [])
        result = self.run_recovery(independent=True)
        self.assertTrue(result['restored'])
        self.assertEqual(result['target'], 'independent')
        self.assertEqual(self.starts, [recovery.INDEPENDENT_UNITS])
        self.assertTrue(all(row['ActiveState'] == 'inactive' for row in self.current.values()))
        self.assertEqual(self.run_recovery(independent=True), result)
        with self.assertRaisesRegex(ValueError, 'Existing recovery receipt does not match'):
            self.run_recovery()

    def test_failed_independent_start_stops_new_units_and_remains_retryable(self):
        self.fail_during_start = True
        with self.assertRaisesRegex(OSError, 'Lost service control response'):
            self.run_recovery(independent=True)
        self.assertEqual(self.stops, [(recovery.INDEPENDENT_UNITS[0],)])
        self.assertEqual(self.lease.read_bytes(), b'')
        self.assertTrue((self.control/'reconnect-intent.json').is_file())
        self.assertFalse((self.control/'reconnect-restored.json').exists())
        self.fail_during_start = False
        self.assertTrue(self.run_recovery(independent=True)['restored'])

    def test_independent_preflight_failure_preserves_pending_lease(self):
        with patch.object(recovery, 'validate_independent_setup', side_effect=ValueError('Queued document')):
            with self.assertRaisesRegex(ValueError, 'Queued document'):
                self.run_recovery(independent=True)
        self.assertEqual(self.lease.read_bytes(), b'scan\n')
        self.assertEqual(list(self.control.iterdir()), [])
        self.assertEqual(self.starts, [])

    def test_reload_may_reorder_but_must_not_change_trigger_membership(self):
        self.original['cups.service']['TriggeredBy'] = 'cups.path cups.socket'
        self.current['cups.service']['TriggeredBy'] = 'cups.socket cups.path'
        result = self.run_recovery(restore=False, independent=True)
        self.assertFalse(result['restored'])
        self.current['cups.service']['TriggeredBy'] = 'cups.socket'
        with self.assertRaisesRegex(ValueError, 'Service configuration differs'):
            self.run_recovery(restore=False, independent=True)
        self.assertEqual(self.lease.read_bytes(), b'scan\n')


if __name__ == '__main__':
    unittest.main()
