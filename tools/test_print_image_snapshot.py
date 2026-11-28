# SPDX-License-Identifier: GPL-2.0-or-later
"""Private local DATA snapshot tests; no ARM loading, execution or devices."""
import ast
from dataclasses import FrozenInstanceError
import hashlib
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from driver_reimplementation import print_image_snapshot as snapshot
from driver_reimplementation.print_linux_image import REVIEWED_FAKE_DATA, PRODUCTION_SHA256

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path('analysis/reimplementation/print-usb/pi-v2-build/20261114-052202-412301/remote-evidence-reviewed/build-evidence')
CHECKPOINTS = ('directory-created', 'parent-created-entry', 'sealed-file', 'sealed-directory', 'sealed-parent-entry')


class SnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.images = {}
        for name, (size, pin) in REVIEWED_FAKE_DATA.items():
            data = (ROOT / FIXTURES / name).read_bytes()
            if len(data) != size or hashlib.sha256(data).hexdigest() != pin: raise RuntimeError('Fixture changed')
            cls.images[name] = data
        cls.data = cls.images['fake-cli']
        cls.production = (ROOT / FIXTURES / 'production-build-only/m1136-print-usb').read_bytes()
        if hashlib.sha256(cls.production).hexdigest() != PRODUCTION_SHA256: raise RuntimeError('Production DATA changed')

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.base = Path(self.tmp.name)
        self.anchor = self.base / 'anchor'; self.anchor.mkdir(mode=0o700)
        self.parent = os.open(self.anchor, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        self.objects = []

    def tearDown(self):
        for obj in self.objects: obj.close()
        os.close(self.parent); self.tmp.cleanup()

    def obj(self, name='snapshot'):
        result = snapshot.PrivateFakeSnapshot(self.parent, name)
        self.objects.append(result)
        return result

    def leaf(self, name='snapshot'):
        return self.anchor / name / 'backend.data'

    def expect_stop(self, obj, action):
        with self.assertRaises(snapshot.SnapshotFault): action()
        status = obj.status()
        self.assertTrue(status.failed); self.assertFalse(status.verified_and_held)
        self.assertFalse(status.execution_authorized)
        with self.assertRaises(snapshot.SnapshotFault): obj.prepare(self.data)
        with self.assertRaises(snapshot.SnapshotFault): obj.check()
        return status

    def test_all_five_snapshots_and_borrowed_parent(self):
        for name, data in self.images.items():
            obj = self.obj(name); result = obj.prepare(data)
            self.assertEqual(result.phase, 'held'); self.assertTrue(result.verified_and_held)
            self.assertEqual(result.checkpoints_returned, CHECKPOINTS)
            self.assertEqual(result.accepted_write_bytes, len(data))
            self.assertEqual(result.known_fds_not_close_attempted, 3)
            self.assertTrue(result.writer_close_returned and result.readback_observed and result.mode_seal_returned)
            self.assertFalse(result.acquisition_unknown or result.close_uncertain or result.write_uncertain)
            self.assertEqual(self.leaf(name).read_bytes(), data)
            self.assertEqual(self.leaf(name).stat().st_mode & 0o7777, 0o400)
            self.assertEqual((self.anchor / name).stat().st_mode & 0o7777, 0o700)
            self.assertTrue(obj.check().verified_and_held)
            result = obj.close(); self.assertFalse(result.failed)
            self.assertEqual(result.known_fds_not_close_attempted, 0)
            os.fstat(self.parent)
            self.assertEqual(self.leaf(name).read_bytes(), data)

    def test_production_unknown_and_mutable_rejected_before_mkdir(self):
        for index, data in enumerate((self.production, b'', b'x' * 100, self.data + b'x', bytearray(self.data), memoryview(self.data), None)):
            name = 'case' + str(index); obj = self.obj(name)
            with patch.object(os, 'mkdir', side_effect=AssertionError('No mkdir')):
                result = self.expect_stop(obj, lambda: obj.prepare(data))
            self.assertFalse(result.mkdir_attempted)
            self.assertFalse((self.anchor / name).exists())

    def test_bad_arguments_before_side_effects(self):
        for name in ('', '.', '..', 'a/b', '/tmp', 'a\0b', 'x' * 65, '非ASCII'):
            with self.assertRaises(snapshot.SnapshotFault): snapshot.PrivateFakeSnapshot(self.parent, name)
        for fd in (None, True, -1, '5'):
            with self.assertRaises(snapshot.SnapshotFault): snapshot.PrivateFakeSnapshot(fd, 'snapshot')

    def test_private_owned_readonly_parent_required(self):
        self.anchor.chmod(0o755)
        obj = self.obj(); self.assertFalse(self.expect_stop(obj, lambda: obj.prepare(self.data)).mkdir_attempted)
        self.anchor.chmod(0o700); os.set_inheritable(self.parent, True)
        obj = self.obj(); self.assertFalse(self.expect_stop(obj, lambda: obj.prepare(self.data)).mkdir_attempted)
        os.set_inheritable(self.parent, False)
        obj = self.obj(); uid = os.geteuid()
        with patch.object(os, 'geteuid', return_value=uid + 1): self.expect_stop(obj, lambda: obj.prepare(self.data))
        self.assertEqual(list(self.anchor.iterdir()), [])

    def test_existing_directory_file_and_symlink_untouched(self):
        for kind in ('directory', 'file', 'symlink'):
            target = self.anchor / kind
            if kind == 'directory':
                target.mkdir(mode=0o700); (target / 'keep').write_bytes(b'nonsensitive evidence')
            if kind == 'file': target.write_bytes(b'nonsensitive evidence')
            if kind == 'symlink': target.symlink_to(self.base / 'not-created')
            before = target.lstat()
            obj = self.obj(kind); status = self.expect_stop(obj, lambda: obj.prepare(self.data))
            self.assertTrue(status.mkdir_attempted); self.assertFalse(status.mkdir_returned)
            self.assertEqual(target.lstat(), before)
            self.assertFalse((self.base / 'not-created').exists())

    def test_same_name_refused_even_after_success_and_close(self):
        first = self.obj(); first.prepare(self.data); first.close()
        before = self.leaf().stat(); content = self.leaf().read_bytes()
        second = self.obj(); self.expect_stop(second, lambda: second.prepare(self.data))
        self.assertEqual(self.leaf().read_bytes(), content)
        after = self.leaf().stat()
        self.assertEqual((before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns),
                         (after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns))

    def test_real_thread_same_name_race(self):
        barrier = threading.Barrier(2); results = []
        def worker():
            obj = snapshot.PrivateFakeSnapshot(self.parent, 'race')
            try:
                barrier.wait()
                try: results.append(('ok', obj.prepare(self.data)))
                except snapshot.SnapshotFault: results.append(('refused', obj.status()))
            finally: obj.close()
        threads = [threading.Thread(target=worker) for _ in range(2)]
        for thread in threads: thread.start()
        for thread in threads: thread.join()
        self.assertEqual(sorted(x[0] for x in results), ['ok', 'refused'])
        self.assertEqual(self.leaf('race').read_bytes(), self.data)

    def test_restrictive_umask_not_repaired(self):
        obj = self.obj(); old = os.umask(0o777)
        try: status = self.expect_stop(obj, lambda: obj.prepare(self.data))
        finally: os.umask(old)
        directory = self.anchor / 'snapshot'
        try:
            self.assertEqual(directory.stat().st_mode & 0o777, 0)
            self.assertTrue(status.mkdir_returned); self.assertFalse(status.readback_observed)
        finally: directory.chmod(0o700)  # fixture-only cleanup; component never repairs it

    def test_mkdir_lost_return_preserved_without_retry(self):
        obj = self.obj(); original = os.mkdir; calls = []
        def lost(*args, **kwargs):
            calls.append(args); original(*args, **kwargs); raise OSError('lost mkdir result')
        with patch.object(os, 'mkdir', side_effect=lost): status = self.expect_stop(obj, lambda: obj.prepare(self.data))
        self.assertEqual(len(calls), 1); self.assertTrue(status.mkdir_unknown)
        self.assertFalse(status.mkdir_returned); self.assertTrue((self.anchor / 'snapshot').is_dir())
        self.assertEqual(list((self.anchor / 'snapshot').iterdir()), [])

    def test_open_lost_returns_not_guessed(self):
        original = os.open
        for index, target in enumerate(('case0', 'backend.data')):
            name = 'case' + str(index); obj = self.obj(name); hidden = []
            def lost(leaf, *args, **kwargs):
                fd = original(leaf, *args, **kwargs)
                if leaf == target:
                    hidden.append(fd); raise OSError('lost open return')
                return fd
            try:
                with patch.object(os, 'open', side_effect=lost): status = self.expect_stop(obj, lambda: obj.prepare(self.data))
                self.assertTrue(status.acquisition_unknown); self.assertEqual(len(hidden), 1)
                self.assertEqual(status.known_fds_not_close_attempted, 0); os.fstat(hidden[0])
            finally:
                for fd in hidden: os.close(fd)  # hidden result known only to fixture, no status upgrade
            self.assertTrue(obj.status().acquisition_unknown)

    def test_every_fsync_boundary_before_and_after_effect(self):
        original = os.fsync
        for boundary in range(1, 6):
            for after in (False, True):
                name = f'sync{boundary}-{int(after)}'; obj = self.obj(name); calls = []
                def sync(fd):
                    calls.append(fd)
                    if len(calls) == boundary:
                        if after: original(fd)
                        raise OSError('injected sync return loss')
                    original(fd)
                with patch.object(os, 'fsync', side_effect=sync): status = self.expect_stop(obj, lambda: obj.prepare(self.data))
                self.assertEqual(len(calls), boundary)
                self.assertEqual(status.checkpoints_returned, CHECKPOINTS[:boundary - 1])
                self.assertEqual(status.pending_checkpoint, CHECKPOINTS[boundary - 1])
                self.assertFalse(status.readback_observed or status.writer_close_returned)
                self.assertEqual(status.known_fds_not_close_attempted, 0)
                self.assertTrue((self.anchor / name).is_dir())
                if boundary <= 2: self.assertFalse(self.leaf(name).exists())
                else:
                    self.assertEqual(self.leaf(name).read_bytes(), self.data)
                    self.assertEqual(self.leaf(name).stat().st_mode & 0o777, 0o400)
                duplicate = self.obj(name); self.expect_stop(duplicate, lambda: duplicate.prepare(self.data))

    def test_checkpoint_return_is_not_postcheck_or_durability(self):
        obj = self.obj(); original = os.fsync; count = 0
        def sync(fd):
            nonlocal count
            original(fd); count += 1
            if count == 5: (self.anchor / 'snapshot' / 'unexpected').write_bytes(b'fixture')
        with patch.object(os, 'fsync', side_effect=sync): status = self.expect_stop(obj, lambda: obj.prepare(self.data))
        self.assertEqual(status.checkpoints_returned, CHECKPOINTS)
        self.assertIsNone(status.pending_checkpoint)
        self.assertFalse(status.readback_observed or status.power_loss_durability_proven)

    def test_short_writes_append_and_call_bound(self):
        original = os.write; calls = []
        def short(fd, data):
            calls.append(len(data)); os.lseek(fd, 0, os.SEEK_SET)
            return original(fd, data[:1000])
        obj = self.obj('short')
        with patch.object(os, 'write', side_effect=short): obj.prepare(self.data)
        self.assertGreater(len(calls), 1); self.assertLessEqual(len(calls), snapshot.MAX_WRITE_CALLS)
        self.assertEqual(self.leaf('short').read_bytes(), self.data)
        calls = []; obj = self.obj('bounded')
        def tiny(fd, data): calls.append(1); return original(fd, data[:1])
        with patch.object(os, 'write', side_effect=tiny): status = self.expect_stop(obj, lambda: obj.prepare(self.data))
        self.assertEqual(len(calls), snapshot.MAX_WRITE_CALLS)
        self.assertEqual(status.accepted_write_bytes, snapshot.MAX_WRITE_CALLS)
        self.assertEqual(self.leaf('bounded').stat().st_size, snapshot.MAX_WRITE_CALLS)

    def test_zero_negative_overcount_and_wrong_write_types(self):
        for index, value in enumerate((0, -1, len(self.data) + 1, True, None, 1.5)):
            obj = self.obj('bad' + str(index))
            with patch.object(os, 'write', return_value=value): status = self.expect_stop(obj, lambda: obj.prepare(self.data))
            self.assertTrue(status.write_uncertain)
            self.assertEqual(status.accepted_write_bytes, 0)
            self.assertEqual(self.leaf('bad' + str(index)).stat().st_size, 0)

    def test_partial_write_then_error_leaves_prefix(self):
        original = os.write; obj = self.obj()
        def partial(fd, data): original(fd, data[:7]); raise OSError('lost write receipt')
        with patch.object(os, 'write', side_effect=partial): status = self.expect_stop(obj, lambda: obj.prepare(self.data))
        self.assertTrue(status.write_uncertain); self.assertEqual(status.accepted_write_bytes, 0)
        self.assertEqual(self.leaf().read_bytes(), self.data[:7])
        self.assertEqual(self.leaf().stat().st_mode & 0o777, 0o600)

    def test_same_size_wrong_bytes_rejected_by_readback(self):
        original = os.write; obj = self.obj()
        def corrupt(fd, data): return original(fd, bytes(len(data)))
        with patch.object(os, 'write', side_effect=corrupt): status = self.expect_stop(obj, lambda: obj.prepare(self.data))
        self.assertTrue(status.writer_close_returned)
        self.assertEqual(status.checkpoints_returned, CHECKPOINTS)
        self.assertFalse(status.readback_observed)
        self.assertEqual(self.leaf().read_bytes(), bytes(len(self.data)))

    def test_wrong_size_after_write_stops_before_mode_seal(self):
        original = os.write; obj = self.obj()
        def extra(fd, data): original(fd, data + b'x'); return len(data)
        with patch.object(os, 'write', side_effect=extra): status = self.expect_stop(obj, lambda: obj.prepare(self.data))
        self.assertTrue(status.write_uncertain); self.assertFalse(status.mode_seal_returned)
        self.assertEqual(status.checkpoints_returned, CHECKPOINTS[:2])

    def test_fchmod_before_and_after_effect_failure(self):
        original = os.fchmod
        for after in (False, True):
            name = 'chmod' + str(int(after)); obj = self.obj(name)
            def chmod(fd, mode):
                if after: original(fd, mode)
                raise OSError('lost mode result')
            with patch.object(os, 'fchmod', side_effect=chmod): status = self.expect_stop(obj, lambda: obj.prepare(self.data))
            self.assertFalse(status.mode_seal_returned or status.writer_close_returned or status.readback_observed)
            self.assertEqual(self.leaf(name).read_bytes(), self.data)
            self.assertEqual(self.leaf(name).stat().st_mode & 0o777, 0o400 if after else 0o600)

    def test_file_created_by_other_actor_is_not_overwritten(self):
        original = os.open; obj = self.obj()
        def inject(name, *args, **kwargs):
            if name == 'backend.data':
                self.leaf().write_bytes(b'keep existing synthetic data'); self.leaf().chmod(0o600)
            return original(name, *args, **kwargs)
        with patch.object(os, 'open', side_effect=inject): status = self.expect_stop(obj, lambda: obj.prepare(self.data))
        self.assertTrue(status.acquisition_unknown)
        self.assertEqual(self.leaf().read_bytes(), b'keep existing synthetic data')
        self.assertEqual(self.leaf().stat().st_mode & 0o777, 0o600)

    def test_file_link_or_name_changed_during_write(self):
        original = os.write
        for how in ('link', 'replace', 'directory'):
            obj = self.obj(how)
            def change(fd, data):
                count = original(fd, data)
                if how == 'link': os.link(self.leaf(how), self.base / 'alias')
                if how == 'replace':
                    self.leaf(how).rename(self.base / 'old-leaf')
                    self.leaf(how).write_bytes(data); self.leaf(how).chmod(0o600)
                if how == 'directory':
                    (self.anchor / how).rename(self.anchor / 'moved')
                    (self.anchor / how).mkdir(mode=0o700)
                return count
            with patch.object(os, 'write', side_effect=change): status = self.expect_stop(obj, lambda: obj.prepare(self.data))
            self.assertFalse(status.mode_seal_returned or status.readback_observed)

    def test_writer_close_failure_stops_before_reader(self):
        original = os.close
        for after in (False, True):
            obj = self.obj('close' + str(int(after))); leaked = []; calls = []
            def close(fd):
                calls.append(fd)
                if obj._writer is not None and fd == obj._writer.number:
                    if after: original(fd)
                    else: leaked.append(fd)
                    raise OSError('lost writer close result')
                original(fd)
            try:
                with patch.object(os, 'close', side_effect=close), \
                     patch.object(snapshot, 'FakeImageBinding', side_effect=AssertionError('No reader after close uncertainty')):
                    status = self.expect_stop(obj, lambda: obj.prepare(self.data)); obj.close()
                self.assertEqual(len(calls), 2); self.assertTrue(status.close_uncertain)
                self.assertFalse(status.writer_close_returned or status.readback_observed)
                self.assertEqual(status.known_fds_not_close_attempted, 0)
            finally:
                for fd in leaked: original(fd)  # fixture knows injection; component does not retry

    def test_writer_closed_before_readonly_acquisition(self):
        original = snapshot.FakeImageBinding; obj = self.obj(); observed = []
        def constructor(*args, **kwargs):
            observed.append(obj.status())
            with self.assertRaises(OSError): os.fstat(obj._writer.number)
            return original(*args, **kwargs)
        with patch.object(snapshot, 'FakeImageBinding', side_effect=constructor): obj.prepare(self.data)
        self.assertEqual(len(observed), 1)
        self.assertTrue(observed[0].writer_close_returned)
        self.assertEqual(observed[0].checkpoints_returned, CHECKPOINTS)

    def test_replacement_between_writer_close_and_reader_not_adopted(self):
        original = snapshot.FakeImageBinding; obj = self.obj()
        def swap(*args, **kwargs):
            self.leaf().rename(self.base / 'original')
            self.leaf().write_bytes(self.data); self.leaf().chmod(0o400)
            return original(*args, **kwargs)
        with patch.object(snapshot, 'FakeImageBinding', side_effect=swap): status = self.expect_stop(obj, lambda: obj.prepare(self.data))
        self.assertFalse(status.readback_observed)
        self.assertEqual(status.known_fds_not_close_attempted, 0)

    def test_reader_unknown_open_propagates_without_guessing(self):
        original = os.open; obj = self.obj(); hidden = []
        def lose(name, flags, *args, **kwargs):
            fd = original(name, flags, *args, **kwargs)
            if name == 'backend.data' and flags & os.O_ACCMODE == os.O_RDONLY:
                hidden.append(fd); raise OSError('lost readonly open')
            return fd
        try:
            with patch.object(os, 'open', side_effect=lose): status = self.expect_stop(obj, lambda: obj.prepare(self.data))
            self.assertTrue(status.acquisition_unknown); self.assertTrue(status.reader.acquisition_unknown)
            self.assertFalse(status.readback_observed); self.assertEqual(len(hidden), 1)
        finally:
            for fd in hidden: os.close(fd)
        self.assertTrue(obj.status().acquisition_unknown)

    def test_reader_close_return_loss_still_closes_creator_directory(self):
        obj = self.obj(); obj.prepare(self.data); reader = obj._reader; original = reader.close; calls = []
        def lost(): calls.append(1); original(); raise OSError('lost reader close return')
        with patch.object(reader, 'close', side_effect=lost): result = obj.close(); obj.close()
        self.assertEqual(calls, [1]); self.assertTrue(result.close_uncertain)
        self.assertTrue(result.failed); self.assertEqual(result.known_fds_not_close_attempted, 0)
        with self.assertRaises(OSError): os.fstat(obj._root.number)

    def test_creator_close_failure_does_not_retry(self):
        obj = self.obj(); obj.prepare(self.data); original = os.close; calls = []
        root_fd = obj._root.number
        def close(fd):
            calls.append(fd); original(fd)
            if fd == root_fd: raise OSError('lost creator close receipt')
        with patch.object(os, 'close', side_effect=close): result = obj.close(); obj.close()
        self.assertEqual(calls.count(root_fd), 1); self.assertTrue(result.close_uncertain)
        self.assertEqual(len(calls), 3)

    def test_failure_during_cleanup_preserves_interrupt_and_continues(self):
        obj = self.obj(); original_write = os.write; original_close = os.close; calls = []
        def write(fd, data): original_write(fd, data[:3]); raise KeyboardInterrupt()
        def close(fd):
            calls.append(fd); original_close(fd)
            if obj._writer is not None and fd == obj._writer.number: raise OSError('close failure')
        with patch.object(os, 'write', side_effect=write), patch.object(os, 'close', side_effect=close):
            with self.assertRaises(KeyboardInterrupt): obj.prepare(self.data)
        self.assertEqual(len(calls), 2); self.assertTrue(obj.status().close_uncertain)
        self.assertEqual(self.leaf().read_bytes(), self.data[:3])

    def test_post_success_change_poison_no_reseal_or_sync(self):
        obj = self.obj(); obj.prepare(self.data)
        self.leaf().chmod(0o600); self.leaf().write_bytes(self.data + b'x')
        with patch.object(os, 'fsync', side_effect=AssertionError('No repair sync')):
            status = self.expect_stop(obj, obj.check)
        self.assertTrue(status.readback_observed)  # historical receipt, not current validity
        self.assertFalse(status.verified_and_held)
        self.assertEqual(self.leaf().read_bytes(), self.data + b'x')

    def test_no_reentry_at_mkdir_write_sync_or_readback(self):
        for boundary in ('mkdir', 'write', 'fsync', 'pread'):
            obj = self.obj(boundary); original = getattr(os, boundary); seen = []
            def call(*args, **kwargs):
                if not seen:
                    seen.append(1)
                    with self.assertRaises(snapshot.SnapshotFault): obj.close()
                return original(*args, **kwargs)
            with patch.object(os, boundary, side_effect=call): status = self.expect_stop(obj, lambda: obj.prepare(self.data))
            self.assertEqual(seen, [1]); self.assertEqual(status.known_fds_not_close_attempted, 0)

    def test_foreign_thread_poison_owner_cleanup(self):
        obj = self.obj(); obj.prepare(self.data); result = []
        def foreign():
            try: obj.check()
            except snapshot.SnapshotFault: result.append(True)
        thread = threading.Thread(target=foreign); thread.start(); thread.join()
        self.assertEqual(result, [True]); self.assertTrue(obj.status().failed)
        self.assertEqual(obj.status().known_fds_not_close_attempted, 3)
        obj.close(); self.assertEqual(obj.status().known_fds_not_close_attempted, 0)

    def test_pending_actions_are_not_return_receipts(self):
        obj = self.obj(); original_mkdir = os.mkdir; original_sync = os.fsync; original_close = os.close
        during = []
        def mkdir(*args, **kwargs): during.append(('mkdir', obj.status())); return original_mkdir(*args, **kwargs)
        def sync(fd): during.append(('sync', obj.status())); return original_sync(fd)
        def close(fd): during.append(('close', obj.status())); return original_close(fd)
        with patch.object(os, 'mkdir', side_effect=mkdir), patch.object(os, 'fsync', side_effect=sync), patch.object(os, 'close', side_effect=close):
            obj.prepare(self.data); obj.close()
        self.assertTrue(next(s for k, s in during if k == 'mkdir').mkdir_unknown)
        self.assertTrue(all(s.pending_checkpoint in CHECKPOINTS for k, s in during if k == 'sync'))
        self.assertTrue(all(s.close_uncertain for k, s in during if k == 'close'))

    def test_close_before_prepare_and_second_prepare_do_not_restart(self):
        obj = self.obj('closed'); obj.close(); self.expect_stop(obj, lambda: obj.prepare(self.data))
        self.assertFalse((self.anchor / 'closed').exists())
        obj = self.obj('twice'); obj.prepare(self.data)
        self.expect_stop(obj, lambda: obj.prepare(self.data))
        self.assertEqual(self.leaf('twice').read_bytes(), self.data)

    def test_anchor_rename_not_path_authentication_and_other_names_not_locked(self):
        a = self.obj('a'); b = self.obj('b'); a.prepare(self.data); b.prepare(self.data)
        self.anchor.rename(self.base / 'renamed')
        self.assertTrue(a.check().verified_and_held); self.assertTrue(b.check().verified_and_held)
        self.assertFalse((self.base / 'renamed' / 'parent.once').exists())

    def test_single_entry_nlink_accounting_is_narrow_and_not_a_refresh_api(self):
        # Model only the 0/+1 relationship. This is NOT Linux filesystem proof.
        directory = self.anchor / 'accounting'; directory.mkdir(mode=0o700)
        (directory / 'backend.data').write_bytes(b'fixture')
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        obj = self.obj('accounting'); obj._root = SimpleNamespace(number=fd)
        current = snapshot._identity(os.fstat(fd))
        try:
            for delta in (0, 1):
                previous = list(current); previous[5] -= delta; obj._root_identity = tuple(previous)
                obj._root_ok(after_create=True)
                self.assertEqual(obj._root_identity, current)
            for delta in (-1, 2):
                previous = list(current); previous[5] -= delta; obj._root_identity = tuple(previous)
                with self.assertRaises(snapshot.SnapshotFault): obj._root_ok(after_create=True)
            previous = list(current); previous[5] -= 1; obj._root_identity = tuple(previous)
            with self.assertRaises(snapshot.SnapshotFault): obj._root_ok()
        finally: os.close(fd)

    def test_unittest_failure_reporting_not_shadowed(self):
        self.assertIs(type(self).fail, unittest.TestCase.fail)
        with self.assertRaises(AssertionError): self.assertEqual(1, 2)

    def test_no_exec_rollback_or_public_handoff_and_no_assert_guards(self):
        obj = self.obj()
        def forbidden(*args, **kwargs): raise AssertionError('Forbidden operation')
        with patch.object(os, 'unlink', forbidden), patch.object(os, 'rmdir', forbidden), \
             patch.object(os, 'rename', forbidden), patch.object(os, 'ftruncate', forbidden), \
             patch.object(os, 'execve', forbidden), patch.object(subprocess, 'Popen', forbidden), \
             patch.object(socket, 'socket', forbidden):
            result = obj.prepare(self.data); obj.check(); obj.close()
        for name in ('fileno', 'handoff', 'execute', '__enter__', '__del__'): self.assertFalse(hasattr(obj, name))
        with self.assertRaises(FrozenInstanceError): result.execution_authorized = True
        for field in ('execution_authorized', 'executable_fd_bound', 'running_image_attested',
                      'dependency_closure_verified', 'power_loss_durability_proven'):
            self.assertIs(getattr(result, field), False)
        tree = ast.parse((ROOT / 'driver_reimplementation/print_image_snapshot.py').read_text(), feature_version=(3, 11))
        self.assertFalse(any(isinstance(n, ast.Assert) for n in ast.walk(tree)))
        calls = {n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                 and isinstance(n.func.value, ast.Name) and n.func.value.id == 'os'}
        self.assertEqual(calls, {'geteuid', 'fstat', 'stat', 'listdir', 'open', 'mkdir', 'write', 'fchmod', 'fsync', 'close'})


if __name__ == '__main__': unittest.main()
