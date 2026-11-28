# SPDX-License-Identifier: GPL-2.0-or-later
"""Local private DATA fixtures only. Never load or execute ARM binaries."""
import ast
from dataclasses import FrozenInstanceError
import fcntl
import hashlib
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

from driver_reimplementation import print_image_binding as binding
from driver_reimplementation.print_linux_image import REVIEWED_FAKE_DATA, PRODUCTION_SHA256, MAX_IMAGE

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path('analysis/reimplementation/print-usb/pi-v2-build/20261114-052202-412301/remote-evidence-reviewed/build-evidence')


class BindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.images = {}
        for name, (size, sha) in REVIEWED_FAKE_DATA.items():
            data = (ROOT / FIXTURES / name).read_bytes()
            if len(data) != size or hashlib.sha256(data).hexdigest() != sha:
                raise RuntimeError('Historical fake fixture mismatch')
            cls.images[name] = data
        cls.production = (ROOT / FIXTURES / 'production-build-only/m1136-print-usb').read_bytes()
        if hashlib.sha256(cls.production).hexdigest() != PRODUCTION_SHA256:
            raise RuntimeError('Historical production DATA fixture mismatch')

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.parent = self.base / 'anchor'; self.parent.mkdir(mode=0o700)
        self.root = self.parent / 'image'; self.root.mkdir(mode=0o700)
        self.leaf = self.root / binding.LEAF
        self.leaf.write_bytes(self.images['fake-cli']); self.leaf.chmod(0o600)
        self.parent_fd = os.open(self.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        self.objects = []

    def tearDown(self):
        for obj in self.objects:
            obj.close()
        os.close(self.parent_fd)
        self.tmp.cleanup()

    def obj(self, **kwargs):
        s = self.root.stat()
        obj = binding.FakeImageBinding(self.parent_fd, 'image', expected_directory=kwargs.get('pin', (s.st_dev, s.st_ino)))
        self.objects.append(obj)
        return obj

    def failed(self, obj, function):
        with self.assertRaises(binding.BindingFault): function()
        s = obj.status()
        self.assertTrue(s.failed)
        self.assertFalse(s.execution_authorized)
        self.assertFalse(s.executable_fd_bound)
        with self.assertRaises(binding.BindingFault): obj.acquire()
        with self.assertRaises(binding.BindingFault): obj.check()
        return s

    def test_all_five_fake_data_images(self):
        for name, data in self.images.items():
            with self.subTest(name=name):
                self.leaf.write_bytes(data)
                obj = self.obj(); result = obj.acquire()
                self.assertEqual(result.phase, 'held')
                self.assertEqual(result.historical_role, name)
                self.assertEqual(result.image_sha256, REVIEWED_FAKE_DATA[name][1])
                self.assertEqual(result.known_fds_not_close_attempted, 2)
                self.assertEqual(obj.check().checks_completed, 2)
                self.assertFalse(result.acquisition_unknown)
                for field in ('execution_authorized', 'executable_fd_bound', 'running_image_attested', 'dependency_closure_verified'):
                    self.assertIs(getattr(result, field), False)
                self.assertEqual(obj.close().known_fds_not_close_attempted, 0)
                os.fstat(self.parent_fd)

    def test_readonly_0400_data_allowed_without_chmod(self):
        self.leaf.chmod(0o400)
        obj = self.obj(); obj.acquire(); obj.check(); obj.close()
        self.assertEqual(self.leaf.stat().st_mode & 0o7777, 0o400)

    def test_production_and_unknown_bytes_rejected(self):
        for data in (self.production, bytes(100), self.images['fake-cli'] + b'\0'):
            self.leaf.write_bytes(data)
            obj = self.obj(); result = self.failed(obj, obj.acquire)
            self.assertEqual(result.phase, 'closed')
            self.assertEqual(result.known_fds_not_close_attempted, 0)
            self.assertIsNone(result.historical_role)

    def test_argument_shapes_before_io(self):
        with patch.object(os, 'open', side_effect=AssertionError('Unexpected open')):
            for name in ('', '.', '..', '/tmp', 'a/b', 'a\0b', 'a' * 65, '非ASCII'):
                with self.assertRaises(binding.BindingFault):
                    binding.FakeImageBinding(self.parent_fd, name, expected_directory=(1, 1))
            for fd in (None, True, -1, '3'):
                with self.assertRaises(binding.BindingFault):
                    binding.FakeImageBinding(fd, 'image', expected_directory=(1, 1))
            for pin in ([1, 1], (1,), (True, 1), (1, 0), (1, 2**64), (1, -1)):
                with self.assertRaises(binding.BindingFault):
                    binding.FakeImageBinding(self.parent_fd, 'image', expected_directory=pin)

    def test_directory_pin_mismatch_before_open(self):
        obj = self.obj(pin=(0, 1))
        with patch.object(os, 'open', side_effect=AssertionError('Must not open')):
            self.failed(obj, obj.acquire)
        self.assertFalse(obj.status().acquisition_unknown)

    def test_parent_must_be_private_owned_directory(self):
        for mode in (0o755, 0o750, 0o770):
            self.parent.chmod(mode)
            self.failed(self.obj(), self.objects[-1].acquire)
        self.parent.chmod(0o700)
        uid = os.geteuid()
        obj = self.obj()
        with patch.object(os, 'geteuid', return_value=uid + 1): self.failed(obj, obj.acquire)

    def test_child_private_and_not_symlink(self):
        self.root.chmod(0o755); obj = self.obj(); self.failed(obj, obj.acquire)
        self.root.chmod(0o700)
        obj = self.obj(); moved = self.parent / 'moved'; self.root.rename(moved)
        self.root.symlink_to(moved, target_is_directory=True)
        self.failed(obj, obj.acquire)

    def test_nonexecutable_private_leaf_modes(self):
        for mode in (0o644, 0o444, 0o700, 0o500, 0, 0o4600):
            with self.subTest(mode=mode):
                self.leaf.chmod(mode); obj = self.obj(); self.failed(obj, obj.acquire)
        self.leaf.chmod(0o600)

    def test_fifo_symlink_and_hardlink_not_opened(self):
        original = os.open
        for kind in ('fifo', 'symlink', 'hardlink'):
            if self.leaf.exists() or self.leaf.is_symlink(): self.leaf.unlink()
            other = self.base / kind; other.write_bytes(self.images['fake-cli']); other.chmod(0o600)
            if kind == 'fifo': os.mkfifo(self.leaf, 0o600)
            if kind == 'symlink': self.leaf.symlink_to(other)
            if kind == 'hardlink': os.link(other, self.leaf)
            obj = self.obj(); names = []
            def spy(name, *args, **kwargs):
                names.append(name); return original(name, *args, **kwargs)
            with patch.object(os, 'open', side_effect=spy): self.failed(obj, obj.acquire)
            self.assertNotIn(binding.LEAF, names)

    def test_missing_empty_and_oversized_leaf(self):
        self.leaf.unlink(); obj = self.obj(); self.failed(obj, obj.acquire)
        for data in (b'', bytes(51), bytes(MAX_IMAGE + 1)):
            self.leaf.write_bytes(data); self.leaf.chmod(0o600)
            obj = self.obj()
            with patch.object(os, 'pread', side_effect=AssertionError('Should refuse before read')):
                self.failed(obj, obj.acquire)

    def test_open_flags_and_close_on_exec(self):
        original = os.open; calls = []
        def spy(name, flags, **kwargs):
            calls.append((name, flags)); return original(name, flags, **kwargs)
        obj = self.obj()
        with patch.object(os, 'open', side_effect=spy): obj.acquire()
        self.assertEqual([c[0] for c in calls], ['image', binding.LEAF])
        for name, flags in calls:
            self.assertEqual(flags & os.O_ACCMODE, os.O_RDONLY)
            self.assertEqual(flags & (os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC),
                             os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
            self.assertFalse(flags & (os.O_CREAT | os.O_TRUNC))
        for slot in obj._slots: self.assertFalse(os.get_inheritable(slot.number))

    def test_cloexec_loss_on_parent_or_owned_descriptors(self):
        for target in ('parent', 'root', 'image'):
            obj = self.obj(); obj.acquire()
            fd = self.parent_fd if target == 'parent' else (obj._directory if target == 'root' else obj._image).number
            os.set_inheritable(fd, True)
            self.failed(obj, obj.check)
            if target == 'parent': os.set_inheritable(fd, False)

    def test_borrowed_regular_fd_refused_and_not_closed(self):
        fd = os.open(self.leaf, os.O_RDONLY | os.O_CLOEXEC)
        try:
            s = self.root.stat()
            obj = binding.FakeImageBinding(fd, 'image', expected_directory=(s.st_dev, s.st_ino)); self.objects.append(obj)
            self.failed(obj, obj.acquire)
            os.fstat(fd)
        finally: os.close(fd)

    def test_pread_preserves_cursor(self):
        obj = self.obj(); obj.acquire()
        os.lseek(obj._image.number, 71, os.SEEK_SET)
        obj.check()
        self.assertEqual(os.lseek(obj._image.number, 0, os.SEEK_CUR), 71)

    def test_short_positive_reads_and_call_bound(self):
        original = os.pread
        obj = self.obj(); calls = []
        def short(fd, size, offset):
            calls.append(offset); return original(fd, min(size, 1000), offset)
        with patch.object(os, 'pread', side_effect=short): obj.acquire()
        self.assertGreater(len(calls), 2); self.assertLessEqual(len(calls), binding.MAX_READ_CALLS)
        obj.close(); obj = self.obj(); calls = []
        def tiny(fd, size, offset):
            calls.append(offset); return original(fd, 1, offset)
        with patch.object(os, 'pread', side_effect=tiny): self.failed(obj, obj.acquire)
        self.assertEqual(len(calls), binding.MAX_READ_CALLS)

    def test_bad_read_counts_types_and_early_eof(self):
        for result in (b'', None, bytearray(b'a'), b'x' * (len(self.images['fake-cli']) + 2)):
            obj = self.obj()
            with patch.object(os, 'pread', return_value=result): self.failed(obj, obj.acquire)
        obj = self.obj()
        with patch.object(os, 'pread', side_effect=OSError('PRIVATE TEXT')):
            with self.assertRaises(binding.BindingFault) as caught: obj.acquire()
        self.assertNotIn('PRIVATE TEXT', str(caught.exception))
        self.assertEqual(obj.status().known_fds_not_close_attempted, 0)

    def test_bytes_change_same_inode(self):
        obj = self.obj(); obj.acquire()
        data = bytearray(self.images['fake-cli']); data[-1] ^= 1
        self.leaf.write_bytes(data)
        self.failed(obj, obj.check)

    def test_name_replaced_with_identical_bytes(self):
        obj = self.obj(); obj.acquire()
        self.leaf.rename(self.base / 'old-data')
        self.leaf.write_bytes(self.images['fake-cli']); self.leaf.chmod(0o600)
        self.failed(obj, obj.check)

    def test_directory_name_replaced(self):
        obj = self.obj(); obj.acquire()
        self.root.rename(self.parent / 'old-root')
        self.root.mkdir(mode=0o700)
        self.failed(obj, obj.check)

    def test_directory_namespace_changes_poison(self):
        obj = self.obj(); obj.acquire()
        (self.root / 'unrelated').write_bytes(b'not a job')
        self.failed(obj, obj.check)

    def test_mode_link_and_timestamp_changes(self):
        obj = self.obj(); obj.acquire(); self.leaf.chmod(0o400)
        self.failed(obj, obj.check)
        self.leaf.chmod(0o600)
        obj = self.obj(); obj.acquire(); os.link(self.leaf, self.base / 'extra-link')
        self.failed(obj, obj.check); (self.base / 'extra-link').unlink()
        obj = self.obj(); obj.acquire(); s = self.leaf.stat()
        os.utime(self.leaf, ns=(s.st_atime_ns, s.st_mtime_ns - 1000000))
        self.failed(obj, obj.check)

    def test_mutation_during_read_and_after_classification(self):
        original = os.pread; changed = False
        obj = self.obj()
        def read_then_change(fd, size, offset):
            nonlocal changed
            data = original(fd, size, offset)
            if not changed:
                changed = True; self.leaf.write_bytes(self.images['fake-cli'] + b'x')
            return data
        with patch.object(os, 'pread', side_effect=read_then_change): self.failed(obj, obj.acquire)
        self.leaf.write_bytes(self.images['fake-cli'])
        obj = self.obj(); inspect = binding.inspect_pinned_fake
        def classify_then_replace(data):
            facts = inspect(data)
            self.leaf.rename(self.base / 'old-after-check')
            self.leaf.write_bytes(data); self.leaf.chmod(0o600)
            return facts
        with patch.object(binding, 'inspect_pinned_fake', side_effect=classify_then_replace): self.failed(obj, obj.acquire)

    def test_root_replaced_between_stat_and_open(self):
        original = os.open; obj = self.obj()
        def replace(name, *args, **kwargs):
            if name == 'image':
                self.root.rename(self.parent / 'before-open')
                self.root.mkdir(mode=0o700)
            return original(name, *args, **kwargs)
        with patch.object(os, 'open', side_effect=replace): self.failed(obj, obj.acquire)
        self.assertEqual(obj.status().known_fds_not_close_attempted, 0)

    def test_open_exception_and_lost_return_preserved(self):
        for target in ('image', binding.LEAF):
            obj = self.obj(); original = os.open; hidden = []
            def lose(name, *args, **kwargs):
                fd = original(name, *args, **kwargs)
                if name == target:
                    hidden.append(fd); raise OSError('injected lost open return')
                return fd
            try:
                with patch.object(os, 'open', side_effect=lose): self.failed(obj, obj.acquire)
                self.assertTrue(obj.status().acquisition_unknown)
                self.assertEqual(obj.status().known_fds_not_close_attempted, 0)
                self.assertEqual(len(hidden), 1); os.fstat(hidden[0])
            finally:
                # Test fixture knows the hidden result. The binding does NOT,
                # and its unknown status is never upgraded after fixture cleanup.
                for fd in hidden: os.close(fd)
            self.assertTrue(obj.status().acquisition_unknown)

    def test_open_without_effect_error_still_conservative(self):
        obj = self.obj()
        with patch.object(os, 'open', side_effect=OSError('injected')): self.failed(obj, obj.acquire)
        self.assertTrue(obj.status().acquisition_unknown)

    def test_close_after_effect_error_never_retries_or_closes_reused_fd(self):
        obj = self.obj(); obj.acquire(); original = os.close
        image_fd = obj._image.number; root_fd = obj._directory.number; calls = []; canary = []
        canary_path = self.base / 'canary'; canary_path.write_bytes(b'local fixture')
        def close(fd):
            calls.append(fd); original(fd)
            if fd == image_fd:
                canary.append(os.open(canary_path, os.O_RDONLY | os.O_CLOEXEC))
                raise OSError('lost close result')
        try:
            with patch.object(os, 'close', side_effect=close):
                result = obj.close(); obj.close()
            self.assertEqual(calls, [image_fd, root_fd])
            self.assertEqual(canary[0], image_fd)
            self.assertTrue(result.close_uncertain); self.assertTrue(result.failed)
            os.fstat(canary[0]); os.fstat(self.parent_fd)
        finally:
            for fd in canary: original(fd)

    def test_close_before_effect_error_does_not_skip_other_cleanup(self):
        obj = self.obj(); obj.acquire(); original = os.close; calls = []
        image_fd = obj._image.number; root_fd = obj._directory.number
        def close(fd):
            calls.append(fd)
            if fd == image_fd: raise OSError('not closed')
            original(fd)
        try:
            with patch.object(os, 'close', side_effect=close): result = obj.close(); obj.close()
            self.assertEqual(calls, [image_fd, root_fd]); self.assertTrue(result.close_uncertain)
            os.fstat(image_fd)
        finally: original(image_fd)  # fixture disposition only, not binding retry
        self.assertTrue(obj.status().close_uncertain)

    def test_cleanup_after_read_failure_and_close_interrupt(self):
        obj = self.obj(); obj.acquire(); original = os.close; calls = []
        image_fd = obj._image.number; root_fd = obj._directory.number
        def close(fd):
            calls.append(fd); original(fd)
            if fd == image_fd: raise KeyboardInterrupt()
        with patch.object(os, 'close', side_effect=close):
            with self.assertRaises(KeyboardInterrupt): obj.close()
        self.assertEqual(calls, [image_fd, root_fd]); self.assertTrue(obj.status().close_uncertain)
        obj.close()
        obj = self.obj()
        with patch.object(os, 'pread', side_effect=KeyboardInterrupt()):
            with self.assertRaises(KeyboardInterrupt): obj.acquire()
        self.assertEqual(obj.status().known_fds_not_close_attempted, 0)

    def test_reentry_poison_no_close_under_active_read(self):
        obj = self.obj(); original = os.pread; entered = False
        def read(fd, size, offset):
            nonlocal entered
            if not entered:
                entered = True
                with self.assertRaises(binding.BindingFault): obj.close()
                os.fstat(fd)  # nested close did not close underneath the active syscall
            return original(fd, size, offset)
        with patch.object(os, 'pread', side_effect=read): self.failed(obj, obj.acquire)
        self.assertEqual(obj.status().known_fds_not_close_attempted, 0)

    def test_foreign_thread_poison_owner_can_cleanup(self):
        obj = self.obj(); obj.acquire(); errors = []
        def foreign():
            try: obj.check()
            except binding.BindingFault: errors.append(True)
        thread = threading.Thread(target=foreign); thread.start(); thread.join()
        self.assertEqual(errors, [True]); self.assertEqual(obj.status().phase, 'poisoned')
        self.assertEqual(obj.status().known_fds_not_close_attempted, 2)
        obj.close(); self.assertEqual(obj.status().known_fds_not_close_attempted, 0)

    def test_one_acquisition_no_reopen_and_pre_acquire_check_fails(self):
        obj = self.obj(); obj.acquire(); self.failed(obj, obj.acquire)
        obj = self.obj(); self.failed(obj, obj.check)
        obj = self.obj(); obj.close()
        with patch.object(os, 'open', side_effect=AssertionError('No reopen')): self.failed(obj, obj.acquire)

    def test_borrowed_anchor_path_is_not_authenticated(self):
        obj = self.obj(); obj.acquire()
        self.parent.rename(self.base / 'renamed-anchor')
        result = obj.check()  # same borrowed anchor object, NOT a fixed absolute path
        self.assertFalse(result.execution_authorized)
        self.assertEqual(result.phase, 'held')

    def test_two_observers_not_a_registry_lock(self):
        a, b = self.obj(), self.obj(); a.acquire(); b.acquire(); a.close()
        self.assertEqual(b.check().phase, 'held')
        self.assertFalse((self.root / 'parent.once').exists())

    def test_pending_open_and_close_are_not_receipts(self):
        obj = self.obj(); original_open = os.open; original_close = os.close
        opening = []; closing = []
        def open_spy(*args, **kwargs):
            opening.append(obj.status())
            return original_open(*args, **kwargs)
        def close_spy(fd):
            closing.append(obj.status())
            return original_close(fd)
        with patch.object(os, 'open', side_effect=open_spy): obj.acquire()
        self.assertEqual(len(opening), 2)
        self.assertTrue(all(s.acquisition_unknown and s.phase == 'acquiring' for s in opening))
        with patch.object(os, 'close', side_effect=close_spy): result = obj.close()
        self.assertEqual(len(closing), 2)
        self.assertTrue(all(s.close_uncertain and s.phase == 'closing' for s in closing))
        self.assertFalse(result.close_uncertain)

    def test_reentry_during_open_retains_and_closes_returned_fd(self):
        original = os.open; obj = self.obj(); returned = []
        def opening(*args, **kwargs):
            with self.assertRaises(binding.BindingFault): obj.acquire()
            fd = original(*args, **kwargs); returned.append(fd)
            return fd
        with patch.object(os, 'open', side_effect=opening): self.failed(obj, obj.acquire)
        self.assertEqual(len(returned), 1)
        self.assertFalse(obj.status().acquisition_unknown)
        self.assertEqual(obj.status().known_fds_not_close_attempted, 0)
        with self.assertRaises(OSError): os.fstat(returned[0])

    def test_no_launch_network_write_or_descriptor_transfer_api(self):
        obj = self.obj()
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('No launch')), \
             patch.object(socket, 'socket', side_effect=AssertionError('No network')), \
             patch.object(os, 'execve', side_effect=AssertionError('No exec')), \
             patch.object(os, 'write', side_effect=AssertionError('No write')), \
             patch.object(os, 'chmod', side_effect=AssertionError('No chmod')):
            result = obj.acquire(); obj.check(); obj.close()
        for name in ('fileno', 'execute', 'spawn', '__enter__', '__del__'):
            self.assertFalse(hasattr(obj, name))
        with self.assertRaises(FrozenInstanceError): result.execution_authorized = True
        source = (ROOT / 'driver_reimplementation/print_image_binding.py').read_text()
        tree = ast.parse(source, feature_version=(3, 11))
        self.assertFalse(any(isinstance(n, ast.Assert) for n in ast.walk(tree)))
        os_calls = {n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and
                    isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id == 'os'}
        self.assertEqual(os_calls, {'fstat', 'stat', 'geteuid', 'open', 'pread', 'close'})


if __name__ == '__main__': unittest.main()
