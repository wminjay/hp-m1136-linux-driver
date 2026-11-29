"""Model retry boundaries without changing USB or service state."""
from contextlib import ExitStack
import fcntl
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

from tools import scan_recover_reconnect as recovery


class KernelConnectionTests(unittest.TestCase):
    def journal(self, *events):
        rows = [dict(MESSAGE=event, __REALTIME_TIMESTAMP=str(100 + index),
                     __MONOTONIC_TIMESTAMP=str(200 + index), _BOOT_ID='b' * 32)
                for index, event in enumerate(events)]
        return patch.object(recovery, 'command', return_value='\n'.join(map(json.dumps, rows)))

    def test_detach_must_follow_failed_scan(self):
        with self.journal('usb 1-1.3: USB disconnect, device number 6',
                          'usb 1-1.3: new high-speed USB device number 7 using dwc_otg'):
            with self.assertRaisesRegex(ValueError, 'No current detach'):
                recovery.reconnect(6, 7, 100)
            self.assertEqual(recovery.reconnect(6, 7, 99),
                             dict(boot_id='b' * 32, attached_monotonic_usec=201))

    def test_intervening_disconnect_invalidates_stale_attach(self):
        with self.journal('usb 1-1.3: USB disconnect, device number 6',
                          'usb 1-1.3: new high-speed USB device number 7 using dwc_otg',
                          'usb 1-1.3: USB disconnect, device number 7',
                          'usb 1-1.3: new high-speed USB device number 8 using dwc_otg'):
            with self.assertRaisesRegex(ValueError, 'No current detach'):
                recovery.reconnect(6, 7, 99)
            self.assertEqual(recovery.reconnect(6, 8, 99)['attached_monotonic_usec'], 203)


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
        since = time.time_ns() // 1000 + 1000000
        inode = self.lease.stat().st_ino
        fstat = os.fstat

        def lease_info(fd):
            info = fstat(fd)
            if info.st_ino != inode:
                return info
            return SimpleNamespace(st_uid=0, st_gid=info.st_gid, st_ino=info.st_ino, st_dev=info.st_dev,
                                   st_nlink=info.st_nlink, st_mode=info.st_mode, st_mtime_ns=info.st_mtime_ns)

        def root_receipt(control, name):
            return (control / name).read_bytes(), 0

        for name, value in dict(LEASE=self.lease, address=lambda: 7, reconnect=lambda *_: self.connection,
                                inspect_window=lambda *_: (6, since, self.original), root_receipt=root_receipt,
                                states=lambda: {unit: row.copy() for unit, row in self.current.items()},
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
        self.starts = []
        self.fail_during_start = False

    def command(self, executable, action, *units):
        self.assertEqual((executable, action), ('/usr/bin/systemctl', 'start'))
        self.starts.append(units)
        for unit in units:
            self.current[unit]['ActiveState'] = 'active'
            if self.fail_during_start:
                raise OSError('Lost service control response')

    def run_recovery(self, restore=True):
        return recovery.run(self.control, self.digest, restore)

    def test_completed_restore_can_be_repeated_and_probed(self):
        self.assertFalse(self.run_recovery(restore=False)['restored'])
        result = self.run_recovery()
        self.assertTrue(result['restored'])
        completed = self.control / 'reconnect-restored.json'
        receipt_inode = completed.stat().st_ino
        self.assertEqual(self.run_recovery(), result)
        self.assertEqual(self.run_recovery(restore=False), result)
        self.assertEqual(completed.stat().st_ino, receipt_inode)
        self.assertEqual(self.starts, [('airsaned.service', 'cups.service', 'cups.socket')])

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


if __name__ == '__main__':
    unittest.main()
