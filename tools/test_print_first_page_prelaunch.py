"""Real private temporary directories and a Mac/Unix DATA child, not a USB backend."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from driver_reimplementation import print_first_page_prelaunch as page
from driver_reimplementation.print_transaction import TransactionFault
from tools.test_print_first_page_inputs import BUNDLE, ROOT, NATIVE


def build(exe, sanitized=False):
    flags = ['-fsanitize=address,undefined', '-fno-sanitize-recover=all'] if sanitized else []
    subprocess.run(['/usr/bin/cc', '-D_POSIX_C_SOURCE=200809L', '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-O1', *flags, '-I', str(NATIVE), str(ROOT/'tools/test_print_first_page_handoff.c'),
                    *(str(NATIVE/n) for n in ('print_first_page_handoff.c','print_first_page_inputs.c','print_usb_journal.c')),
                    '-o', str(exe)], check=True)


class Handoff(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = tempfile.TemporaryDirectory(); cls.addClassCleanup(work.cleanup)
        cls.exe = Path(work.name)/'test-child'
        build(cls.exe, sanitized=getattr(cls, 'sanitized', False))
        cls.manifest = (BUNDLE/'manifest.json').read_bytes()
        cls.job = (BUNDLE/'offline-only.job').read_bytes()

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
        # Keep the real close for cleanup when simulating lost returns.
        self.addCleanup(os.close, self.fd)
        self.leaf = self.root/page.ONCE
        @contextmanager
        def model_registry():
            active = True
            def check():
                if not active: raise ValueError('borrow ended')
                self.assertTrue(os.path.samestat(self.root.stat(), os.fstat(self.fd)))
            try: yield self.fd, check
            finally: active = False
        self.enterContext(patch.object(page, 'open_first_page_registry', model_registry))

    def prepare(self, label='A', job=None):
        return page.prepare_first_page(self.manifest, self.job if job is None else job,
            attempt_label=hashlib.sha256(('NOT APPROVAL '+label).encode()).digest(),
            current_address=23, call_ms=100, total_ms=1000)

    def child(self, p, *, capsule=None, job=None, root=None):
        root = self.fd if root is None else root
        with tempfile.TemporaryFile() as stream:
            stream.write((p.capsule if capsule is None else capsule) + self.manifest + (self.job if job is None else job))
            stream.seek(0)
            child = subprocess.Popen([self.exe, str(root)], pass_fds=(root,), close_fds=True, stdin=stream,
                                     stdout=subprocess.DEVNULL)  # no pipes, preserve sanitizer stderr
            return child.wait()

    def test_reserved_before_actual_child_and_other_id_refused(self):
        with self.prepare() as args:
            self.assertFalse(self.leaf.exists())
            with page._reserved(*args) as check:
                check(); self.assertEqual(self.child(args[0]), 0)
        with self.prepare('B') as other, self.assertRaises(FileExistsError), page._reserved(*other):
            self.fail('admitted a second ID')
        with self.assertRaises(TransactionFault): check()

    def test_no_marker_or_wrong_job_cannot_pass(self):
        with self.prepare() as args:
            self.assertEqual(self.child(args[0]), 2)
            with page._reserved(*args):
                self.assertEqual(self.child(args[0], job=bytes(2807)), 2)

    def test_cross_capsule_substitution(self):
        with self.prepare() as a, self.prepare('B') as b, page._reserved(*a):
            self.assertEqual(self.child(a[0], capsule=b[0].capsule), 2)

    def test_all_marker_fields_checked_by_child(self):
        with self.prepare() as (p, _):
            # Manufacture files, not reservations. Intentionally show that a
            # matching marker can never be used as evidence of parent fsync.
            for offset in (0, 7, 11, 15, 19, 27, 35, 36, 67):
                raw = bytearray(p.record); raw[offset] ^= 1
                self.leaf.write_bytes(raw); self.leaf.chmod(0o600)
                with self.subTest(offset=offset): self.assertEqual(self.child(p), 2)

    def test_copied_to_another_dir(self):
        with self.prepare() as args, page._reserved(*args), tempfile.TemporaryDirectory() as dst:
            copied = Path(dst)/page.ONCE; copied.write_bytes(args[0].record); copied.chmod(0o600)
            fd = os.open(dst, os.O_RDONLY|os.O_DIRECTORY)
            try: self.assertEqual(self.child(args[0], root=fd), 2)
            finally: os.close(fd)

    def test_existing_symlink_both_sides_refuse(self):
        with self.prepare() as args:
            other = self.root/'other'; other.write_bytes(args[0].record); other.chmod(0o600); self.leaf.symlink_to(other)
            with self.assertRaises(FileExistsError), page._reserved(*args): self.fail('yield')
            self.assertEqual(self.child(args[0]), 2)

    def test_bad_candidate_before_creating(self):
        with self.assertRaises(TransactionFault), self.prepare(job=bytes(2807)): self.fail('yield')
        self.assertFalse(self.leaf.exists())

    def test_short_write_consumes_without_yield(self):
        write = os.write
        with self.prepare() as args:
            with patch.object(page.os, 'write', side_effect=lambda fd,b:write(fd,b[:1])) as op, self.assertRaises(TransactionFault), page._reserved(*args):
                self.fail('yield')
            op.assert_called_once(); self.assertEqual(self.leaf.stat().st_size, 1)
            with self.assertRaises(FileExistsError), page._reserved(*args): self.fail('reused')

    def checkpoint_fault(self, which):
        sync, close, calls = os.fsync, os.close, []
        def fsync(fd):
            label = 'root' if fd == self.fd else 'file'
            sync(fd); calls.append(label)
            if label == which: raise OSError('lost sync return')
        def close_once(fd):
            close(fd); calls.append('close')
            if which == 'close': raise OSError('lost close return')
        with self.prepare() as args:
            with patch.object(page.os,'fsync',fsync), patch.object(page.os,'close',close_once), self.assertRaises(OSError), page._reserved(*args):
                self.fail('spawn boundary reached')
            self.assertEqual(self.leaf.read_bytes(), args[0].record)
            self.assertEqual(calls, ['file','close'] if which=='file' else ['file','root','close'])
            with self.assertRaises(FileExistsError), page._reserved(*args): self.fail('reused')

    def test_lost_file_fsync(self): self.checkpoint_fault('file')
    def test_lost_root_fsync(self): self.checkpoint_fault('root')
    def test_lost_writer_close(self): self.checkpoint_fault('close')

    def test_marker_replaced_after_writer_close(self):
        with self.prepare() as args:
            with self.assertRaisesRegex(TransactionFault, 'changed'), page._reserved(*args) as check:
                self.leaf.rename(self.root/'old'); self.leaf.write_bytes(args[0].record); self.leaf.chmod(0o600); check()

if __name__ == '__main__': unittest.main()
