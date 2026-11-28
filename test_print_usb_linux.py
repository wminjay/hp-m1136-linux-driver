"""Execute hash-verified FAKE-linked native programs only; never real libusb."""
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import tempfile
import unittest

from driver_reimplementation.print_job import RasterPage, build_job
from driver_reimplementation.print_zjs import MonoPage


class PrintUsbTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.programs = {}
        for name in ('TEST', 'CLI', 'GUARD'):
            key = 'M1136_PRINT_USB_' + name
            path = os.environ.get(key + '_BIN')
            expected = os.environ.get(key + '_SHA256')
            if not path or not expected:
                raise RuntimeError('Explicit trusted FAKE-linked executable/hash required')
            path = Path(path)
            if not path.is_absolute() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise RuntimeError('Native print test binary changed')
            cls.programs[name] = path

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.job = self.root / 'offline-only.job'
        page = RasterPage(MonoPage(32, 2, 600, 600, 9, 7, 0, 0),
                          b'\x80\0\0\0\x40\0\0\0', 128, 'two-line-at16')
        self.bytes = build_job((page,), max_job_bytes=10000)
        self.job.write_bytes(self.bytes)

    def args(self):
        return ['--execute', '--service-window-confirmed', '--usb-lifecycle-ack',
                '1', '7', '1.2', 'TEST-M1136', str(self.job), '100', '3000']

    def run_program(self, kind='CLI', args=None):
        return subprocess.run([str(self.programs[kind]), *(self.args() if args is None else args)],
                              capture_output=True, text=True, timeout=20)

    def test_native_fault_matrix_and_generated_job_bytes(self):
        p = self.run_program('TEST', [str(self.job)])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stderr, '')
        self.assertEqual(json.loads(p.stdout), {'native_cases': 64,
                         'fixture_bytes_compared': len(self.bytes), 'live_resources': 0, 'fake_usb': True})

    def test_help_only_local_and_test_build_label(self):
        p = self.run_program(args=['--help'])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('OFFLINE TEST BUILD', p.stdout)
        self.assertIn('NOT paper output', p.stdout)

    def test_all_three_guards_required(self):
        for i in range(3):
            args = self.args()
            del args[i]
            p = self.run_program(args=args)
            self.assertEqual(p.returncode, 2)
            self.assertEqual(p.stdout, '')
        self.assertEqual(self.run_program(args=[]).returncode, 2)

    def test_success_is_host_transport_not_print_acceptance(self):
        p = self.run_program()
        self.assertEqual(p.returncode, 0, p.stderr)
        facts = json.loads(p.stdout)
        self.assertEqual(facts['transport_result'], 'ok')
        self.assertEqual(facts['requested_bytes'], len(self.bytes))
        self.assertEqual(facts['confirmed_bytes'], len(self.bytes))
        self.assertEqual(facts['bulk_calls'], 1)
        self.assertEqual(facts['release_returned'], 1)
        self.assertEqual(facts['close_returned'], 1)
        self.assertEqual(facts['exit_returned'], 1)
        self.assertTrue(facts['offline_test_build'])
        self.assertFalse(facts['device_print_verified'])

    def test_wrong_serial_no_claim_or_bulk(self):
        args = self.args(); args[6] = 'NOT-THE-TARGET'
        p = self.run_program(args=args)
        self.assertEqual(p.returncode, 1, p.stderr)
        facts = json.loads(p.stdout)
        self.assertEqual(facts['transport_result'], 'identity')
        self.assertEqual(facts['device_opened'], 1)
        self.assertEqual(facts['claimed'], 0)
        self.assertEqual(facts['bulk_attempted'], 0)
        self.assertEqual(facts['close_returned'], 1)

    def test_wrong_cached_location_never_opens_device(self):
        for index, value in ((3, '2'), (4, '8'), (5, '1.3')):
            args = self.args(); args[index] = value
            p = self.run_program(args=args)
            self.assertEqual(p.returncode, 1, p.stderr)
            facts = json.loads(p.stdout)
            self.assertEqual(facts['transport_result'], 'identity')
            self.assertEqual(facts['device_opened'], 0)
            self.assertEqual(facts['bulk_attempted'], 0)

    def test_bad_target_or_budget_rejected_without_usb(self):
        cases = ((3, '0'), (3, '-1'), (3, '256'), (4, '128'), (5, '1..2'),
                 (5, '1.'), (5, '0'), (5, '1.2.3.4.5.6.7.8'), (6, 'X'*127),
                 (8, '0'), (8, '30001'), (8, '100x'), (9, '300001'))
        for index, value in cases:
            args = self.args(); args[index] = value
            p = self.run_program(args=args)
            self.assertEqual(p.returncode, 2, (index, value, p.stderr))
            self.assertEqual(p.stdout, '')

    def test_envelope_truncation_and_trailing_data_refused(self):
        for raw in (b'@PJL SET POWERSAVETIME=1\n', self.bytes[:-1], self.bytes+b'\n',
                    b'X'+self.bytes[1:]):
            self.job.write_bytes(raw)
            p = self.run_program()
            self.assertEqual(p.returncode, 2, p.stderr)
            self.assertIn('no USB operation attempted', p.stderr)
            self.assertEqual(p.stdout, '')

    def test_symlink_fifo_and_directory_inputs_refused(self):
        link = self.root / 'link'; link.symlink_to(self.job)
        fifo = self.root / 'fifo'; os.mkfifo(fifo)
        for path in (link, fifo, self.root):
            args = self.args(); args[7] = str(path)
            p = self.run_program(args=args)
            self.assertEqual(p.returncode, 2, p.stderr)
            self.assertEqual(p.stdout, '')

    def test_empty_and_oversize_input_refused(self):
        for size in (0, 16*1024*1024+1):
            with self.job.open('wb') as f:
                f.truncate(size)
            p = self.run_program()
            self.assertEqual(p.returncode, 2, p.stderr)
            self.assertEqual(p.stdout, '')

    def test_production_platform_guard_with_fake_symbols(self):
        # GUARD was built WITHOUT PU_OFFLINE_TEST, but still linked to fake
        # libusb symbols. It cannot access hardware even on Linux.
        p = self.run_program('GUARD')
        facts = json.loads(p.stdout)
        self.assertFalse(facts['offline_test_build'])
        if platform.system() != 'Linux':
            self.assertEqual(p.returncode, 1, p.stderr)
            self.assertEqual(facts['transport_result'], 'platform')
            self.assertEqual(facts['device_opened'], 0)
            self.assertEqual(facts['bulk_attempted'], 0)
        else:
            self.assertEqual(p.returncode, 1, p.stderr)
            self.assertEqual(facts['transport_result'], 'audit_required')
            self.assertEqual(facts['device_opened'], 0)
            self.assertEqual(facts['bulk_attempted'], 0)
            self.assertFalse(facts['device_print_verified'])

    def test_source_job_not_modified(self):
        before = hashlib.sha256(self.job.read_bytes()).hexdigest()
        p = self.run_program()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(hashlib.sha256(self.job.read_bytes()).hexdigest(), before)


if __name__ == '__main__':
    unittest.main()
