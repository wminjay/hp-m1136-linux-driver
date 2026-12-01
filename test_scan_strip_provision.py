"""Offline metadata, mount-identity and durability tests for strip provisioning."""
import os
from pathlib import Path
import stat
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import scan_strip_provision as provision


class Admission(unittest.TestCase):
    def test_real_host_guard_rejects_wrong_host_before_opening_files(self):
        with (patch.object(os, 'uname', return_value=type('Host', (), dict(nodename='elsewhere', machine='armv6l'))),
              patch.object(os, 'open') as opened):
            for entry in (provision.check, provision.provision):
                with self.assertRaisesRegex(PermissionError, 'fixed root process'):
                    entry()
        opened.assert_not_called()


@unittest.skipUnless(sys.platform == 'linux' and (os.getuid(), os.geteuid(), os.getgid(), os.getegid()) == (0, 0, 0, 0),
                     'real metadata tests require isolated Linux root')
class Provision(unittest.TestCase):
    def setUp(self):
        parent = TemporaryDirectory(prefix='m1136-provision-model-', dir='/root')
        self.addCleanup(parent.cleanup)
        self.parent = Path(parent.name)
        self.anchor = self.parent / 'm1136-independent'
        self.anchor.mkdir(mode=0o755)
        self.consumed = self.anchor / 'strip-consumed'
        self.windows = self.anchor / 'strip-windows'
        for name, value in (('ANCHOR', self.anchor), ('_require_host', lambda: None)):
            mock = patch.object(provision, name, value)
            mock.start()
            self.addCleanup(mock.stop)

    def test_check_reports_missing_without_creation_sync_or_metadata_change(self):
        self.windows.mkdir(mode=0o700)
        original = self.windows.stat()
        with patch.object(os, 'mkdir') as create, patch.object(os, 'fsync') as sync:
            status = provision.check()
        create.assert_not_called()
        sync.assert_not_called()
        self.assertEqual(status, dict(anchor=str(self.anchor), ready=False,
                                     directories={'strip-consumed': 'missing', 'strip-windows': 'existing'}))
        self.assertFalse(self.consumed.exists())
        updated = self.windows.stat()
        self.assertEqual((original.st_ino, original.st_mtime_ns, original.st_ctime_ns),
                         (updated.st_ino, updated.st_mtime_ns, updated.st_ctime_ns))

    def test_provision_fsyncs_both_children_and_parent_and_is_idempotent(self):
        synced = []
        real_sync = os.fsync

        def observe(fd):
            synced.append(Path(os.readlink(f'/proc/self/fd/{fd}')))
            real_sync(fd)

        with patch.object(os, 'fsync', side_effect=observe):
            status = provision.provision()
        self.assertEqual(status['directories'], {key: 'created' for key in provision.LEAVES})
        self.assertTrue(status['ready'])
        self.assertEqual(synced, [self.consumed, self.windows, self.anchor])
        records = (self.consumed / 'consumed-existing.json', self.windows / 'existing-window')
        for record in records:
            record.write_bytes(b'preserve prior evidence')
        expected = [(path.stat().st_ino, path.stat().st_mode, path.read_bytes()) for path in records]
        first = tuple(path.stat().st_ino for path in (self.consumed, self.windows))
        with patch.object(os, 'mkdir') as create:
            again = provision.provision()
        create.assert_not_called()
        self.assertEqual(again['directories'], {key: 'existing' for key in provision.LEAVES})
        self.assertTrue(again['ready'] and provision.check()['ready'])
        self.assertEqual(first, tuple(path.stat().st_ino for path in (self.consumed, self.windows)))
        self.assertEqual(expected, [(path.stat().st_ino, path.stat().st_mode, path.read_bytes()) for path in records])
        for path in (self.consumed, self.windows):
            meta = path.stat()
            self.assertEqual((meta.st_uid, meta.st_gid, stat.S_IMODE(meta.st_mode)), (0, 0, 0o700))

    def test_wrong_ownership_or_mode_is_never_repaired_or_followed(self):
        self.windows.mkdir(mode=0o755)
        with self.assertRaisesRegex(PermissionError, 'ownership or mode'):
            provision.provision()
        self.assertEqual(stat.S_IMODE(self.windows.stat().st_mode), 0o755)
        self.windows.chmod(0o700)
        os.chown(self.windows, 1000, 0)
        with self.assertRaisesRegex(PermissionError, 'ownership or mode'):
            provision.provision()
        self.assertEqual(self.windows.stat().st_uid, 1000)
        self.assertFalse(self.consumed.exists())

    def test_leaf_or_anchor_symlink_rejects_without_touching_target(self):
        target = self.parent / 'target'
        target.mkdir(mode=0o700)
        self.windows.symlink_to(target)
        with self.assertRaises(OSError):
            provision.provision()
        self.assertFalse(self.consumed.exists())
        self.windows.unlink()
        self.anchor.rmdir()
        self.anchor.symlink_to(target)
        with self.assertRaises(OSError):
            provision.provision()
        self.assertEqual(list(target.iterdir()), [])

    def test_mount_alias_is_rejected_even_with_same_device_inode_and_mode(self):
        self.windows.mkdir(mode=0o700)
        lookup = provision._mount_id

        def bind_alias(fd):
            mount = lookup(fd)
            if Path(os.readlink(f'/proc/self/fd/{fd}')) == self.windows:
                return mount + 100_000
            return mount

        with patch.object(provision, '_mount_id', side_effect=bind_alias):
            with self.assertRaisesRegex(PermissionError, 'Unexpected mount'):
                provision.provision()
        self.assertFalse(self.consumed.exists())

    def test_replacement_between_sync_and_final_check_is_rejected(self):
        self.consumed.mkdir(mode=0o700)
        old = self.anchor / 'old-windows'
        real_sync = os.fsync

        def move_after_parent_sync(fd):
            real_sync(fd)
            if Path(os.readlink(f'/proc/self/fd/{fd}')) == self.anchor:
                self.windows.rename(old)
                self.windows.mkdir(mode=0o700)

        with patch.object(os, 'fsync', side_effect=move_after_parent_sync):
            with self.assertRaisesRegex(PermissionError, 'binding changed'):
                provision.provision()
        self.assertNotEqual(old.stat().st_ino, self.windows.stat().st_ino)
        self.assertTrue(self.consumed.exists())

    def test_failed_sync_reports_failure_and_later_provision_keeps_existing_dirs(self):
        with patch.object(os, 'fsync', side_effect=OSError('injected sync error')):
            with self.assertRaisesRegex(OSError, 'injected'):
                provision.provision()
        self.assertTrue(self.consumed.is_dir() and self.windows.is_dir())
        self.assertEqual(provision.provision()['directories'], {key: 'existing' for key in provision.LEAVES})
