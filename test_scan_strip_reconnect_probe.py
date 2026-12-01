"""Read-only probe admission and a Linux inherited-FD replay, with no USB."""
from contextlib import redirect_stdout
import fcntl
import grp
from io import StringIO
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from tools import scan_strip_reconnect_probe as probe


IDENTITY = ('a' * 32, (2, 3, 4), (5, 6))
ARGS = (17, 'scan-settings', *IDENTITY, Path('/private/libscan_usb_linux.so'), 'b' * 64, 9)


class Probe(unittest.TestCase):
    def setUp(self):
        self.lease = Mock(return_value=('dir', 'file'))
        self.identity = Mock(return_value=IDENTITY)
        self.exchange = Mock()
        self.library = Mock()
        self.backend = Mock()
        for owner, name, value in (
            (probe, '_lease_snapshot', self.lease),
            (probe, 'connection', self.identity),
            (probe, 'require_pi_account', Mock()),
            (probe.os, 'getgid', lambda: 1000),
            (probe.os, 'getegid', lambda: 1000),
            (probe.resource, 'setrlimit', Mock()),
            (probe, 'Library', self.library),
            (probe, 'LinuxBackend', self.backend),
            (probe, 'verify_settings', self.exchange),
        ):
            mock = patch.object(owner, name, value)
            mock.start()
            self.addCleanup(mock.stop)

    def test_exact_phase_single_exchange_between_identity_checks(self):
        probe.probe(*ARGS)
        self.exchange.assert_called_once_with(self.backend.return_value)
        self.backend.assert_called_once_with(self.library.return_value, 17, byte_budget=128 * 1024, call_budget=256)
        self.assertEqual(self.identity.call_count, 3)
        self.assertTrue(all(call.args == (9, b'scan-settings\n') for call in self.lease.call_args_list))

    def test_failed_initial_lease_or_identity_never_loads_library(self):
        for failure in ('lease', 'identity'):
            self.lease.side_effect = probe.ProbeError('lease') if failure == 'lease' else None
            self.identity.return_value = ('c' * 32, *IDENTITY[1:])
            with self.subTest(failure=failure), self.assertRaisesRegex(probe.ProbeError, failure):
                probe.probe(*ARGS)
        self.library.assert_not_called()
        self.exchange.assert_not_called()

    def test_retains_failure_on_changed_lease_or_connection_after_exchange(self):
        def change_lease(_):
            self.lease.return_value = ('dir', 'modified')

        def change_connection(_):
            self.identity.return_value = (*IDENTITY[:2], (5, 7))

        for change, stage in ((change_lease, 'lease'), (change_connection, 'identity')):
            self.lease.return_value = ('dir', 'file')
            self.identity.return_value = IDENTITY
            self.exchange.reset_mock(side_effect=True)
            self.exchange.side_effect = change
            with self.subTest(stage=stage), self.assertRaisesRegex(probe.ProbeError, stage):
                probe.probe(*ARGS)
            self.exchange.assert_called_once()

    def test_exact_cli_reports_probe_error_and_never_retries(self):
        argv = ['--address', '17', '--phase', 'scan-settings', '--boot-id', IDENTITY[0],
                '--node-identity', '2', '3', '4', '--port-identity', '5', '6',
                '--library', str(ARGS[-3]), '--library-sha256', ARGS[-2], '--lease-fd', '9']
        self.exchange.side_effect = probe.ProbeError('close')
        with redirect_stdout(StringIO()) as stdout:
            self.assertEqual(probe.main(argv), 2)
        self.assertEqual(stdout.getvalue(), 'close\n')
        self.exchange.assert_called_once()


