"""Isolated root-only filesystem models. No normal registry or device use."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch

from tools import scan_strip_registry as registry


PIN = 'a' * 64
NAME = 'scan-strip-package-20261130-224632-48650a'
ALIAS = 'scan-strip-package-20261130-224633-48650b'


class Admission(unittest.TestCase):
    def test_invalid_names_and_nonroot_are_rejected_before_open(self):
        with patch.object(registry, '_borrow_registry') as borrow:
            for pin, name in ((PIN.upper(), NAME), ('../' + PIN, NAME), ('a' * 63, NAME),
                              (PIN, '../' + NAME), (PIN, NAME + '/x')):
                with self.subTest(pin=pin, name=name), self.assertRaises(ValueError):
                    registry.consume(pin, name)
            with patch.object(os, 'geteuid', return_value=1000), self.assertRaisesRegex(PermissionError, 'requires root'):
                registry.consume(PIN, NAME)
        borrow.assert_not_called()


@unittest.skipUnless(sys.platform == 'linux' and (os.getuid(), os.geteuid(), os.getgid(), os.getegid()) == (0, 0, 0, 0),
                     'real root-owned metadata test requires an isolated Linux root process')
class Registry(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory(prefix='m1136-registry-model-', dir='/root')
        self.addCleanup(work.cleanup)
        self.parent = Path(work.name)
        self.directory = self.parent / 'strip-consumed'
        self.directory.mkdir(mode=0o700)
        mocked = patch.object(registry, 'REGISTRY_DIRECTORY', self.directory)
        mocked.start()
        self.addCleanup(mocked.stop)
        self.leaf = self.directory / ('consumed-' + PIN + '.json')

    def test_durable_package_digest_blocks_exact_copy_or_an_alias(self):
        real_fsync = os.fsync
        calls = []

        def sync(fd):
            calls.append(stat.S_IFMT(os.fstat(fd).st_mode))
            real_fsync(fd)

        with patch.object(os, 'fsync', side_effect=sync):
            review = registry.consume(PIN, NAME)
        self.assertEqual(calls, [stat.S_IFREG, stat.S_IFDIR])
        raw = self.leaf.read_bytes()
        self.assertEqual(json.loads(raw), dict(schema=registry.SCHEMA, package_sha256=PIN, package_name=NAME))
        self.assertEqual(review, dict(json.loads(raw), record_file=self.leaf.name,
                                     record_sha256=hashlib.sha256(raw).hexdigest()))
        meta = self.leaf.stat()
        self.assertEqual((meta.st_uid, meta.st_gid, stat.S_IMODE(meta.st_mode), meta.st_nlink), (0, 0, 0o400, 1))
        for name in (NAME, ALIAS):
            with self.assertRaises(registry.PackageConsumed):
                registry.consume(PIN, name)
        self.assertEqual(self.leaf.read_bytes(), raw)
        self.assertEqual(registry.consume('b' * 64, ALIAS)['package_sha256'], 'b' * 64)

    def test_parallel_aliases_have_exactly_one_winner(self):
        start = Barrier(2)

        def consume(name):
            start.wait(timeout=5)
            try:
                return registry.consume(PIN, name)
            except registry.PackageConsumed:
                return None

        with ThreadPoolExecutor(max_workers=2) as callers:
            results = tuple(callers.map(consume, (NAME, ALIAS)))
        winner, = (row for row in results if row is not None)
        self.assertEqual(json.loads(self.leaf.read_bytes())['package_name'], winner['package_name'])

    def test_short_write_never_removes_the_marker(self):
        write = os.write
        with patch.object(os, 'write', side_effect=lambda fd, data: write(fd, data[:5])):
            with self.assertRaisesRegex(OSError, 'Incomplete'):
                registry.consume(PIN, NAME)
        self.assertEqual(len(self.leaf.read_bytes()), 5)
        with self.assertRaises(registry.PackageConsumed):
            registry.consume(PIN, ALIAS)

    def test_failed_sync_has_no_success_and_does_not_unconsume(self):
        with patch.object(os, 'fsync', side_effect=OSError('injected sync failure')):
            with self.assertRaisesRegex(OSError, 'injected'):
                registry.consume(PIN, NAME)
        self.assertTrue(self.leaf.is_file())
        with self.assertRaises(registry.PackageConsumed):
            registry.consume(PIN, ALIAS)

    def test_replacing_registry_during_write_cannot_report_success(self):
        before = self.parent / 'before'
        real_fsync = os.fsync

        def replace_after_sync(fd):
            real_fsync(fd)
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                self.directory.rename(before)
                self.directory.mkdir(mode=0o700)

        with patch.object(os, 'fsync', side_effect=replace_after_sync):
            with self.assertRaisesRegex(PermissionError, 'directory changed'):
                registry.consume(PIN, NAME)
        self.assertFalse(self.leaf.exists())
        self.assertTrue((before / self.leaf.name).is_file())

    def test_existing_symlink_or_empty_marker_is_not_replaced(self):
        other = self.parent / 'unrelated'
        other.write_bytes(b'untouched')
        self.leaf.symlink_to(other)
        with self.assertRaises(registry.PackageConsumed):
            registry.consume(PIN, NAME)
        self.assertEqual(other.read_bytes(), b'untouched')
        self.leaf.unlink()
        self.leaf.touch()
        with self.assertRaises(registry.PackageConsumed):
            registry.consume(PIN, NAME)
        self.assertEqual(self.leaf.read_bytes(), b'')

    def test_missing_untrusted_or_symlinked_registry_fails_closed(self):
        self.directory.rmdir()
        with self.assertRaises(FileNotFoundError):
            registry.consume(PIN, NAME)
        self.assertFalse(self.directory.exists())
        self.directory.mkdir(mode=0o755)
        with self.assertRaisesRegex(PermissionError, 'metadata'):
            registry.consume(PIN, NAME)
        self.directory.chmod(0o700)
        self.parent.chmod(0o770)
        with self.assertRaisesRegex(PermissionError, 'metadata'):
            registry.consume(PIN, NAME)
        self.parent.chmod(0o700)
        moved = self.parent / 'moved'
        self.directory.rename(moved)
        self.directory.symlink_to(moved)
        with self.assertRaises(OSError):
            registry.consume(PIN, NAME)
        self.assertEqual(list(moved.iterdir()), [])
