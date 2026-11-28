"""Real local file durability boundaries + synthetic PRINT traces; no USB/SSH."""
from dataclasses import FrozenInstanceError, replace
import errno
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import threading
import unittest
from unittest.mock import patch

from driver_reimplementation import print_transaction as tx
from driver_reimplementation.print_export import export_bundle
from driver_reimplementation.print_input import prepare_job
from driver_reimplementation.print_render import RenderPlan
from driver_reimplementation.print_zjs import MonoPage


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(value):
    return (json.dumps(value, sort_keys=True) + '\n').encode()


class Files(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='m1136-print-journal-')
        self.root = Path(self.temp.name)
        os.chmod(self.root, 0o700)  # Explicit fixture modes, independent of umask.
        prepared = prepare_job((b'P5\n2 2\n255\n\0\x7f\x80\xff',),
                               MonoPage(2, 2, 600, 600, 9, 7, 0, 0),
                               RenderPlan(0, False, 0, 0, 'threshold', 128, 0, 0),
                               stripe_height=128, codec='two-line-at16', max_job_bytes=10000)
        self.bundle = self.root / 'bundle'
        export_bundle(prepared, self.bundle)
        self.manifest = (self.bundle / 'manifest.json').read_bytes()
        self.data = prepared.job
        self.pins = dict(manifest_sha256=digest(self.manifest), job_sha256=digest(self.data),
                         job_bytes=len(self.data))
        self.job = tx.VerifiedJob(self.manifest, self.data, **self.pins)
        self.registry = self.root / 'registry'
        self.registry.mkdir(mode=0o700)
        self.registry_fd = os.open(self.registry, os.O_RDONLY | os.O_DIRECTORY)
        self.bundle_fd = os.open(self.bundle, os.O_RDONLY | os.O_DIRECTORY)
        self.journals = []

    def tearDown(self):
        for journal in self.journals:
            try:
                journal.close()
            except (tx.TransactionFault, OSError):
                # Fault tests deliberately retain uncertain metadata. They do
                # not guess/reclose fds. All actual known test fds are closed.
                pass
        os.close(self.registry_fd)
        os.close(self.bundle_fd)
        self.temp.cleanup()

    def make(self, approval='SYNTHETIC-ONLY', **kwargs):
        args = dict(approval_id=approval, target_sha256=digest(b'TEST-M1136'),
                    backend_sha256=digest(b'OFFLINE-MODEL-NOT-A-BINARY'))
        args.update(kwargs)
        journal = tx.AttemptJournal(self.job, **args)
        self.journals.append(journal)
        return journal

    def ready(self, approval='SYNTHETIC-ONLY'):
        journal = self.make(approval)
        journal.create(self.registry_fd)
        journal.start()
        for op in ('initialize', 'open', 'claim'):
            journal.begin(op)
            journal.returned(0)
        return journal

    def cleanup_trace(self, journal):
        for op in ('release', 'close', 'exit'):
            journal.begin(op)
            journal.returned(0 if op == 'release' else None)

    def contents(self, journal):
        return (self.registry / journal.name).read_bytes()

    def changed_manifest(self, modify):
        value = json.loads(self.manifest)
        modify(value)
        raw = encoded(value)
        return tx.VerifiedJob(raw, self.data, digest(raw), digest(self.data), len(self.data))