FIXTURE = r'''
from pathlib import Path
import os, sys
sys.path.insert(0, sys.argv[1])
from driver_reimplementation.scanner_transport_simulation import ScriptedBackend, ManualClock
from driver_reimplementation.scanner_wire import MAGIC, WireHeader
from tools import scan_strip_reconnect_probe as child
from tools.scan_reconnect_probe import verify_settings

child.LEASE = Path(sys.argv[2])
child.require_pi_account = lambda uid: None
child.connection = lambda address: ('a' * 32, (2, 3, 4), (5, 6))
child.Library = lambda path, pin: None
clock = ManualClock()
payload = bytes(range(100))
def header(size):
    return WireHeader((MAGIC, 6, 0, 0, 0, size, 0, 0)).to_wire()
backend = ScriptedBackend(clock, incoming=header(100) + payload)
backend.retained_spill = b''
backend.possibly_inflight = False
child.LinuxBackend = lambda *args, **kw: backend
child.verify_settings = lambda obj: verify_settings(obj, clock)
args = ['--address', '17', '--phase', sys.argv[4], '--boot-id', 'a'*32,
        '--node-identity', '2', '3', '4', '--port-identity', '5', '6', '--library',
        '/model.so', '--library-sha256', 'b'*64, '--lease-fd', sys.argv[3]]
result = child.main(args)
if result == 0:
    assert [event[1] for event in backend.events if event[0] == 'write'] == [header(0)]
    assert sum(event[0] == 'close' for event in backend.events) == 1
else:
    assert not backend.events
raise SystemExit(result)
'''


@unittest.skipUnless(sys.platform == 'linux' and os.getuid() == os.geteuid() == 0,
                     'actual inherited FLOCK and account downgrade require isolated Linux root')
class LinuxLease(unittest.TestCase):
    def setUp(self):
        scope = TemporaryDirectory(prefix='m1136-strip-probe-model-')
        self.addCleanup(scope.cleanup)
        directory = Path(scope.name)
        directory.chmod(0o755)
        self.path = directory / 'usb.lease'
        self.lp = grp.getgrnam('lp').gr_gid
        self.path.touch()
        os.chown(self.path, 0, self.lp)
        self.path.chmod(0o660)

    def run_child(self, marker, phase, *, mode=os.O_RDONLY, locked=True, replace=False, different_fd=False):
        self.path.write_bytes(marker)
        fd = os.open(self.path, mode)
        other_holder = None
        try:
            if locked:
                if different_fd:
                    other_holder = os.open(self.path, os.O_RDONLY)
                fcntl.flock(fd if other_holder is None else other_holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if replace:
                self.path.rename(self.path.with_name('prior'))
                self.path.write_bytes(marker)
                os.chown(self.path, 0, self.lp)
                self.path.chmod(0o660)
            before = self.path.stat()
            result = subprocess.run((sys.executable, '-I', '-S', '-B', '-c', FIXTURE,
                                    str(Path(__file__).resolve().parent), str(self.path), str(fd), phase),
                                    user=1000, group=1000, extra_groups=(self.lp,), pass_fds=(fd,),
                                    stdin=subprocess.DEVNULL, capture_output=True, timeout=10, check=False)
            self.assertEqual(self.path.read_bytes(), marker)
            after = self.path.stat()
            self.assertEqual((after.st_ino, after.st_mtime_ns, after.st_ctime_ns),
                             (before.st_ino, before.st_mtime_ns, before.st_ctime_ns))
            if locked and not replace:
                other = os.open(self.path, os.O_RDONLY)
                try:
                    with self.assertRaises(BlockingIOError):
                        fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
                finally:
                    os.close(other)
            return result.returncode, result.stdout, result.stderr
        finally:
            os.close(fd)
            if other_holder is not None:
                os.close(other_holder)

    def test_exact_phases_succeed_through_real_inherited_root_lock(self):
        for phase in ('scan-settings', 'scan-query', 'scan'):
            with self.subTest(phase=phase):
                self.assertEqual(self.run_child((phase + '\n').encode('ascii'), phase), (0, b'', b''))

    def test_marker_path_mode_and_lock_mismatches_fail_before_device_context(self):
        for marker, phase, options in (
                (b'scan\n', 'scan-query', {}),
                (b'scan\n\n', 'scan', {}),
                (b'scan\n', 'scan', {'mode': os.O_RDWR}),
                (b'scan\n', 'scan', {'locked': False}),
                (b'scan\n', 'scan', {'different_fd': True}),
                (b'scan\n', 'scan', {'replace': True})):
            with self.subTest(marker=marker, phase=phase, options=options):
                self.assertEqual(self.run_child(marker, phase, **options), (2, b'lease\n', b''))
