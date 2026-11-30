"""Exercise PRINT recovery with temporary state and fake USB, including the C binding."""
from contextlib import nullcontext
import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from driver_reimplementation import print_cups_usb as cups, print_zjs as zjs
from driver_reimplementation.device_linux import DeviceBackend
from driver_reimplementation.scanner_transport import ClaimResult, CloseResult, WriteResult
from driver_reimplementation.usb_lease import UsbLease
from test_device_linux import build_fake_library
from test_print_cups_usb import JOB
from tools import print_recover_reconnect as recovery


class PrintReconnectFixture:
    def setUp(self):
        data = TemporaryDirectory()
        self.addCleanup(data.cleanup)
        self.control = Path(data.name)
        self.state = self.control / 'print'
        self.state.mkdir(mode=0o700)
        self.lease = self.control / 'usb.lease'
        self.lease.touch()
        self.account = SimpleNamespace(pw_uid=os.getuid(), pw_gid=self.state.stat().st_gid)
        self.digest = hashlib.sha256(JOB).hexdigest()
        self.pending = self.state / recovery.PENDING
        self.attempt = self.state / 'Lab.1.attempt'
        for patcher in (
            patch.object(recovery, 'PRINT_STATE', self.state),
            patch.object(recovery.usb, 'LEASE', self.lease),
            patch.object(recovery.usb, 'root_receipt', side_effect=self.read_receipt),
            patch.object(recovery.usb, 'states', return_value={
                unit: {'ActiveState': 'inactive'} for unit in recovery.usb.UNITS}),
            patch.object(recovery.usb, 'independent_states', return_value={
                unit: {'ActiveState': 'inactive'} for unit in recovery.usb.INDEPENDENT_UNITS}),
            patch.object(recovery, 'verify_reconnect', return_value={
                'new_address': 7, 'connection': {'boot_id': 'b' * 32, 'attached_monotonic_usec': 200}}),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    @staticmethod
    def read_receipt(control, name):
        return (control / name).read_bytes(), 0

    def submit(self, job_id='1', job=JOB, stop=lambda: False):
        with self.lease.open('r+b') as lease, patch.object(cups, 'usb_lease', return_value=nullcontext(UsbLease(lease.fileno()))):
            return cups.write_once(self.state, 'Lab', job_id, job, self.factory, stop)

    def recover(self, digest=None, *, restore=False):
        directory = os.open(self.state, os.O_RDONLY | os.O_DIRECTORY)
        try:
            with self.lease.open('r+b') as lease:
                fd = lease.fileno()
                return recovery.recover_locked(directory, fd, os.fstat(fd), self.account,
                                               digest if digest is not None else self.digest, restore)
        finally:
            os.close(directory)


class PrintReconnectTests(PrintReconnectFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.devices = Mock()
        self.devices.claim.return_value = ClaimResult(self, True)
        self.devices.write.return_value = WriteResult(3)
        self.devices.close.return_value = CloseResult(True)
        self.devices.possibly_inflight = False
        self.factory = Mock(return_value=self.devices)

    def failed_print(self):
        with self.assertRaisesRegex(OSError, 'write incomplete'):
            self.submit()
        self.assertEqual(self.lease.read_bytes(), b'print\n')
        self.assertTrue(self.pending.samefile(self.attempt))

    def test_reopens_new_jobs_and_keeps_the_original_replay_guard(self):
        self.failed_print()
        record = self.recover()
        self.assertFalse(record['restored'])
        self.assertIsNone(record['receipt'])
        self.assertTrue(self.pending.samefile(self.attempt))
        self.assertEqual(self.lease.read_bytes(), b'print\n')
        restored = self.recover(restore=True)
        self.assertTrue(restored['restored'])
        self.assertEqual(restored['attempt'], 'Lab.1.attempt')
        self.assertIn(self.digest, (self.control / restored['receipt']).read_text())
        self.assertFalse(self.pending.exists())
        self.assertEqual(self.lease.read_bytes(), b'')
        with self.assertRaisesRegex(OSError, 'attempt already recorded'):
            self.submit()
        self.devices.write.return_value = WriteResult(len(JOB))
        self.assertEqual(self.submit(job_id='2'), cups.OK)
        self.assertEqual(self.devices.write.call_count, 2)

    def test_an_interrupted_restore_can_resume_from_its_durable_receipt(self):
        self.failed_print()
        original = os.ftruncate
        with patch.object(recovery.os, 'ftruncate', side_effect=OSError('interrupted clear')):
            with self.assertRaisesRegex(OSError, 'interrupted clear'):
                self.recover(restore=True)
        self.assertFalse(self.pending.exists())
        self.assertEqual(self.lease.read_bytes(), b'print\n')
        with patch.object(recovery.os, 'ftruncate', wraps=original) as clear:
            self.assertTrue(self.recover(restore=True)['restored'])
        clear.assert_called_once()
        self.assertTrue(self.attempt.is_file())
        self.assertEqual(self.lease.read_bytes(), b'')

    def test_resume_rejects_a_replaced_replay_guard(self):
        self.failed_print()
        with patch.object(recovery.os, 'ftruncate', side_effect=OSError('interrupted clear')):
            with self.assertRaisesRegex(OSError, 'interrupted clear'):
                self.recover(restore=True)
        original = self.attempt.read_bytes()
        self.attempt.rename(self.state / 'moved-attempt')
        self.attempt.write_bytes(original)
        self.attempt.chmod(0o600)
        with self.assertRaisesRegex(ValueError, 'saved CUPS replay guard changed'):
            self.recover(restore=True)
        self.assertEqual(self.lease.read_bytes(), b'print\n')

    def test_mismatched_digest_or_changed_connection_leaves_the_latches(self):
        self.failed_print()
        with self.assertRaisesRegex(ValueError, 'job digest'):
            self.recover('0' * 64, restore=True)
        recovery.verify_reconnect.side_effect = [dict(new_address=7, connection={'event': 1}),
                                                 dict(new_address=7, connection={'event': 2})]
        with self.assertRaisesRegex(ValueError, 'Services or USB connection changed'):
            self.recover(restore=True)
        self.assertTrue(self.pending.samefile(self.attempt))
        self.assertEqual(self.lease.read_bytes(), b'print\n')
        self.assertEqual(list(self.control.glob('print-recovery-*.json')), [])

    def test_reconnect_before_any_out_does_not_retire_the_job(self):
        self.devices.claim.side_effect = RuntimeError('lost claim response')
        with self.assertRaisesRegex(RuntimeError, 'lost claim response'):
            self.submit()
        self.assertTrue(self.pending.is_file())
        self.assertIsNone(self.recover(restore=True)['attempt'])
        self.assertFalse(self.attempt.exists())
        self.devices.write.assert_not_called()

    def test_recovers_local_latch_when_normal_cleanup_was_interrupted(self):
        self.devices.write.return_value = WriteResult(len(JOB))
        with patch.object(cups.os, 'unlink', side_effect=OSError('interrupted unlink')):
            with self.assertRaisesRegex(OSError, 'interrupted unlink'):
                self.submit()
        self.assertEqual(self.lease.read_bytes(), b'')
        self.assertTrue(self.pending.samefile(self.attempt))
        self.assertTrue(self.recover(restore=True)['restored'])
        self.assertTrue(self.attempt.is_file())
        self.assertFalse(self.pending.exists())

    def test_other_usb_channel_cannot_be_cleared_by_print_recovery(self):
        self.failed_print()
        self.lease.write_bytes(b'scan\n')
        with self.assertRaisesRegex(ValueError, 'Expected a PRINT lease'):
            self.recover(restore=True)
        self.assertEqual(self.lease.read_bytes(), b'scan\n')
        self.assertTrue(self.pending.samefile(self.attempt))


class NativePrintReconnectTests(PrintReconnectFixture, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = TemporaryDirectory(prefix='m1136-native-print-recovery-')
        cls.addClassCleanup(directory.cleanup)
        cls.library = build_fake_library(Path(directory.name) / 'backend.so')

    def setUp(self):
        super().setUp()
        self.library.api.du_fake_channel(0)
        self.library.api.du_fake_scenario(0)
        self.factory = Mock(side_effect=self.open_backend)

    def open_backend(self):
        self.backend = DeviceBackend(self.library, 4, 0, cups_print=True)
        return self.backend

    def assert_latched(self):
        self.assertEqual(self.lease.read_bytes(), b'print\n')
        self.assertTrue(self.pending.samefile(self.attempt))
        self.assertTrue(self.backend.closed)
        self.assertFalse(self.backend.possibly_inflight)

    def test_no_device_on_first_out_and_release_keeps_replay_guard(self):
        self.library.api.du_fake_scenario(42)
        with self.assertRaisesRegex(OSError, 'cleanup uncertain'):
            self.submit()
        self.assert_latched()
        opened, wrote, closed = self.backend.history
        self.assertEqual([event.operation for event in (opened, wrote, closed)], ['open', 'write', 'close'])
        self.assertEqual(wrote.native['native_rc'], -4)
        self.assertEqual(wrote.native['count_known'], 0)
        self.assertEqual(closed.native['release_rc'], -4)
        self.assertEqual((closed.native['release_returned'], closed.native['close_returned'],
                          closed.native['exit_returned']), (1, 1, 1))
        recovery.verify_reconnect.side_effect = ValueError('No connected device')
        with self.assertRaisesRegex(ValueError, 'No connected device'):
            self.recover(restore=True)
        self.assert_latched()
        recovery.verify_reconnect.side_effect = None
        self.assertTrue(self.recover(restore=True)['restored'])
        with self.assertRaisesRegex(OSError, 'attempt already recorded'):
            self.submit()
        self.factory.assert_called_once()
        self.library.api.du_fake_scenario(0)
        self.assertEqual(self.submit(job_id='2'), cups.OK)

    def test_failed_second_native_out_does_not_send_any_suffix(self):
        chunks = list(zjs.decode_stream(JOB[len(cups.PROLOGUE):]))
        chunks[3:3] = [zjs.Chunk(zjs.JBIG_HID, (), b'x' * cups.USB_BLOCK)] * 2
        job = cups.PROLOGUE + zjs.encode_stream(tuple(chunks))

        def fail_after_first():
            if hasattr(self, 'backend') and len(self.backend.history) == 2:
                self.library.api.du_fake_scenario(22)
            return False

        with self.assertRaisesRegex(OSError, 'write incomplete or unknown'):
            self.submit(job=job, stop=fail_after_first)
        self.assert_latched()
        self.assertEqual([event.operation for event in self.backend.history], ['open', 'write', 'write', 'close'])
        first, second = self.backend.history[1:3]
        self.assertEqual(first.native['raw_count'], cups.USB_BLOCK)
        self.assertEqual(second.native['raw_count'], 17)
        self.assertEqual(second.native['native_rc'], -7)
        self.assertEqual(self.backend.history[-1].result, 0)
        self.assertTrue(self.recover(hashlib.sha256(job).hexdigest(), restore=True)['restored'])
        with self.assertRaisesRegex(OSError, 'attempt already recorded'):
            self.submit(job=job)
        self.factory.assert_called_once()

    def test_full_transfer_with_release_error_refuses_service_change(self):
        self.library.api.du_fake_scenario(30)
        with self.assertRaisesRegex(OSError, 'cleanup uncertain'):
            self.submit()
        self.assert_latched()
        _, wrote, closed = self.backend.history
        self.assertEqual(wrote.native['raw_count'], len(JOB))
        self.assertEqual(wrote.result, 0)
        self.assertEqual(closed.native['release_rc'], -1)
        idle = recovery.usb.independent_states.return_value
        active = dict(idle, **{'m1136-cupsd.service': {'ActiveState': 'active'}})
        recovery.usb.independent_states.side_effect = [idle, active]
        with self.assertRaisesRegex(ValueError, 'Stop the legacy and independent'):
            self.recover(restore=True)
        self.assert_latched()
        self.assertEqual(list(self.control.glob('print-recovery-*.json')), [])
        recovery.usb.independent_states.side_effect = None
        self.assertTrue(self.recover(restore=True)['restored'])
        with self.assertRaisesRegex(OSError, 'attempt already recorded'):
            self.submit()
        self.factory.assert_called_once()


if __name__ == '__main__':
    unittest.main()
