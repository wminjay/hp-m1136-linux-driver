from contextlib import ExitStack
import fcntl
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from tools import scan_strip_restore as restore


@unittest.skipUnless(os.geteuid() == 0, 'Requires the root Linux test container')
class StripRestoreTests(unittest.TestCase):
    MARKER = b'scan-settings\n'
    LIBRARY = 'd' * 64
    BOOT = 'e' * 32
    PROFILE = 'gray-1200-right-strip-capture-v1'

    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.directory = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.path = self.directory / 'usb.lease'
        self.path.write_bytes(self.MARKER)
        self.path.chmod(0o660)
        self.state_fd = self.open(self.directory, restore.root.DIR_FLAGS)
        self.lease_fd = self.open(self.path, os.O_RDONLY)
        self.competitor = self.open(self.path, os.O_RDONLY)
        fcntl.flock(self.lease_fd, restore.recovery.LOCK)
        self.control = self.directory / 'evidence'
        self.control.mkdir(mode=0o700)
        self.control_fd = self.open(self.control, restore.root.DIR_FLAGS)
        self.original = {name: self.row(name.startswith('cups.')) for name in restore.root.window.UNITS}
        self.units = {name: self.row(False) for name in self.original}
        self.independent = {name: self.row(False) for name in restore.recovery.legacy.INDEPENDENT_UNITS}
        self.receipts = dict(address=5, profile=self.PROFILE, library_sha256=self.LIBRARY, original_units=self.original)
        self.plan = dict(address=5, capture={'profile': self.PROFILE}, library_sha256=self.LIBRARY)
        self.census = dict(node_identity=(71, 15, 189, 8), scan_port_identity=(81, 17))
        self.expected = (self.BOOT, (71, 15, 189), (81, 17))
        self.held = restore.recovery.LockedEvidence(self.receipts, self.lease_fd, self.state_fd, self.control_fd,
                                                   os.getgid(), self.observe, Mock())
        meta = self.path.stat()
        self.verdict = dict(package_sha256='a' * 64, child_sha256='b' * 64, new_address=6,
                            connection=dict(boot_id=self.BOOT, attached_monotonic_usec=80),
                            retained_phase='scan-settings', lease_identity=[meta.st_dev, meta.st_ino],
                            node_identity=list(self.expected[1]), port_identity=list(self.expected[2]))
        self.reply = dict(returncode=0, ok=True, stdout_bytes=0, stderr_bytes=0, library_sha256=self.LIBRARY)
        self.probe = Mock(side_effect=self.probe_under_lock)
        self.stub(restore.recovery, 'LEASE', new=self.path)
        self.kernel = self.stub(restore.reconnect, 'verify_reconnect', return_value=self.verdict)
        self.stub(restore.root.window, 'snapshot', side_effect=lambda: {key: val.copy() for key, val in self.units.items()})
        self.stub(restore.recovery.legacy, 'independent_states', return_value=self.independent)
        self.stub('tools.scan_sane_1200.connection', return_value=self.expected)
        self.control_service = self.stub(restore.root.window, 'control', side_effect=self.start)

    def open(self, path, flags):
        fd = os.open(path, flags)
        self.stack.callback(os.close, fd)
        return fd

    def stub(self, target, name=None, **options):
        factory = patch(target, **options) if name is None else patch.object(target, name, **options)
        return self.stack.enter_context(factory)

    @staticmethod
    def row(active):
        return dict(ActiveState='active' if active else 'inactive', InvocationID='a' * 32 if active else '',
                    Id='test', Job='', LoadState='loaded', UnitFileState='enabled', Triggers='', TriggeredBy='')

    def observe(self):
        state = restore.recovery.lease_observation(self.lease_fd, self.state_fd, 'usb.lease', os.getgid())
        return dict(state, address=6, boot_id=self.BOOT, census=self.census, units=self.units | self.independent)

    def probe_under_lock(self, _, verdict, lease_fd, *, expected_library_sha256):
        self.assertEqual((lease_fd, expected_library_sha256), (self.lease_fd, self.LIBRARY))
        self.assertEqual(fcntl.fcntl(lease_fd, fcntl.F_GETFL) & os.O_ACCMODE, os.O_RDONLY)
        with self.assertRaises(BlockingIOError):
            fcntl.flock(self.competitor, restore.recovery.LOCK)
        self.assertEqual(os.pread(lease_fd, 33, 0), self.MARKER)
        self.assertEqual(self.events()[-1], 'probe-intent')
        return self.reply

    def start(self, action, unit):
        self.assertEqual(action, 'start')
        self.assertEqual(self.path.read_bytes(), b'')
        self.assertIn('clear-confirmed', self.events())
        fcntl.flock(self.competitor, restore.recovery.LOCK)
        fcntl.flock(self.competitor, fcntl.LOCK_UN)
        self.units[unit] = self.row(True)
        return restore.root.OK

    def events(self):
        journal = self.control / restore.attempt_name(self.verdict) / 'events.jsonl'
        return [json.loads(line)['event'] for line in journal.read_bytes().splitlines()]

    def restore(self):
        return restore._restore_locked(self.held, self.plan, {'fixture': b'sealed'}, self.probe)

    def test_get6_then_durable_clear_then_original_services(self):
        result = self.restore()
        self.assertEqual(result['result'], 'strip-reconnect-restored')
        self.assertTrue(result['services_restored'])
        self.assertEqual(self.kernel.call_count, 2)
        self.assertEqual(self.path.read_bytes(), b'')
        self.assertEqual(self.events()[:4], ['probe-intent', 'probe-return', 'clear-intent', 'clear-confirmed'])
        self.assertEqual(self.events()[-1], 'restore-finished')
        self.assertEqual({call.args[1] for call in self.control_service.call_args_list},
                         {unit for unit in self.original if unit.startswith('cups.')})

    def test_failed_probe_keeps_lease_and_prevents_same_attachment_replay(self):
        self.reply.update(returncode=2, ok=False, stdout_bytes=5)
        result = self.restore()
        self.assertIs(result['lease_cleared'], False)
        self.assertEqual(self.path.read_bytes(), self.MARKER)
        self.assertEqual(self.events(), ['probe-intent', 'probe-return', 'restore-stopped'])
        with self.assertRaises(FileExistsError):
            self.restore()
        self.probe.assert_called_once()
        self.control_service.assert_not_called()

    def test_changed_connection_prevents_clear(self):
        self.kernel.side_effect = [self.verdict, dict(self.verdict, new_address=7)]
        self.assertIs(self.restore()['lease_cleared'], False)
        self.assertEqual(self.path.read_bytes(), self.MARKER)
        self.control_service.assert_not_called()

    def test_prepared_library_mismatch_consumes_no_attempt(self):
        self.plan['library_sha256'] = '7' * 64
        with self.assertRaisesRegex(ValueError, 'profile, address and library'):
            self.restore()
        self.assertEqual(list(self.control.iterdir()), [])
        self.probe.assert_not_called()

    def test_fsync_failure_after_truncate_stays_paused_and_unknown(self):
        sync = os.fsync
        inode = self.path.stat().st_ino

        def fail_lease(fd):
            if os.fstat(fd).st_ino == inode:
                raise OSError('simulated lease fsync failure')
            sync(fd)

        with patch.object(restore.os, 'fsync', side_effect=fail_lease):
            result = self.restore()
        self.assertIsNone(result['lease_cleared'])
        self.assertEqual(self.path.read_bytes(), b'')
        self.assertIn('clear-intent', self.events())
        self.assertNotIn('clear-confirmed', self.events())
        self.control_service.assert_not_called()

    def test_failed_service_start_keeps_the_durable_clear_receipt(self):
        self.control_service.side_effect = OSError('simulated service start error')
        result = self.restore()
        self.assertIs(result['lease_cleared'], True)
        self.assertFalse(result['services_restored'])
        self.assertIn('clear-confirmed', self.events())
        self.assertIn('start-intent', self.events())
        self.assertNotIn('start-return', self.events())
        self.assertEqual(self.events()[-1], 'restore-stopped')