class ApprovalTests(Files):
    def test_real_export_and_exact_buffer(self):
        loaded = tx.load_verified_job(self.bundle_fd, **self.pins)
        self.assertEqual(loaded, self.job)
        self.assertIs(type(loaded.data), bytes)
        with self.assertRaises(FrozenInstanceError):
            loaded.data = b'changed'

    def test_source_replacement_does_not_change_verified_buffer(self):
        loaded = tx.load_verified_job(self.bundle_fd, **self.pins)
        (self.bundle / 'offline-only.job').write_bytes(b'new path contents')
        self.assertEqual(loaded.data, self.data)
        with self.assertRaises(tx.TransactionFault):
            tx.load_verified_job(self.bundle_fd, **self.pins)

    def test_original_images_are_not_opened_or_certified(self):
        for path in self.bundle.glob('page-*'):
            path.unlink()  # Synthetic temporary files only.
        self.assertEqual(tx.load_verified_job(self.bundle_fd, **self.pins), self.job)

    def test_external_digest_pins_cannot_be_taken_from_candidate(self):
        for field in ('manifest_sha256', 'job_sha256'):
            with self.subTest(field=field), self.assertRaises(tx.TransactionFault):
                tx.VerifiedJob(self.manifest, self.data, **{**self.pins, field: '0' * 64})

    def test_manifest_mismatch_stops_before_job_read(self):
        (self.bundle / 'manifest.json').write_bytes(self.manifest + b' ')
        with patch.object(tx, '_read_at', wraps=tx._read_at) as read:
            with self.assertRaises(tx.TransactionFault):
                tx.load_verified_job(self.bundle_fd, **self.pins)
        self.assertEqual([call.args[1] for call in read.call_args_list], ['manifest.json'])

    def test_pin_syntax_and_exact_size_types(self):
        for value in (None, 0, 'f' * 63, 'F' * 64, '../' + 'a' * 61):
            with self.subTest(value=value), self.assertRaises(tx.TransactionFault):
                replace(self.job, manifest_sha256=value)
        for value in (False, True, 0, -1, 1.0, tx.MAX_STREAM + 1, len(self.data) + 1):
            with self.subTest(value=value), self.assertRaises(tx.TransactionFault):
                replace(self.job, job_bytes=value)

    def test_immutable_and_bounded_inputs(self):
        for field, values in (('data', (bytearray(self.data), memoryview(self.data), None)),
                              ('manifest', (bytearray(self.manifest), b'', b' ' * (tx.MAX_MANIFEST + 1)))):
            for value in values:
                with self.subTest(field=field), self.assertRaises(tx.TransactionFault):
                    replace(self.job, **{field: value})

    def test_bad_json_duplicate_keys_numbers_depth_and_encoding(self):
        candidates = [b'{"format":1,"format":2}', b'{"nested":{"x":1,"x":2}}',
                      b'{"x":NaN}', b'{"x":1.0}', b'{"x":1e10000}', b'{"x":Infinity}',
                      b'\xff', b'{}{}', b'null', b'[]', b'[' * 1500 + b']' * 1500]
        for raw in candidates:
            with self.subTest(raw_size=len(raw)), self.assertRaises(tx.TransactionFault):
                replace(self.job, manifest=raw, manifest_sha256=digest(raw))

    def test_manifest_semantic_fields(self):
        edits = [('format', 'other'), ('transport_attempted', 0),
                 ('device_acceptance_verified', True), ('pages', []), ('pages', [None]),
                 ('pages', [{}] * 33), ('files', []), ('max_job_bytes', True)]
        for key, value in edits:
            with self.subTest(key=key, value=value), self.assertRaises(tx.TransactionFault):
                self.changed_manifest(lambda m: m.update({key: value}))

    def test_job_entry_hash_size_and_keys(self):
        for field, value in (('sha256', '1' * 64), ('bytes', True), ('bytes', len(self.data) - 1), ('extra', 0)):
            with self.subTest(field=field), self.assertRaises(tx.TransactionFault):
                self.changed_manifest(lambda m: m['files']['offline-only.job'].update({field: value}))

    def test_page_names_parameters_and_geometry(self):
        edits = [('input', '../outside'), ('rendered', '/tmp/out'), ('codec', 'unknown'),
                 ('input_width', True), ('input_height', 999), ('stripe_height', 0),
                 ('raster_width', 33), ('input_pixel_sha256', 'bad'), ('settings', {}),
                 ('render_plan', {'rotation': 0})]
        for key, value in edits:
            with self.subTest(key=key), self.assertRaises(tx.TransactionFault):
                self.changed_manifest(lambda m: m['pages'][0].update({key: value}))

    def test_unknown_file_name_rejected(self):
        with self.assertRaises(tx.TransactionFault):
            self.changed_manifest(lambda m: m['files'].update({'../escape': {'bytes': 1, 'sha256': '0'*64}}))

    def test_envelope_is_checked_even_when_pins_match(self):
        for data in (b'x' + self.data[1:], self.data[:-1] + b'x'):
            manifest = json.loads(self.manifest)
            manifest['files']['offline-only.job']['sha256'] = digest(data)
            raw = encoded(manifest)
            with self.assertRaises(tx.TransactionFault):
                tx.VerifiedJob(raw, data, digest(raw), digest(data), len(data))

    def test_nonprivate_parent_and_leaf_rejected_without_chmod(self):
        os.chmod(self.bundle, 0o755)
        with self.assertRaises(tx.TransactionFault):
            tx.load_verified_job(self.bundle_fd, **self.pins)
        self.assertEqual(self.bundle.stat().st_mode & 0o777, 0o755)
        os.chmod(self.bundle, 0o700)
        os.chmod(self.bundle / 'offline-only.job', 0o644)
        with self.assertRaises(tx.TransactionFault):
            tx.load_verified_job(self.bundle_fd, **self.pins)
        self.assertEqual((self.bundle / 'offline-only.job').stat().st_mode & 0o777, 0o644)

    def test_symlink_hardlink_fifo_and_directory_rejected(self):
        leaf = self.bundle / 'offline-only.job'
        original = self.bundle / 'kept-job'
        leaf.rename(original)
        for kind in ('symlink', 'hardlink', 'fifo', 'directory'):
            with self.subTest(kind=kind):
                if kind == 'symlink': leaf.symlink_to(original)
                elif kind == 'hardlink': os.link(original, leaf)
                elif kind == 'fifo': os.mkfifo(leaf, 0o600)
                else: leaf.mkdir(mode=0o700)
                with self.assertRaises(tx.TransactionFault):
                    tx.load_verified_job(self.bundle_fd, **self.pins)
                if kind == 'directory': leaf.rmdir()
                else: leaf.unlink()

    def test_append_during_read_is_detected(self):
        read = os.read
        def mutate(fd, size):
            result = read(fd, size)
            with (self.bundle / 'manifest.json').open('ab') as stream:
                stream.write(b' ')
            return result
        with patch.object(tx.os, 'read', side_effect=mutate), self.assertRaises(tx.TransactionFault):
            tx.load_verified_job(self.bundle_fd, **self.pins)


