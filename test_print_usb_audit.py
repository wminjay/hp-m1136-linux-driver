"""New native audit/sha paths; only explicit hash-verified FAKE-linked binaries."""
import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess
import tempfile
import unittest

from driver_reimplementation.print_job import RasterPage, build_job
from driver_reimplementation.print_zjs import MonoPage


def no_core():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


class NativeAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.programs = {}
        for key in ('M1136_PRINT_AUDIT', 'M1136_PRINT_AUDIT_REQUIRED'):
            path = Path(os.environ.get(key + '_BIN', 'missing'))
            expected = os.environ.get(key + '_SHA256')
            if not path.is_absolute() or not expected or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise RuntimeError('Explicit reviewed fake binary path/hash required')
            cls.programs[key] = path

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='m1136-native-audit-test-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        os.chmod(self.root, 0o700)

    def run_binary(self, args=(), required=False):
        key = 'M1136_PRINT_AUDIT_REQUIRED' if required else 'M1136_PRINT_AUDIT'
        return subprocess.run([self.programs[key], *map(str, args)], capture_output=True,
                              timeout=30, preexec_fn=no_core)

    def hash_bytes(self, data):
        path = self.root / 'input.bin'
        path.write_bytes(data)
        result = self.run_binary(('--hash', path))
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.decode().strip()

    def job(self):
        page = RasterPage(MonoPage(32, 2, 600, 600, 9, 7, 0, 0),
                          b'\x80\0\0\0\x40\0\0\0', 128, 'two-line-at16')
        data = build_job((page,), max_job_bytes=10000)
        path = self.root / 'synthetic.job'
        path.write_bytes(data)
        return path, data

    def journal(self, mode):
        job, data = self.job()
        directory = self.root / mode
        directory.mkdir(mode=0o700)
        result = self.run_binary(('--journal', mode, directory, job))
        self.assertEqual(result.returncode, 0, result.stderr)
        facts = json.loads(result.stdout)
        raw = (directory / 'events.jsonl').read_bytes()
        events = [json.loads(line) for line in raw.splitlines()]
        self.assertEqual(facts['digest'], hashlib.sha256(data).hexdigest())
        self.assertEqual(facts['confirmed_bytes'], len(data))
        self.assertTrue(facts['fake_usb'] and facts['test_sink_only'])
        self.assertFalse(facts['device_print_verified'])
        self.assertEqual([e['sequence'] for e in events], list(range(len(events))))
        self.assertEqual(len(events), facts['callbacks'])
        self.assertEqual((directory / 'events.jsonl').stat().st_mode & 0o777, 0o600)
        return facts, events, raw, directory, job, data

    def test_native_boundary_fault_matrix(self):
        result = self.run_binary()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {'native_audit_cases': 170, 'boundaries': 42,
                                                   'fake_usb': True, 'live_resources': 0})

    def test_sha256_known_answers(self):
        cases = ((b'', 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
                 (b'abc', 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'),
                 (b'a'*1000000, 'cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0'))
        for data, expected in cases:
            with self.subTest(length=len(data)):
                self.assertEqual(self.hash_bytes(data), expected)
                self.assertEqual(expected, hashlib.sha256(data).hexdigest())

    def test_sha256_padding_and_large_boundaries(self):
        sizes = (1, 2, 3, 55, 56, 57, 63, 64, 65, 119, 120, 127, 128, 129,
                 255, 256, 257, 4095, 4096, 4097, 65535, 65536, 65537, 16*1024*1024)
        for size in sizes:
            data = (bytes(range(256)) * ((size+255)//256))[:size]
            with self.subTest(size=size):
                self.assertEqual(self.hash_bytes(data), hashlib.sha256(data).hexdigest())

    def test_legacy_is_rejected_when_audit_required(self):
        result = self.run_binary(('--legacy-guard',), required=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {'legacy_rejected': True, 'fake_usb': True})

    def test_native_file_sink_success(self):
        facts, events, *_ = self.journal('complete')
        self.assertEqual(facts['result'], 'ok')
        self.assertEqual(facts['callbacks'], 38)
        self.assertEqual(facts['delivered'], 38)
        self.assertFalse(facts['audit_failed'])
        self.assertEqual(events[0]['operation'], 0)  # BEGIN
        self.assertEqual(events[-1]['operation'], 19)  # candidate END
        self.assertTrue(events[-1]['close_returned'] and events[-1]['exit_returned'])

    def test_native_file_sink_lost_checkpoint(self):
        facts, events, *_ = self.journal('fail-return')
        self.assertEqual(facts['result'], 'audit')
        self.assertEqual(facts['callbacks'], facts['delivered']+1)
        self.assertTrue(facts['audit_failed'])
        self.assertEqual((events[-1]['operation'], events[-1]['edge']), (13, 1))  # BULK RETURN
        self.assertFalse(any(e['operation'] == 19 for e in events))
        self.assertTrue(facts['release_returned'] and facts['close_returned'] and facts['exit_returned'])

    def test_existing_sink_file_not_overwritten(self):
        _, _, raw, directory, job, _ = self.journal('complete')
        repeated = self.run_binary(('--journal', 'complete', directory, job))
        self.assertNotEqual(repeated.returncode, 0)
        self.assertEqual((directory / 'events.jsonl').read_bytes(), raw)
        # This test-only harness calibrates a fake run before opening its sink;
        # it is deliberately NOT a production single-submit/authorization test.

    def test_sink_logs_are_metadata_only(self):
        _, events, raw, _, _, data = self.journal('complete')
        self.assertNotIn(data, raw)
        self.assertNotIn(b'TEST-M1136', raw)
        self.assertTrue(all(e['offline_test_build'] and not e['device_print_verified'] for e in events))
        self.assertTrue(all(e['schema'] == 'native-audit-TEST-ONLY-v1' for e in events))


if __name__ == '__main__':
    unittest.main()
