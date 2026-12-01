from contextlib import ExitStack
import fcntl
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import scan_strip_recovery as recovery


PACKAGE = 'a' * 64
CHILD = 'b' * 64
BOOT = 'c' * 32
MARKER = b'scan-settings\n'


class ReadOnlyCheck(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.state = Path(self.stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.lease = self.state / 'usb.lease'
        self.lease.write_bytes(MARKER)
        self.anchor = self.state / 'strip-windows'
        self.anchor.mkdir()
        self.control = self.anchor / PACKAGE
        self.control.mkdir()
        self.census = dict(node_identity=(1, 2, 3, 4), scan_port_identity=(5, 6), scan_interface_identity=())
        self.legacy = {'cups.service': {'ActiveState': 'inactive'}}
        self.independent = {'m1136-cupsd.service': {'ActiveState': 'inactive'}}
        self.held = []
        for module, name, replacement in (
            (recovery, 'LEASE', self.lease), (recovery, 'EVIDENCE', self.anchor),
            (recovery, 'require_host', lambda: None), (recovery, 'check_directory', self.check_test_directory),
            (recovery.grp, 'getgrnam', lambda name: SimpleNamespace(gr_gid=123)),
            (recovery, 'lease_observation', self.observe_test_lease),
            (recovery.legacy, 'current_boot_id', lambda: BOOT), (recovery.legacy, 'address', lambda: 6),
            (recovery.service_window, 'snapshot', lambda: self.legacy),
            (recovery.legacy, 'independent_states', lambda: self.independent),
        ):
            self.stack.enter_context(patch.object(module, name, new=replacement))
        self.inspect = self.stack.enter_context(patch.object(recovery.evidence, 'inspect', return_value={'pinned': True}))
        self.verify = self.stack.enter_context(patch.object(recovery.reconnect, 'verify_reconnect'))
        self.holders = self.stack.enter_context(patch.object(recovery.issue, 'device_holders', return_value=self.census))

    @staticmethod
    def check_test_directory(fd, name, mode, parent=None):
        if not os.path.samestat(os.fstat(fd), os.stat(name, dir_fd=parent, follow_symlinks=False)):
            raise ValueError('test directory changed')

    def observe_test_lease(self, fd, parent, name, group):
        self.assertEqual(fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE, os.O_RDONLY)
        self.assertEqual((name, group), ('usb.lease', 123))
        self.assertTrue(os.path.samestat(os.fstat(fd), self.lease.stat()))
        self.held.append(fd)
        return dict(lease_identity=(1, 7), lease_marker=os.pread(fd, 32, 0), lease_changed_usec=9)

    def open_competing_lock(self, path):
        fd = os.open(path, os.O_RDONLY)
        self.addCleanup(os.close, fd)
        return fd

    def test_read_only_observations_under_both_exclusive_locks(self):
        competition = [self.open_competing_lock(path) for path in (self.anchor, self.lease)]

        def verify(window, *, observe):
            self.assertEqual(window, {'pinned': True})
            for fd in competition:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(fd, recovery.LOCK)
            first, second = observe(), observe()
            self.assertEqual(first, second)
            self.assertEqual(first, dict(lease_identity=(1, 7), lease_marker=MARKER, lease_changed_usec=9,
                                         boot_id=BOOT, address=6, units=self.legacy | self.independent,
                                         census=self.census))
            return {'restoration_authorized': False}

        self.verify.side_effect = verify
        before = self.lease.stat()
        self.assertEqual(recovery.check(PACKAGE, CHILD), {'restoration_authorized': False})
        self.inspect.assert_called_once_with(self.control, package_sha256=PACKAGE, child_sha256=CHILD)
        self.assertEqual(self.holders.call_count, 2)
        self.holders.assert_called_with({'device': {'address': 6}}, scanner=True)
        self.assertEqual(len(set(self.held)), 1)
        self.assertEqual(self.lease.stat().st_mtime_ns, before.st_mtime_ns)
        self.assertEqual(self.lease.read_bytes(), MARKER)
        for fd in competition:
            fcntl.flock(fd, recovery.LOCK)

    def test_competing_anchor_or_lease_blocks_before_evidence_and_status(self):
        for path in (self.anchor, self.lease):
            with self.subTest(path=path):
                fd = self.open_competing_lock(path)
                fcntl.flock(fd, recovery.LOCK)
                try:
                    with self.assertRaises(BlockingIOError):
                        recovery.check(PACKAGE, CHILD)
                finally:
                    fcntl.flock(fd, fcntl.LOCK_UN)
        self.inspect.assert_not_called()
        self.holders.assert_not_called()

    def test_context_exposes_only_the_read_only_lock_for_its_lifetime(self):
        with recovery._locked_evidence(PACKAGE, CHILD) as held:
            lease_fd = held.lease
            self.assertEqual(held.receipts, {'pinned': True})
            self.assertEqual(fcntl.fcntl(lease_fd, fcntl.F_GETFL) & os.O_ACCMODE, os.O_RDONLY)
            self.assertEqual(held.observe()['lease_marker'], MARKER)
        with self.assertRaises(OSError):
            os.fstat(lease_fd)

    def test_usb_identity_change_during_census_blocks_result(self):
        self.verify.side_effect = lambda window, observe: observe()
        with patch.object(recovery.legacy, 'address', side_effect=[6, 7]):
            with self.assertRaisesRegex(ValueError, 'Scanner changed'):
                recovery.check(PACKAGE, CHILD)

    def test_does_not_follow_symlink_to_lease(self):
        moved = self.lease.rename(self.state / 'other')
        self.lease.symlink_to(moved)
        with self.assertRaises(OSError):
            recovery.check(PACKAGE, CHILD)
        self.inspect.assert_not_called()


class LeaseObservation(unittest.TestCase):
    def test_root_metadata_is_pinned_and_name_cannot_be_replaced(self):
        info = SimpleNamespace(st_mode=stat.S_IFREG | 0o660, st_uid=0, st_gid=7, st_nlink=1, st_dev=12,
                               st_ino=123, st_size=len(MARKER), st_mtime_ns=12345, st_ctime_ns=22345)
        with (patch.object(recovery.os, 'fstat', return_value=info),
              patch.object(recovery.os, 'stat', return_value=info) as named,
              patch.object(recovery.os, 'pread', return_value=MARKER) as read):
            self.assertEqual(recovery.lease_observation(8, 5, 'usb.lease', 7),
                             dict(lease_identity=(12, 123), lease_marker=MARKER, lease_changed_usec=22))
            read.assert_called_once_with(8, 33, 0)
            named.assert_called_once_with('usb.lease', dir_fd=5, follow_symlinks=False)
            named.return_value = SimpleNamespace(**(vars(info) | {'st_ino': 124}))
            with self.assertRaisesRegex(ValueError, 'lease changed'):
                recovery.lease_observation(8, 5, 'usb.lease', 7)
            with self.assertRaisesRegex(ValueError, 'root:lp'):
                recovery.lease_observation(8, 5, 'usb.lease', 9)