class JournalTests(Files):
    def test_full_model_roundtrip_never_asserts_hardware_success(self):
        journal = self.ready()
        journal.begin('bulk', offset=0, length=len(self.data))
        journal.returned(0, count=len(self.data))
        self.cleanup_trace(journal)
        journal.finish()
        journal.close()
        result = tx.inspect_journal(self.contents(journal))
        self.assertTrue(result['file_consistent'])
        self.assertTrue(result['terminal_record_present'])
        self.assertFalse(result['safe_to_retry'])
        self.assertFalse(result['device_print_verified'])
        self.assertEqual(result['native_outcome'], 'not-established')
        self.assertEqual(result['durability'], 'not-inferable-from-file')
        self.assertEqual(journal.status()['model_confirmed_bytes'], len(self.data))
        self.assertEqual((self.registry / journal.name).stat().st_mode & 0o777, 0o600)
        self.assertNotIn(self.data, self.contents(journal))
        self.assertNotIn(b'TEST-M1136', self.contents(journal))

    def test_normal_file_short_writes_complete_without_replaying_prefix(self):
        write = os.write
        with patch.object(tx.os, 'write', side_effect=lambda fd, data: write(fd, data[:31])):
            journal = self.ready()
            journal.finish()
        self.assertTrue(tx.inspect_journal(self.contents(journal))['file_consistent'])

    def test_duplicate_id_after_close_and_changed_binding_is_blocked(self):
        first = self.make()
        first.create(self.registry_fd)
        first.close()
        old = self.contents(first)
        second = self.make(target_sha256=digest(b'different target'))
        with self.assertRaises(FileExistsError):
            second.create(self.registry_fd)
        self.assertEqual(self.contents(first), old)

    def test_same_id_parallel_creators_only_one_wins(self):
        barrier = threading.Barrier(2)
        results = []
        def worker():
            journal = tx.AttemptJournal(self.job, approval_id='RACE', target_sha256='1'*64, backend_sha256='2'*64)
            try:
                barrier.wait(timeout=5)
                journal.create(self.registry_fd)
                results.append('created')
            except FileExistsError:
                results.append('exists')
            finally:
                try: journal.close()
                except tx.TransactionFault: pass
        workers = [threading.Thread(target=worker) for _ in range(2)]
        for thread in workers: thread.start()
        for thread in workers: thread.join(timeout=10)
        self.assertTrue(all(not t.is_alive() for t in workers))
        self.assertCountEqual(results, ['created', 'exists'])
        self.assertEqual(len(list(self.registry.iterdir())), 1)

    def test_registry_name_is_read_only(self):
        journal = self.make()
        with self.assertRaises(AttributeError):
            journal.name = '../different-attempt'
        journal.create(self.registry_fd)
        self.assertEqual(journal.name, digest(b'SYNTHETIC-ONLY') + '.journal')

    def test_identity_validation_before_registration(self):
        for approval in ('', '../escape', '/absolute', 'x'*65, '个人信息'):
            with self.subTest(approval=approval), self.assertRaises(tx.TransactionFault):
                self.make(approval)
        with self.assertRaises(tx.TransactionFault): self.make(backend_sha256='bad')
        self.assertEqual(list(self.registry.iterdir()), [])

    def test_nonprivate_registry_rejected(self):
        os.chmod(self.registry, 0o755)
        journal = self.make()
        with self.assertRaises(tx.TransactionFault): journal.create(self.registry_fd)
        self.assertEqual(self.registry.stat().st_mode & 0o777, 0o755)
        self.assertEqual(list(self.registry.iterdir()), [])

    def test_consumed_empty_marker_is_not_repaired(self):
        journal = self.make()
        (self.registry / journal.name).touch(mode=0o600)
        with self.assertRaises(FileExistsError): journal.create(self.registry_fd)
        self.assertEqual(self.contents(journal), b'')
        self.assertFalse(tx.inspect_journal(b'')['safe_to_retry'])

    def test_create_sync_failures_preserve_consumption(self):
        sync = os.fsync
        for fail_call in (1, 2):
            with self.subTest(fail_call=fail_call):
                journal = self.make('SYNC-' + str(fail_call))
                calls = []
                def fail(fd):
                    calls.append(fd)
                    if len(calls) == fail_call: raise OSError(errno.EIO, 'injected sync failure')
                    return sync(fd)
                with patch.object(tx.os, 'fsync', side_effect=fail), self.assertRaises(OSError):
                    journal.create(self.registry_fd)
                self.assertTrue(journal.status()['failed'])
                self.assertTrue((self.registry / journal.name).exists())
                with self.assertRaises(tx.TransactionFault): journal.start()

    def test_startup_sync_failure_prevents_model_call(self):
        journal = self.make()
        journal.create(self.registry_fd)
        calls = []
        with patch.object(tx.os, 'fsync', side_effect=OSError(errno.ENOSPC, 'injected')):
            with self.assertRaises(OSError):
                journal.start()
                calls.append('would initialize')
        self.assertEqual(calls, [])
        with self.assertRaises(tx.TransactionFault): journal.begin('initialize')

    def test_intent_sync_failure_prevents_model_bulk(self):
        journal = self.ready()
        calls = []
        with patch.object(tx.os, 'fsync', side_effect=OSError(errno.EIO, 'injected')):
            with self.assertRaises(OSError):
                journal.begin('bulk', offset=0, length=len(self.data))
                calls.append('would bulk')
        self.assertEqual(calls, [])
        self.assertEqual(journal.status()['pending_operation'], 'bulk')
        self.assertEqual(tx.inspect_journal(self.contents(journal))['pending_operation'], 'bulk')

    def test_return_sync_failure_cannot_authorize_next_chunk(self):
        journal = self.ready()
        journal.begin('bulk', offset=0, length=10)
        with patch.object(tx.os, 'fsync', side_effect=OSError(errno.EIO, 'injected')), self.assertRaises(OSError):
            journal.returned(0, count=10)
        with self.assertRaises(tx.TransactionFault): journal.begin('bulk', offset=10, length=10)
        self.assertEqual(journal.status()['model_confirmed_bytes'], 0)
        self.assertTrue(journal.status()['failed'])

    def test_complete_disk_bytes_do_not_prove_sync_returned(self):
        journal = self.ready()
        with patch.object(tx.os, 'fsync', side_effect=OSError(errno.EIO, 'injected')), self.assertRaises(OSError):
            journal.finish()
        inspected = tx.inspect_journal(self.contents(journal))
        self.assertTrue(inspected['file_consistent'])
        self.assertTrue(journal.status()['failed'])
        self.assertFalse(inspected['safe_to_retry'])
        self.assertEqual(inspected['durability'], 'not-inferable-from-file')

    def test_error_after_positive_disk_effect_is_not_replayed(self):
        journal = self.ready()
        write = os.write
        def fail_after(fd, data):
            write(fd, data[:7])
            raise OSError(errno.EIO, 'injected after positive effect')
        with patch.object(tx.os, 'write', side_effect=fail_after) as mocked:
            with self.assertRaises(OSError): journal.begin('bulk', offset=0, length=10)
            with self.assertRaises(tx.TransactionFault): journal.begin('bulk', offset=0, length=10)
        self.assertEqual(mocked.call_count, 1)
        self.assertFalse(tx.inspect_journal(self.contents(journal))['file_consistent'])

    def test_invalid_file_progress_and_write_budget(self):
        for index, progress in enumerate((0, -1, True, 999999, 1)):
            journal = self.make('PROGRESS-' + str(index))
            with patch.object(tx.os, 'write', return_value=progress), self.assertRaises(tx.TransactionFault):
                journal.create(self.registry_fd)
            self.assertTrue(journal.status()['failed'])

    def test_timeout_partial_full_short_and_invalid_counts_stop(self):
        cases = ((-7, 10, 10), (-7, len(self.data), len(self.data)),
                 (0, 0, 0), (0, 10, 10), (-9, 10, 0), (0, -1, 0),
                 (0, None, 0), (0, len(self.data)+1, 0))
        for index, (rc, count, confirmed) in enumerate(cases):
            with self.subTest(rc=rc, count=count):
                journal = self.ready('COUNT-' + str(index))
                journal.begin('bulk', offset=0, length=len(self.data))
                journal.returned(rc, count=count)
                self.assertTrue(journal.status()['model_stopped'])
                self.assertEqual(journal.status()['model_confirmed_bytes'], confirmed)
                # Cleanup is still recordable without upgrading transfer result.
                self.cleanup_trace(journal)
                journal.finish()
                self.assertFalse(tx.inspect_journal(self.contents(journal))['device_print_verified'])

    def test_short_transfer_cannot_be_resumed(self):
        journal = self.ready()
        journal.begin('bulk', offset=0, length=20)
        journal.returned(0, count=10)
        with self.assertRaises(tx.TransactionFault): journal.begin('bulk', offset=10, length=10)

    def test_no_overlap_or_unreturned_finish(self):
        for index, action in enumerate(('begin', 'finish', 'return')):
            journal = self.ready('PENDING-' + str(index))
            if action == 'return':
                with self.assertRaises(tx.TransactionFault): journal.returned(0)
            else:
                journal.begin('bulk', offset=0, length=10)
                with self.assertRaises(tx.TransactionFault):
                    if action == 'begin': journal.begin('bulk', offset=0, length=10)
                    else: journal.finish()

    def test_bad_offsets_lengths_void_codes_and_repeated_calls(self):
        for index, (offset, length) in enumerate(((1, 1), (0, 0), (0, True), (0, len(self.data)+1))):
            journal = self.ready('BOUND-' + str(index))
            with self.assertRaises(tx.TransactionFault): journal.begin('bulk', offset=offset, length=length)
        journal = self.ready('VOID')
        journal.begin('close')
        with self.assertRaises(tx.TransactionFault): journal.returned(0)
        journal = self.ready('REPEATED')
        with self.assertRaises(tx.TransactionFault): journal.begin('claim')

    def test_release_failure_is_not_erased_by_void_close(self):
        journal = self.ready()
        journal.begin('release')
        journal.returned(-1)
        journal.begin('close')
        journal.returned(None)
        journal.begin('exit')
        journal.returned(None)
        journal.finish()
        self.assertTrue(journal.status()['model_stopped'])

    def test_out_of_order_initialization_and_start_are_refused(self):
        journal = self.make()
        journal.create(self.registry_fd)
        with self.assertRaises(tx.TransactionFault): journal.begin('initialize')
        other = self.make('OTHER')
        other.create(self.registry_fd)
        other.start()
        with self.assertRaises(tx.TransactionFault): other.begin('open')

    def test_wrong_thread_cannot_use_journal(self):
        journal = self.make()
        journal.create(self.registry_fd)
        errors = []
        def worker():
            try: journal.start()
            except tx.TransactionFault: errors.append('refused')
        worker_thread = threading.Thread(target=worker)
        worker_thread.start()
        worker_thread.join(timeout=5)
        self.assertEqual(errors, ['refused'])
        journal.start()

    def test_reentrant_use_poisoned(self):
        journal = self.make()
        journal.create(self.registry_fd)
        with patch.object(tx.os, 'write', side_effect=lambda *_: journal.start()), self.assertRaises(tx.TransactionFault):
            journal.start()
        self.assertTrue(journal.status()['failed'])

    def test_interrupt_at_sync_poisoned(self):
        journal = self.make()
        journal.create(self.registry_fd)
        with patch.object(tx.os, 'fsync', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            journal.start()
        self.assertTrue(journal.status()['failed'])

    def test_close_once_and_no_finalizer(self):
        journal = self.make()
        journal.create(self.registry_fd)
        journal.close()
        with patch.object(tx.os, 'close', side_effect=AssertionError('must not close again')):
            journal.close()
        with self.assertRaises(tx.TransactionFault): journal.start()
        self.assertNotIn('__del__', tx.AttemptJournal.__dict__)

    def test_close_error_after_real_close_not_retried(self):
        journal = self.make()
        journal.create(self.registry_fd)
        close = os.close
        calls = []
        def ambiguous(fd):
            calls.append(fd)
            close(fd)
            if len(calls) == 1: raise OSError(errno.EIO, 'injected lost close result')
        with patch.object(tx.os, 'close', side_effect=ambiguous):
            with self.assertRaises(OSError): journal.close()
            with self.assertRaises(tx.TransactionFault): journal.close()
        self.assertEqual(len(calls), 2)
        self.assertEqual(journal.status()['uncertain_closes'], 1)

    def test_event_budget_stops_before_write(self):
        journal = self.ready()
        with patch.object(tx, 'MAX_EVENTS', journal._sequence), patch.object(tx.os, 'write') as write:
            with self.assertRaises(tx.TransactionFault): journal.begin('bulk', offset=0, length=10)
        write.assert_not_called()


class InspectionTests(Files):
    def complete(self):
        journal = self.ready()
        journal.finish()
        return self.contents(journal)

    def test_every_truncation_of_complete_file_fails_closed(self):
        data = self.complete()
        for size in range(len(data)):
            result = tx.inspect_journal(data[:size])
            self.assertFalse(result['file_consistent'], size)
            self.assertFalse(result['safe_to_retry'], size)
        self.assertTrue(tx.inspect_journal(data)['file_consistent'])

    def test_corruption_tail_and_sequence(self):
        data = self.complete()
        for changed in (b'x'+data[1:], data+b'x', data[:-1]+b'x',
                        data[:len(tx.MAGIC)] + b'\xff' + data[len(tx.MAGIC)+1:]):
            with self.subTest(size=len(changed)):
                result = tx.inspect_journal(changed)
                self.assertFalse(result['file_consistent'])
                self.assertFalse(result['safe_to_retry'])

    def test_pending_intent_survives_missing_return(self):
        journal = self.ready()
        journal.begin('bulk', offset=0, length=10)
        result = tx.inspect_journal(self.contents(journal))
        self.assertEqual(result['pending_operation'], 'bulk')
        self.assertFalse(result['terminal_record_present'])
        self.assertFalse(result['safe_to_retry'])

    def test_immutable_bounded_input(self):
        for value in (bytearray(b''), None, b' '*(tx.MAX_JOURNAL+1)):
            with self.assertRaises(tx.TransactionFault): tx.inspect_journal(value)

    def test_production_schema_not_accepted_as_offline_evidence(self):
        event = tx._line({'kind': 'binding', 'schema': 'm1136-print-production-v1',
                          'execution_kind': 'production'})
        prefix = struct.pack('>II', 0, len(event))
        data = tx.MAGIC + prefix + hashlib.sha256(bytes(32)+prefix+event).digest() + event
        result = tx.inspect_journal(data)
        self.assertEqual(result['verified_frames'], 0)
        self.assertFalse(result['safe_to_retry'])


if __name__ == '__main__':
    unittest.main()
