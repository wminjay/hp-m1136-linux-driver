"""Local real file I/O + hash-verified fake native programs; never real USB."""
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import resource
import stat
import struct
import subprocess
import tempfile
import unittest

from driver_reimplementation import print_native_plan as np
from driver_reimplementation.print_transaction import VerifiedJob, TransactionFault
from driver_reimplementation.print_export import export_bundle
from driver_reimplementation.print_input import prepare_job
from driver_reimplementation.print_render import RenderPlan
from driver_reimplementation.print_zjs import MonoPage


def sha(data):
    return hashlib.sha256(data).hexdigest()


def limits():
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def fixture(width=2, height=2):
    pixels = hashlib.shake_256(b'NONSENSITIVE-NATIVE-JOURNAL-FIXTURE').digest(width*height)
    return prepare_job((f'P5\n{width} {height}\n255\n'.encode()+pixels,),
                       MonoPage(width, height, 600, 600, 9, 7, 0, 0),
                       RenderPlan(0, False, 0, 0, 'threshold', 128, 0, 0),
                       stripe_height=128, codec='two-line-at16', max_job_bytes=16*1024*1024)


class NativeJournalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.binaries = {}
        for key in ('CLI', 'FAULTS', 'GUARD', 'UNIT'):
            env = 'M1136_PRINT_JOURNAL_'+key
            path = Path(os.environ.get(env+'_BIN', 'missing'))
            expected = os.environ.get(env+'_SHA256')
            if not path.is_absolute() or not expected or sha(path.read_bytes()) != expected:
                raise RuntimeError('Explicit reviewed fake binary path/hash required: '+key)
            cls.binaries[key] = path

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='m1136-native-journal-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.root.chmod(0o700)
        self.registry = self.root/'registry'
        self.registry.mkdir(mode=0o700)
        self.registry_fd = os.open(self.registry, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, self.registry_fd)
        self.source = self.root/'source'
        export_bundle(fixture(), self.source)
        self.set_job(self.source)
        self.target = np.NativeTarget(1, 7, (1, 2), 'TEST-M1136', 100, 1000)
        self.counter = 0

    def set_job(self, source):
        m = (source/'manifest.json').read_bytes()
        d = (source/'offline-only.job').read_bytes()
        self.job = VerifiedJob(m, d, sha(m), sha(d), len(d))

    def bundle(self, *, offline=True, registry=None):
        self.counter += 1
        approval = hashlib.sha256(f'OFFLINE-CASE-{self.counter}'.encode()).digest()
        plan = np.make_plan(self.job, self.registry_fd if registry is None else registry,
                            approval=approval, target=self.target, offline_test=offline)
        directory = self.root/f'bundle-{self.counter}'
        directory.mkdir(mode=0o700)
        for name, data in (('manifest.json', self.job.manifest), ('offline-only.job', self.job.data), ('plan.bin', plan)):
            path = directory/name
            path.write_bytes(data)
            path.chmod(0o600)
        return directory, plan

    def start(self, directory, plan, *, key='CLI', faults=None, registry=None, pin=None):
        root_fd = self.registry_fd if registry is None else registry
        bundle_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        environment = {k:v for k,v in os.environ.items() if not k.startswith(('M1136_TEST_', 'DYLD_', 'LD_'))}
        for k,v in (faults or {}).items():
            environment['M1136_TEST_'+k] = str(v)
        command = [str(self.binaries[key]), '--execute', '--service-window-confirmed', '--usb-lifecycle-ack',
                   str(root_fd), str(bundle_fd), sha(plan) if pin is None else pin]
        try:
            process = subprocess.Popen(command, pass_fds=(root_fd,bundle_fd), stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE, env=environment, preexec_fn=limits)
        finally:
            os.close(bundle_fd)
        return process

    def run_case(self, directory=None, plan=None, **kwargs):
        if directory is None:
            directory, plan = self.bundle()
        process = self.start(directory, plan, **kwargs)
        stdout, stderr = process.communicate(timeout=60)
        self.assertEqual(stderr, b'')
        facts = json.loads(stdout)
        self.assertEqual(facts['exit_code_candidate'], process.returncode)
        self.assertEqual(facts['fake_live_resources'], 0)
        self.assertTrue(facts['offline_test_build'])
        self.assertFalse(facts['safe_to_retry'] or facts['device_print_verified'])
        return facts, directory, plan

    def raw(self, plan):
        name = np.parse_plan(plan)['approval']+'.pjt'
        return (self.registry/name).read_bytes()

    def test_plan_roundtrip(self):
        _, p = self.bundle()
        parsed = np.parse_plan(p)
        self.assertEqual(len(p), 280)
        self.assertEqual(parsed['target'], self.target)
        self.assertEqual(parsed['job_sha256'], self.job.job_sha256)
        self.assertEqual(parsed['registry_ino'], os.fstat(self.registry_fd).st_ino)

    def test_target_bounds(self):
        for key, value in (('bus', True), ('bus', 0), ('address', 128), ('ports', [1,2]),
                           ('ports', (0,)), ('serial', 'a\0b'), ('serial', 'é'), ('serial', 'x'*127),
                           ('call_ms', 30001), ('total_ms', 0)):
            with self.subTest(key=key, value=value), self.assertRaises(TransactionFault):
                replace(self.target, **{key:value})

    def test_plan_constructor_boundaries(self):
        good = dict(approval=b'a'*32, target=self.target, offline_test=True)
        for key, value in (('approval', bytes(32)), ('approval', 'a'*32), ('offline_test', 1), ('target', {})):
            with self.subTest(key=key), self.assertRaises(TransactionFault):
                np.make_plan(self.job, self.registry_fd, **{**good,key:value})
        self.registry.chmod(0o500)
        with self.assertRaises(TransactionFault):
            np.make_plan(self.job, self.registry_fd, **good)
        self.registry.chmod(0o700)  # Restore only a synthetic temporary permission fixture.

    def test_plan_all_truncated_lengths(self):
        _, p = self.bundle()
        for end in range(len(p)):
            with self.subTest(end=end), self.assertRaises(TransactionFault):
                np.parse_plan(p[:end])
        with self.assertRaises(TransactionFault):
            np.parse_plan(p+b'x')

    def test_canonical_plan_rejections_in_both_decoders(self):
        directory, p = self.bundle()
        offsets = (0,9,10,11,35,162,163,164,165,166,167,34,161)
        for offset in offsets:
            corrupt = bytearray(p); corrupt[offset] ^= 1; corrupt = bytes(corrupt)
            with self.subTest(offset=offset):
                with self.assertRaises(TransactionFault): np.parse_plan(corrupt)
                (directory/'plan.bin').write_bytes(corrupt)
                facts, *_ = self.run_case(directory, corrupt)
                self.assertFalse(facts['transport_called'] or facts['journal_created'])
                self.assertEqual(facts['fake_init_calls'], 0)

    def test_plan_pin_mismatch(self):
        facts, *_ = self.run_case(pin='0'*64)
        self.assertEqual(facts['stage'], 'plan')
        self.assertFalse(facts['transport_called'] or facts['journal_created'])

    def test_pin_must_be_canonical_hex(self):
        for pin in ('A'*64, 'a'*63, ' '+('a'*63), 'g'*64):
            with self.subTest(pin=pin):
                facts, *_ = self.run_case(pin=pin)
                self.assertEqual(facts['stage'], 'inputs')
                self.assertEqual(facts['fake_init_calls'], 0)

    def test_fake_rejects_production_lane(self):
        directory, p = self.bundle(offline=False)
        facts, *_ = self.run_case(directory, p)
        self.assertEqual(facts['stage'], 'plan')
        self.assertEqual(facts['fake_init_calls'], 0)

    def test_production_guard_is_closed(self):
        directory, p = self.bundle()
        process = self.start(directory, p, key='GUARD')
        stdout, stderr = process.communicate(timeout=10)
        self.assertEqual(process.returncode, 2)
        self.assertEqual(stdout, b'')
        self.assertIn(b'production_policy_not_enabled', stderr)
        self.assertEqual(list(self.registry.iterdir()), [])

    def test_full_native_persistent_trace(self):
        facts, _, p = self.run_case()
        self.assertEqual(facts['exit_code_candidate'], 0)
        self.assertEqual(facts['confirmed_bytes'], self.job.job_bytes)
        self.assertEqual(facts['audit_callbacks'], 38)
        self.assertEqual(facts['acknowledged_records'], 39)
        parsed = np.inspect_native_journal(self.raw(p))
        self.assertTrue(parsed['structurally_complete'] and parsed['header_valid'])
        self.assertEqual(parsed['records'][-1]['kind'], 'function-returned')
        self.assertEqual(parsed['records'][-1]['candidate_result'], 0)
        self.assertFalse(parsed['safe_to_retry'] or parsed['device_print_verified'])

    def test_all_eighty_fsync_boundaries(self):
        baseline, *_ = self.run_case(key='FAULTS')
        self.assertEqual(baseline['test_fsync_calls'], 80)
        for call in range(1,81):
            with self.subTest(fsync=call):
                facts, _, p = self.run_case(key='FAULTS', faults={'FSYNC_AT':call})
                self.assertEqual(facts['exit_code_candidate'], 3)
                self.assertTrue(facts['journal_created'] and facts['journal_failed'])
                self.assertFalse(facts['journal_finished'])
                self.assertEqual(facts['test_fsync_calls'], call)
                self.assertEqual(facts['test_close_calls'], 2)
                if call <= 2: self.assertFalse(facts['transport_called'])
                if call <= 6: self.assertEqual(facts['fake_init_calls'], 0)
                if call >= 7: self.assertEqual(facts['fake_exits'], 1)
                if call >= 23: self.assertEqual(facts['fake_closes'], 1)
                if call >= 43: self.assertEqual(facts['fake_releases'], 1)
                self.assertEqual(facts['bulk_calls'], int(call >= 55))
                readback = np.inspect_native_journal(self.raw(p))
                self.assertEqual(readback['durability'], 'not-inferable-from-file')
                self.assertFalse(readback['safe_to_retry'])
                if call >= 79:
                    self.assertTrue(readback['structurally_complete'])
                    self.assertEqual(facts['transport_result'], 'ok')

    def test_all_forty_write_boundaries(self):
        baseline, *_ = self.run_case(key='FAULTS')
        self.assertEqual(baseline['test_write_calls'], 40)
        for call in range(1,41):
            with self.subTest(write=call):
                facts, _, p = self.run_case(key='FAULTS', faults={'WRITE_AT':call})
                self.assertEqual(facts['exit_code_candidate'], 3)
                self.assertTrue(facts['journal_created'] and facts['journal_failed'])
                self.assertEqual(facts['test_write_calls'], call)
                if call == 1:
                    self.assertEqual(self.raw(p), b'')
                    self.assertFalse(facts['transport_called'])

    def test_partial_zero_oversized_and_bounded_short_writes(self):
        for style in ('partial-error', 'zero', 'over', 'one'):
            with self.subTest(style=style):
                facts, _, p = self.run_case(key='FAULTS', faults={'WRITE_AT':1,'WRITE_STYLE':style})
                self.assertEqual(facts['exit_code_candidate'], 3)
                self.assertEqual(facts['fake_init_calls'], 0)
                self.assertEqual(len(self.raw(p)), {'partial-error':7,'zero':0,'over':0,'one':64}[style])
        facts, *_ = self.run_case(key='FAULTS', faults={'WRITE_STYLE':'short'})
        self.assertEqual(facts['exit_code_candidate'], 0)
        self.assertGreater(facts['test_write_calls'], 40)

    def test_uncertain_close_never_retried(self):
        for call in (1,2):
            with self.subTest(close=call):
                facts, _, p = self.run_case(key='FAULTS', faults={'CLOSE_AT':call})
                self.assertEqual(facts['exit_code_candidate'], 3)
                self.assertTrue(facts['journal_close_uncertain'] and facts['journal_finished'])
                self.assertEqual(facts['test_close_calls'], 2)
                self.assertTrue(np.inspect_native_journal(self.raw(p))['structurally_complete'])

    def test_multichunk_lost_bulk_return_stops_next_chunk(self):
        large = self.root/'large-source'
        export_bundle(fixture(512,2048), large)
        self.set_job(large)
        self.assertGreater(self.job.job_bytes, 65536)
        facts, *_ = self.run_case(key='FAULTS', faults={'FSYNC_AT':55})
        self.assertEqual(facts['bulk_calls'], 1)
        self.assertEqual(facts['confirmed_bytes'], 65536)
        self.assertEqual(facts['transport_result'], 'audit')
        self.assertTrue(facts['release_returned'] and facts['close_returned'] and facts['exit_returned'])

    def test_short_timeout_and_release_failures_recorded(self):
        cases = (({'NATIVE_COUNT':7}, 'short_write'),
                 ({'NATIVE_RC':-7,'NATIVE_COUNT':7}, 'native'),
                 ({'RELEASE_RC':-1}, 'cleanup'))
        for faults, expected in cases:
            with self.subTest(faults=faults):
                facts, _, p = self.run_case(key='FAULTS', faults=faults)
                self.assertEqual(facts['exit_code_candidate'], 1)
                self.assertEqual(facts['transport_result'], expected)
                self.assertTrue(facts['journal_finished'])
                self.assertTrue(np.inspect_native_journal(self.raw(p))['structurally_complete'])

    def test_transport_log_cleanup_compound_failure(self):
        facts, _, p = self.run_case(key='FAULTS', faults={'NATIVE_COUNT':7,'RELEASE_RC':-1,'FSYNC_AT':55})
        self.assertEqual(facts['transport_result'], 'short_write')
        self.assertTrue(facts['audit_failed'] and facts['journal_failed'] and facts['close_returned'])
        parsed = np.inspect_native_journal(self.raw(p))
        self.assertEqual(parsed['records'][-1]['raw_count'], 7)
        self.assertFalse(parsed['structurally_complete'])

    def test_duplicate_success_or_failure_cannot_reuse_id(self):
        for faults in ({}, {'WRITE_AT':1}, {'FSYNC_AT':55}, {'FSYNC_AT':79}):
            directory, p = self.bundle()
            first, *_ = self.run_case(directory, p, key='FAULTS', faults=faults)
            before = self.raw(p)
            repeated, *_ = self.run_case(directory, p)
            self.assertEqual(repeated['stage'], 'reservation')
            self.assertFalse(repeated['transport_called'])
            self.assertEqual(repeated['fake_init_calls'], 0)
            self.assertEqual(self.raw(p), before)
            self.assertTrue(first['journal_created'])

    def test_lost_stdout_is_not_process_success_or_retry_permission(self):
        directory, p = self.bundle()
        process = self.start(directory,p)
        process.stdout.close()  # Deliberately lose the outer receipt; fake only.
        status = process.wait(timeout=30)
        stderr = process.stderr.read()
        process.stderr.close()
        self.assertNotEqual(status, 0)
        self.assertEqual(stderr, b'')
        parsed = np.inspect_native_journal(self.raw(p))
        self.assertTrue(parsed['structurally_complete'])
        self.assertFalse(parsed['safe_to_retry'])
        repeated, *_ = self.run_case(directory,p)
        self.assertFalse(repeated['transport_called'])
        self.assertEqual(repeated['fake_init_calls'], 0)

    def test_two_processes_race_one_reservation(self):
        directory, p = self.bundle()
        processes = [self.start(directory,p) for _ in range(2)]
        facts = []
        for proc in processes:
            stdout, stderr = proc.communicate(timeout=30)
            self.assertEqual(stderr, b'')
            facts.append(json.loads(stdout))
        self.assertEqual(sum(f['transport_called'] for f in facts), 1)
        self.assertEqual(sum(f['fake_init_calls'] for f in facts), 1)
        self.assertEqual(sum(f['fake_live_resources'] for f in facts), 0)

    def test_new_registry_cannot_bypass_pinned_root(self):
        _, directory, p = self.run_case(key='FAULTS', faults={'WRITE_AT':1})
        other = self.root/'different-registry'; other.mkdir(mode=0o700)
        fd = os.open(other, os.O_RDONLY | os.O_DIRECTORY)
        try:
            facts, *_ = self.run_case(directory, p, registry=fd)
        finally:
            os.close(fd)
        self.assertEqual(facts['stage'], 'plan')
        self.assertFalse(facts['transport_called'])
        self.assertEqual(list(other.iterdir()), [])

    def test_manifest_job_mutation_or_size_mismatch(self):
        for leaf in ('manifest.json','offline-only.job'):
            directory, p = self.bundle()
            file = directory/leaf
            original = file.read_bytes()
            file.write_bytes(original+b'x')
            facts, *_ = self.run_case(directory,p)
            self.assertFalse(facts['transport_called'] or facts['journal_created'])
            file.write_bytes(bytes([original[0]^1])+original[1:])
            facts, *_ = self.run_case(directory,p)
            self.assertFalse(facts['transport_called'] or facts['journal_created'])

    def test_input_link_special_and_permission_rejections(self):
        for leaf in ('plan.bin','manifest.json','offline-only.job'):
            for mode in ('symlink','hardlink','fifo','directory','permission'):
                directory, p = self.bundle()
                path = directory/leaf
                if mode == 'permission': path.chmod(0o400)
                else:
                    saved = directory/(leaf+'.preserved'); path.rename(saved)
                    if mode == 'symlink': path.symlink_to(saved.name)
                    elif mode == 'hardlink': os.link(saved,path)
                    elif mode == 'fifo': os.mkfifo(path,0o600)
                    else: path.mkdir(mode=0o700)
                with self.subTest(leaf=leaf,mode=mode):
                    facts, *_ = self.run_case(directory,p)
                    self.assertFalse(facts['transport_called'] or facts['journal_created'])
                    self.assertEqual(facts['fake_init_calls'], 0)

    def test_existing_marker_symlink_or_directory_rejected(self):
        for kind in ('symlink','directory','empty'):
            directory, p = self.bundle()
            path = self.registry/(np.parse_plan(p)['approval']+'.pjt')
            if kind == 'symlink': path.symlink_to(self.root/'missing')
            elif kind == 'directory': path.mkdir(mode=0o700)
            else: path.touch(mode=0o600)
            facts, *_ = self.run_case(directory,p)
            self.assertEqual(facts['stage'], 'reservation')
            self.assertFalse(facts['transport_called'])

    def test_journal_truncated_prefixes_at_every_byte(self):
        _, _, p = self.run_case()
        raw = self.raw(p)
        # Full frame validation at every prefix is quadratic. Every prefix must
        # at least remain non-retryable; structural checks also run each time.
        for end in range(len(raw)):
            parsed = np.inspect_native_journal(raw[:end])
            self.assertFalse(parsed['structurally_complete'] or parsed['safe_to_retry'])
        self.assertTrue(np.inspect_native_journal(raw)['structurally_complete'])

    def test_journal_tampering_and_trailing_bytes(self):
        _, _, p = self.run_case()
        raw = self.raw(p)
        for offset in (0,8,100,288,319,320,328,360,len(raw)-1):
            bad = bytearray(raw); bad[offset] ^= 1
            parsed = np.inspect_native_journal(bytes(bad))
            self.assertFalse(parsed['structurally_complete'])
            self.assertIsNotNone(parsed['problem'])
        parsed = np.inspect_native_journal(raw+b'extra')
        self.assertFalse(parsed['structurally_complete'])
        self.assertIsNotNone(parsed['problem'])

    def test_rehashed_invalid_json_and_payload_types(self):
        _, _, p = self.run_case()
        raw = self.raw(p)
        payloads = (b'{"kind":"event","kind":"event"}', b'{"float":1.5}', b'{"nan":NaN}', b'\xff', b'['*3000)
        for payload in payloads:
            prefix = struct.pack('>II',0,len(payload))
            forged = raw[:320]+prefix+hashlib.sha256(raw[288:320]+prefix+payload).digest()+payload
            parsed = np.inspect_native_journal(forged)
            self.assertFalse(parsed['structurally_complete'])
            self.assertEqual(parsed['valid_prefix_bytes'], 320)
            self.assertIsNotNone(parsed['problem'])

    def test_logs_contain_no_job_payload_and_are_private(self):
        _, _, p = self.run_case()
        raw = self.raw(p)
        self.assertNotIn(self.job.data, raw)
        self.assertNotIn(self.job.manifest, raw)
        self.assertEqual(stat.S_IMODE(next(self.registry.iterdir()).stat().st_mode), 0o600)
        self.assertEqual(np.inspect_native_journal(raw)['native_outcome'], 'not-established')

    def test_c_provider_state_and_observed_metadata_faults(self):
        directory, _ = self.bundle()
        result = subprocess.run([self.binaries['UNIT'],self.registry,directory/'plan.bin'],
                                capture_output=True, timeout=30, preexec_fn=limits)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(result.stdout), dict(journal_api_cases=309,truncated_capsule_sizes=280,fake_native_calls=0))


if __name__ == '__main__':
    unittest.main()
