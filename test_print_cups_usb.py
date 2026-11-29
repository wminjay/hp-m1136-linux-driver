"""CUPS job framing and durable PRINT replay guard with a modeled device."""
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from driver_reimplementation import print_cups_usb as cups, print_zjs as zjs
from driver_reimplementation.scanner_transport import ClaimResult, CloseResult, WriteResult
from driver_reimplementation.usb_lease import UsbLease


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

    def test_incomplete_or_concatenated_document_never_opens_usb(self):
        for job in (b'', JOB[:-1], JOB + JOB):
            with self.assertRaises(ValueError):
                self.submit(job=job)
        self.factory.assert_not_called()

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
