"""Test PRINT recovery with a temporary CUPS state directory and modeled USB."""
from contextlib import nullcontext
import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from driver_reimplementation import print_cups_usb as cups
from driver_reimplementation.scanner_transport import ClaimResult, CloseResult, WriteResult
from driver_reimplementation.usb_lease import UsbLease
from test_print_cups_usb import JOB
from tools import print_recover_reconnect as recovery


class PrintReconnectTests(unittest.TestCase):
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
        self.devices = Mock()
        self.devices.claim.return_value = ClaimResult(self, True)
        self.devices.write.return_value = WriteResult(3)
        self.devices.close.return_value = CloseResult(True)
        self.devices.possibly_inflight = False
        self.factory = Mock(return_value=self.devices)
        for patcher in (
            patch.object(recovery, 'PRINT_STATE', self.state),
            patch.object(recovery.usb, 'LEASE', self.lease),
            patch.object(recovery.usb, 'root_receipt', side_effect=self.read_receipt),
            patch.object(recovery, 'idle_services', return_value={}),
            patch.object(recovery, 'verify_reconnect', return_value={
                'new_address': 7, 'connection': {'boot_id': 'b' * 32, 'attached_monotonic_usec': 200}}),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    @staticmethod
    def read_receipt(control, name):
        return (control / name).read_bytes(), 0

    def submit(self, job_id='1'):
        with self.lease.open('r+b') as lease, patch.object(cups, 'usb_lease', return_value=nullcontext(UsbLease(lease.fileno()))):
            return cups.write_once(self.state, 'Lab', job_id, JOB, self.factory, lambda: False)

    def recover(self, digest=None, *, restore=False):
        directory = os.open(self.state, os.O_RDONLY | os.O_DIRECTORY)
        try:
            with self.lease.open('r+b') as lease:
                fd = lease.fileno()
                return recovery.recover_locked(directory, fd, os.fstat(fd), self.account,
                                               digest if digest is not None else self.digest, restore)
        finally:
            os.close(directory)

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


if __name__ == '__main__':
    unittest.main()
