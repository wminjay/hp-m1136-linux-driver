"""CUPS job framing and durable PRINT replay guard with a modeled device."""
from contextlib import nullcontext
from io import StringIO
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import textwrap
import unittest
from unittest.mock import Mock, patch

from driver_reimplementation import print_cups_usb as cups, print_zjs as zjs
from driver_reimplementation.scanner_transport import ClaimResult, CloseResult, WriteResult
from driver_reimplementation.usb_lease import UsbBusy, UsbLease, UsbUnavailable


JOB = (Path(__file__).resolve().parent / 'analysis/reimplementation/print-cups-usb/job.bin').read_bytes()


class CupsUsbTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.state = Path(directory.name)
        self.device = Mock(possibly_inflight=False)
        self.device.claim.return_value = ClaimResult(self, True)
        self.device.write.side_effect = lambda handle, data, timeout: WriteResult(len(data))
        self.device.close.return_value = CloseResult(True)
        self.factory = Mock(return_value=self.device)

    def submit(self, job=JOB, job_id='1', stop=lambda: False):
        return cups.write_once(self.state, 'Lab', job_id, job, self.factory, stop)

    def test_discovery_requires_the_configured_device_at_the_known_port(self):
        entries = {'devnum': '5', 'busnum': '1', 'devpath': '1.3', 'idVendor': '03f0',
                   'idProduct': '042a', 'serial': '000000000QHDAGR6PR1a'}
        for key, value in entries.items():
            (self.state / key).write_text(value + '\n', encoding='ascii')
        self.assertEqual(cups.device_address(self.state), 5)
        (self.state / 'serial').write_text('different\n', encoding='ascii')
        with self.assertRaisesRegex(OSError, 'unavailable on USB') as failed:
            cups.device_address(self.state)
        self.assertNotIsInstance(failed.exception, cups.UsbPrinterMissing)
        (self.state / 'devnum').unlink()
        with self.assertRaises(cups.UsbPrinterMissing):
            cups.device_address(self.state)

    def test_discovery_does_not_advertise_an_absent_usb_device(self):
        with patch.object(cups, 'device_address', side_effect=FileNotFoundError), \
                patch('sys.argv', ['m1136usb', '--library', '/absent.so', '--sha256', '0' * 64,
                                   '--state', str(self.state)]), patch('builtins.print') as output:
            self.assertEqual(cups.main(), cups.OK)
        output.assert_not_called()

    def test_only_raw_scheduler_copy_requests_are_canceled_before_reading_or_claim(self):
        base = ['m1136usb', '--library', '/absent.so', '--sha256', '0' * 64,
                '--state', str(self.state), '1', 'lab', 'Test']
        for content_type, copies, outcome in (
            ('application/vnd.cups-raw', '2', cups.CANCEL),
            ('application/vnd.cups-raw', '1', cups.OK),
            ('application/pdf', '2', cups.OK),
        ):
            with (self.subTest(content_type=content_type, copies=copies),
                  patch('sys.argv', [*base, copies, '']),
                  patch.dict('os.environ', DEVICE_URI=cups.URI, PRINTER='Lab', CONTENT_TYPE=content_type),
                  patch.object(cups, 'read_job_input', return_value=JOB) as read,
                  patch('sys.stderr', new_callable=StringIO) as errors,
                  patch.object(cups, 'write_once', return_value=cups.OK) as write,
                  patch.object(cups.signal, 'signal')):
                self.assertEqual(cups.main(), outcome)
                if outcome == cups.CANCEL:
                    self.assertIn('Submit raw jobs with copies=1', errors.getvalue())
                    write.assert_not_called()
                    read.assert_not_called()
                else:
                    self.assertEqual(write.call_args.args[3], JOB)

    def test_absent_usb_device_holds_job_without_recording_an_attempt(self):
        command = ['m1136usb', '--library', '/absent.so', '--sha256', '0' * 64,
                   '--state', str(self.state), '1', 'lab', 'Test', '1', '']
        with patch('sys.argv', command), patch.dict('os.environ', DEVICE_URI=cups.URI, PRINTER='Lab'), \
                patch.object(cups, 'read_job_input', return_value=JOB), patch('sys.stderr', new_callable=StringIO) as errors, \
                patch.object(cups, 'device_address', side_effect=cups.UsbPrinterMissing), \
                patch.object(cups, 'DeviceLibrary') as library, patch.object(cups.signal, 'signal'):
            self.assertEqual(cups.main(), cups.HOLD)
        library.assert_not_called()
        self.assertIn('was unavailable on USB. Check its power', errors.getvalue())
        self.assertFalse((self.state / 'Lab.1.attempt').exists())
        self.assertFalse((self.state / 'device.pending').exists())

    def test_shared_busy_and_unresolved_keep_distinct_held_messages(self):
        command = ['m1136usb', '--library', '/absent.so', '--sha256', '0' * 64,
                   '--state', str(self.state), '1', 'lab', 'Test', '1', '']
        for failure, expected in (
            (UsbBusy('lock held'), 'was busy. Wait'),
            (UsbUnavailable('Previous M1136 USB operation needs reconciliation'), 'needs reconciliation'),
        ):
            with self.subTest(failure=failure), patch('sys.argv', command), \
                    patch.dict('os.environ', DEVICE_URI=cups.URI, PRINTER='Lab'), \
                    patch.object(cups, 'read_job_input', return_value=JOB), patch('sys.stderr', new_callable=StringIO) as errors, \
                    patch.object(cups, 'usb_lease', side_effect=failure), \
                    patch.object(cups, 'device_address') as address, patch.object(cups.signal, 'signal'):
                self.assertEqual(cups.main(), cups.HOLD)
                self.assertIn(expected, errors.getvalue())
                self.assertNotIn('STATE:', errors.getvalue())
                address.assert_not_called()
                self.assertEqual(list(self.state.iterdir()), [])

    def test_input_reads_final_bytes_at_hangup_and_checks_exact_budget(self):
        for limit, expected in ((len(JOB), JOB), (len(JOB) - 1, None)):
            with self.subTest(limit=limit):
                read_fd, write_fd = os.pipe()
                try:
                    self.assertEqual(os.write(write_fd, JOB), len(JOB))
                    os.close(write_fd)
                    write_fd = None
                    if expected is None:
                        with self.assertRaisesRegex(ValueError, 'print stream exceeded its budget'):
                            cups.read_job_input(read_fd, limit, lambda: False)
                    else:
                        self.assertEqual(cups.read_job_input(read_fd, limit, lambda: False), expected)
                finally:
                    os.close(read_fd)
                    if write_fd is not None:
                        os.close(write_fd)

    def test_backend_cancels_without_eof_or_usb_even_after_partial_input(self):
        command = textwrap.dedent('''
            import signal
            from driver_reimplementation import print_cups_usb as cups

            def unexpected(*args, **kwargs):
                raise AssertionError('canceled input reached the scheduler ticket or USB admission')

            cups.read_job_ticket = cups.write_once = unexpected
            register = signal.signal

            def registered(signum, handler):
                previous = register(signum, handler)
                if signum == signal.SIGINT:
                    print('ready', flush=True)
                return previous

            signal.signal = registered
            raise SystemExit(cups.main())
        ''')
        env = dict(os.environ, DEVICE_URI=cups.URI, PRINTER='Lab', CONTENT_TYPE='application/pdf')
        for sent, signum in ((b'', signal.SIGTERM), (JOB[:-1], signal.SIGINT)):
            with self.subTest(sent=len(sent), signal=signum), subprocess.Popen(
                [sys.executable, '-c', command, '--library', '/absent.so', '--sha256', '0' * 64,
                 '--state', str(self.state), '--cups-socket', '/no-cups', '--render-token', '/no-token',
                 '1', 'lab', 'Test', '1', ''], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, env=env,
            ) as child:
                try:
                    # The ARMv6 interpreter may start alongside a native build.
                    self.assertTrue(select.select([child.stdout], [], [], 30)[0], 'backend is not ready')
                    self.assertEqual(child.stdout.readline(), b'ready\n')
                    child.stdin.write(sent)
                    child.stdin.flush()
                    with self.assertRaises(subprocess.TimeoutExpired):
                        child.wait(timeout=0.2)
                    child.send_signal(signum)
                    status = child.wait(timeout=3)  # writer stays open throughout cancellation
                    self.assertEqual(status, cups.CANCEL, child.stderr.read())
                    self.assertEqual(list(self.state.iterdir()), [])
                finally:
                    if child.poll() is None:
                        child.kill()
                        child.wait(timeout=5)

    def test_only_settled_native_open_reports_availability(self):
        self.device.claim.return_value = ClaimResult(None, False, error='fault')
        self.device.failed_claim_released = True
        for error, expected in ((-4, cups.UsbPrinterMissing), (-6, UsbBusy)):
            with self.subTest(error=error), self.assertRaises(expected):
                self.device.released_open_error = error
                self.submit()
            self.assertFalse((self.state / 'device.pending').exists())
            self.assertFalse((self.state / 'Lab.1.attempt').exists())
        self.device.failed_claim_released = False
        with self.assertRaisesRegex(OSError, '^Cannot claim M1136 USB PRINT interface$'):
            self.submit()
        self.assertTrue((self.state / 'device.pending').exists())
        self.device.write.assert_not_called()

    def test_whole_write_releases_and_repeated_id_does_not_open(self):
        self.assertEqual(self.submit(), cups.OK)
        self.device.write.assert_called_once_with(self, JOB, 10000)
        self.device.close.assert_called_once()
        self.assertFalse((self.state / 'device.pending').exists())
        with self.assertRaisesRegex(OSError, 'attempt already recorded'):
            self.submit(job_id='0001')
        self.factory.assert_called_once()

    def test_a_short_write_blocks_other_job_ids(self):
        self.device.write.side_effect = None
        self.device.write.return_value = WriteResult(3)
        with self.assertRaisesRegex(OSError, 'incomplete or unknown'):
            self.submit()
        self.device.close.assert_called_once()
        self.assertTrue((self.state / 'device.pending').exists())
        with self.assertRaisesRegex(OSError, 'reconciliation'):
            self.submit(job_id='2')
        self.factory.assert_called_once()

    def test_native_cleanup_failure_retains_the_device_latch(self):
        self.device.close.return_value = CloseResult(False, error='uncertain')
        with self.assertRaisesRegex(OSError, 'cleanup uncertain'):
            self.submit()
        self.assertTrue((self.state / 'device.pending').exists())

    def test_cancellation_after_first_write_never_sends_a_suffix(self):
        chunks = list(zjs.decode_stream(JOB[len(cups.PROLOGUE):]))
        chunks.insert(3, zjs.Chunk(zjs.JBIG_HID, (), b'x' * cups.USB_BLOCK))
        job = cups.PROLOGUE + zjs.encode_stream(tuple(chunks))
        self.assertEqual(self.submit(job, stop=lambda: bool(self.device.write.call_count)), cups.HOLD)
        self.device.write.assert_called_once_with(self, job[:cups.USB_BLOCK], 10000)
        self.assertTrue((self.state / 'device.pending').exists())

    def test_canceled_before_claim_leaves_no_attempt(self):
        self.assertEqual(self.submit(stop=lambda: True), cups.CANCEL)
        self.factory.assert_not_called()
        self.assertFalse((self.state / 'Lab.1.attempt').exists())

    def test_canceled_after_reserving_the_device_never_claims_it(self):
        pending = self.state / 'device.pending'
        self.assertEqual(self.submit(stop=pending.exists), cups.CANCEL)
        self.device.claim.assert_not_called()
        self.assertFalse(pending.exists())
        self.assertFalse((self.state / 'Lab.1.attempt').exists())

    def test_failed_pending_record_sync_does_not_latch_or_claim_usb(self):
        with patch.object(cups.os, 'fsync', side_effect=OSError('pending sync failed')):
            with self.assertRaisesRegex(OSError, 'pending sync failed'):
                self.submit()
        self.assertEqual(sorted(path.name for path in self.state.iterdir()), ['device.lock'])
        self.device.claim.assert_not_called()
        self.device.write.assert_not_called()
        self.assertEqual(self.submit(), cups.OK)

    def test_claim_failure_only_releases_the_reservation_with_cleanup_evidence(self):
        pending = self.state / 'device.pending'
        attempt = self.state / 'Lab.1.attempt'
        path = self.state / 'shared'
        with path.open('w+b') as shared, patch.object(cups, 'usb_lease', return_value=nullcontext(UsbLease(shared.fileno()))):
            def fail_claim(_):
                self.assertEqual(path.read_bytes(), b'print\n')
                self.assertTrue(pending.exists())
                self.assertFalse(attempt.exists())
                return ClaimResult(None, False, error='claim failed')

            self.device.claim.side_effect = fail_claim
            self.device.failed_claim_released = True
            with self.assertRaisesRegex(OSError, 'Cannot claim'):
                self.submit()
            self.assertEqual(path.read_bytes(), b'')
            self.assertFalse(pending.exists())
            self.assertFalse(attempt.exists())

            self.device.failed_claim_released = False
            with self.assertRaisesRegex(OSError, 'Cannot claim'):
                self.submit()
            self.assertEqual(path.read_bytes(), b'print\n')
            self.assertTrue(pending.exists())
            self.assertFalse(attempt.exists())
            with self.assertRaisesRegex(OSError, 'reconciliation'):
                self.submit(job_id='2')
        self.device.write.assert_not_called()
        self.device.close.assert_not_called()

    def test_interrupted_claim_never_allows_a_later_job_or_an_out(self):
        self.device.claim.side_effect = RuntimeError('lost native response')
        with self.assertRaisesRegex(RuntimeError, 'lost native response'):
            self.submit()
        self.assertTrue((self.state / 'device.pending').exists())
        self.assertFalse((self.state / 'Lab.1.attempt').exists())
        with self.assertRaisesRegex(OSError, 'reconciliation'):
            self.submit(job_id='3')
        self.factory.assert_called_once()
        self.device.write.assert_not_called()

    def test_incomplete_or_concatenated_document_never_opens_usb(self):
        for job in (b'', JOB[:-1], JOB + JOB):
            with self.assertRaises(ValueError):
                self.submit(job=job)
        self.factory.assert_not_called()

    def test_paper_identifier_and_bih_must_match_the_page_geometry(self):
        start, head, bih, *rest = zjs.decode_stream(JOB[len(cups.PROLOGUE):])
        letter = {3: 2, 12: 4928, 13: 6400, 17: 4928, 18: 6400}
        letter_items = tuple(zjs.UIntItem(item.identifier, letter.get(item.identifier, item.value))
                             for item in head.items)
        letter_head = zjs.Chunk(head.kind, letter_items, head.data)
        values = zjs.BIH.unpack(bih.data)
        letter_bih = zjs.Chunk(bih.kind, bih.items, zjs.BIH.pack(*values[:4], 4928, 6400, *values[6:]))
        for page_head, body, error in ((letter_head, bih, 'JBIG header'),
                                       (head, letter_bih, 'JBIG header')):
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                self.submit(cups.PROLOGUE + zjs.encode_stream((start, page_head, body, *rest)))
        legal_tag_with_letter_geometry = tuple(zjs.UIntItem(item.identifier, 3) if item.identifier == 3 else item
                                               for item in letter_items)
        wrong_paper = zjs.Chunk(head.kind, legal_tag_with_letter_geometry, head.data)
        with self.assertRaisesRegex(ValueError, 'page fields'):
            self.submit(cups.PROLOGUE + zjs.encode_stream((start, wrong_paper, letter_bih, *rest)))
        self.factory.assert_not_called()

    def test_supported_media_reaches_usb_and_unknown_media_does_not(self):
        chunks = list(zjs.decode_stream(JOB[len(cups.PROLOGUE):]))
        head = chunks[1]

        def with_media(value):
            items = tuple(zjs.UIntItem(6, value) if item.identifier == 6 else item for item in head.items)
            chunks[1] = zjs.Chunk(head.kind, items, head.data)
            return cups.PROLOGUE + zjs.encode_stream(tuple(chunks))

        for excluded in (1, 516, 999, 0xffffffff):
            with self.subTest(media=excluded), self.assertRaisesRegex(ValueError, 'page fields'):
                self.submit(job=with_media(excluded))
        self.factory.assert_not_called()
        heavy = with_media(262)
        self.assertEqual(self.submit(job=heavy), cups.OK)
        self.device.write.assert_called_once_with(self, heavy, 10000)

    def test_manual_source_has_a_distinct_validated_wire_code(self):
        chunks = list(zjs.decode_stream(JOB[len(cups.PROLOGUE):]))
        head = chunks[1]

        def with_source(value):
            items = tuple(zjs.UIntItem(5, value) if item.identifier == 5 else item for item in head.items)
            chunks[1] = zjs.Chunk(head.kind, items, head.data)
            return cups.PROLOGUE + zjs.encode_stream(tuple(chunks))

        for source in (0, 4, 8, 0xffffffff):
            with self.subTest(source=source), self.assertRaisesRegex(ValueError, 'page fields'):
                self.submit(job=with_source(source))
        self.factory.assert_not_called()
        manual = with_source(2)
        self.assertEqual(self.submit(job=manual), cups.OK)
        self.device.write.assert_called_once_with(self, manual, 10000)

    def test_toner_save_and_optional_ret_are_strict_per_page_fields(self):
        chunks = list(zjs.decode_stream(JOB[len(cups.PROLOGUE):]))
        head = chunks[1]
        unchanged = tuple(item for item in head.items if item.identifier not in (22, 23))

        for fields in (((22, 0), (23, 0)), ((22, 2), (23, 1)), ((23, 2),), ((22, 1),),
                       ((22, 1), (22, 1), (23, 0)), ((23, 0), (23, 1))):
            chunks[1] = zjs.Chunk(head.kind, unchanged + tuple(zjs.UIntItem(*item) for item in fields), head.data)
            with self.subTest(fields=fields), self.assertRaisesRegex(ValueError, 'page fields'):
                self.submit(job=cups.PROLOGUE + zjs.encode_stream(tuple(chunks)))
        self.factory.assert_not_called()

        chunks[1] = zjs.Chunk(head.kind, unchanged + (zjs.UIntItem(23, 1),), head.data)
        mixed = cups.PROLOGUE + zjs.encode_stream(tuple(chunks))
        self.assertEqual(self.submit(job=mixed), cups.OK)
        self.device.write.assert_called_once_with(self, mixed, 10000)

    def test_shared_intent_is_present_during_write_and_cleared_after_close(self):
        path = self.state / 'shared'
        with path.open('w+b') as shared, patch.object(cups, 'usb_lease', return_value=nullcontext(UsbLease(shared.fileno()))):
            def write(handle, data, timeout):
                self.assertEqual(path.read_bytes(), b'print\n')
                self.assertTrue((self.state / 'device.pending').exists())
                return WriteResult(len(data))

            self.device.write.side_effect = write
            self.assertEqual(self.submit(), cups.OK)
        self.assertEqual(path.read_bytes(), b'')

    def test_shared_intent_is_retained_when_cleanup_fails(self):
        path = self.state / 'shared'
        with path.open('w+b') as shared, patch.object(cups, 'usb_lease', return_value=nullcontext(UsbLease(shared.fileno()))):
            self.device.close.return_value = CloseResult(False)
            with self.assertRaisesRegex(OSError, 'cleanup uncertain'):
                self.submit()
        self.assertEqual(path.read_bytes(), b'print\n')


if __name__ == '__main__':
    unittest.main()
