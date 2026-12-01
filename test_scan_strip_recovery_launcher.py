"""Device-free launched-child checks for the sealed strip recovery probe."""
from contextlib import ExitStack
import fcntl
import grp
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory, TemporaryFile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import scan_strip_package as package, scan_strip_recovery_launcher as launcher


def verdict_for(fd):
    info = os.fstat(fd)
    return dict(new_address=19, retained_phase='scan-settings', connection={'boot_id': 'a' * 32},
                node_identity=[2, 3, 4], port_identity=[5, 6], lease_identity=[info.st_dev, info.st_ino],
                restoration_authorized=False)


class Admission(unittest.TestCase):
    def test_rejects_writable_descriptor_and_wrong_verdict_identity(self):
        with TemporaryDirectory() as work:
            path = Path(work) / 'lease'
            path.write_bytes(b'scan-settings\n')
            with path.open('rb') as read_only, path.open('r+b') as writable:
                verdict = verdict_for(read_only.fileno())
                with self.assertRaisesRegex(ValueError, 'read-only'):
                    launcher._child_arguments(verdict, writable.fileno())
                changed = dict(verdict, lease_identity=[1, 1])
                with self.assertRaisesRegex(ValueError, 'verdict'):
                    launcher._child_arguments(changed, read_only.fileno())
                self.assertIn('scan-settings', launcher._child_arguments(verdict, read_only.fileno()))


CHILD_CHECK = r'''
import argparse, fcntl, os, stat, sys
from pathlib import Path
from tools import scan_reconnect_probe
assert scan_reconnect_probe.TRUSTED
assert sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode
assert (os.getuid(), os.geteuid(), os.getgid(), os.getegid()) == (1000, 1000, 1000, 1000)
assert os.getcwd() == '/'
model_root = Path(__file__).resolve().parents[1]
for path in (model_root, model_root / 'tools', model_root / 'driver_reimplementation', Path(__file__)):
    info = path.stat()
    assert info.st_uid == info.st_gid == 0 and not (info.st_mode & 0o022)
    assert not os.access(path, os.W_OK)

def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument('--address')
    p.add_argument('--phase')
    p.add_argument('--boot-id')
    p.add_argument('--node-identity', nargs=3)
    p.add_argument('--port-identity', nargs=2)
    p.add_argument('--lease-fd', type=int)
    p.add_argument('--library', type=Path)
    p.add_argument('--library-sha256')
    x = p.parse_args(argv)
    assert (x.address, x.phase, x.boot_id) == ('19', 'scan-settings', 'a' * 32)
    assert x.node_identity == ['2', '3', '4'] and x.port_identity == ['5', '6']
    assert fcntl.fcntl(x.lease_fd, fcntl.F_GETFL) & os.O_ACCMODE == os.O_RDONLY
    assert os.pread(x.lease_fd, 1024, 0) == b'scan-settings\n'
    assert stat.S_IMODE(x.library.stat().st_mode) == 0o555
    assert x.library.read_bytes() == b'L' * 2000 and not os.access(x.library, os.W_OK)
    assert x.library_sha256 == __import__('hashlib').sha256(b'L' * 2000).hexdigest()
    for entry in Path('/proc/self/fd').iterdir():
        if entry.name not in ('0', '1', '2', str(x.lease_fd)):
            try:
                os.readlink(entry)
            except FileNotFoundError:
                pass
            else:
                raise AssertionError(('unexpected inherited fd', entry.name))
'''


@unittest.skipUnless(sys.platform == 'linux' and (os.getuid(), os.geteuid(), os.getgid(), os.getegid()) == (0, 0, 0, 0),
                     'real account downgrade requires isolated Linux root')
class Launch(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory(prefix='m1136-probe-launch-model-')
        self.addCleanup(work.cleanup)
        self.runtime = Path(work.name)
        self.runtime.chmod(0o755)
        self.lease = self.runtime / 'retained'
        self.lease.write_bytes(b'scan-settings\n')
        os.chown(self.lease, 0, grp.getgrnam('lp').gr_gid)
        self.lease.chmod(0o660)
        descriptor = self.lease.open('rb')
        self.addCleanup(descriptor.close)
        self.fd = descriptor.fileno()
        fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.library = b'L' * 2000
        # Deliberately invalid Python in the ordinary package. The launcher
        # copies its verified bytes as data and cannot import any of them.
        self.files = {name: b'raise RuntimeError("package source was executed")' for name in package.SOURCES}
        self.files.update({'template.bin': b'x' * 100, package.LIBRARY: self.library})
        self.verdict = verdict_for(self.fd)
        scope = ExitStack()
        self.addCleanup(scope.close)
        scope.enter_context(patch.object(launcher, 'RUNTIME', self.runtime))
        scope.enter_context(patch.object(launcher.pwd, 'getpwnam',
                                        return_value=SimpleNamespace(pw_uid=1000, pw_gid=1000)))

    def run_child(self, body):
        helper, child = launcher.PROBE_SOURCES
        sources = {helper: b'TRUSTED = True\n',
                   child: (CHILD_CHECK + '\n    ' + body + '\n').encode('ascii')}
        with TemporaryFile() as accidental, patch.object(subprocess, 'Popen', wraps=subprocess.Popen) as spawn:
            os.set_inheritable(accidental.fileno(), True)
            result = launcher.probe(self.files, self.verdict, self.fd, expected_library_sha256=package.digest(self.library),
                                    probe_sources=sources)
        spawn.assert_called_once()
        self.assertEqual(self.lease.read_bytes(), b'scan-settings\n')
        self.assertEqual({path.name for path in self.runtime.iterdir()}, {'retained'})
        with self.lease.open('rb') as duplicate, self.assertRaises(BlockingIOError):
            fcntl.flock(duplicate, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return result

    def test_real_ordinary_child_staged_permissions_exact_argv_and_empty_success(self):
        result = self.run_child('return 0')
        self.assertEqual(result, dict(returncode=0, stdout_bytes=0, stderr_bytes=0, timed_out=False,
                          output_limit_exceeded=False, ok=True, stage=None, library_sha256=package.digest(self.library)))

    def test_safe_stage_on_failure_and_stderr_never_counts_as_success(self):
        status = self.run_child('print("identity"); return 2')
        self.assertEqual((status['returncode'], status['stage'], status['ok']), (2, 'identity', False))
        status = self.run_child('print("unexpected", file=sys.stderr); return 0')
        self.assertEqual((status['returncode'], status['stderr_bytes'], status['stage'], status['ok']),
                         (0, len('unexpected\n'), None, False))

    def test_overflow_or_timeout_kills_and_reaps_the_one_child(self):
        status = self.run_child('os.write(1, b"x" * 200000); return 0')
        self.assertTrue(status['output_limit_exceeded'])
        self.assertEqual(status['stdout_bytes'], launcher.OUTPUT_LIMIT + 1)
        self.assertFalse(status['ok'])
        with patch.object(launcher, 'TIMEOUT', .2):
            start = time.monotonic()
            status = self.run_child('__import__("time").sleep(10); return 0')
        self.assertTrue(status['timed_out'])
        self.assertLess(status['returncode'], 0)
        self.assertFalse(status['ok'])
        self.assertLess(time.monotonic() - start, 3)

    def test_changed_library_or_missing_sealed_helper_never_launches(self):
        sources = dict.fromkeys(launcher.PROBE_SOURCES, b'import sys')
        pin = package.digest(self.library)
        with patch.object(subprocess, 'Popen') as spawn:
            with self.assertRaisesRegex(ValueError, 'inventory|inventories'):
                launcher.probe(self.files, self.verdict, self.fd, expected_library_sha256=pin,
                               probe_sources={launcher.PROBE_SOURCES[1]: sources[launcher.PROBE_SOURCES[1]]})
            self.files[package.LIBRARY] = b'T' * 2000
            with self.assertRaisesRegex(ValueError, 'native strip recovery library'):
                launcher.probe(self.files, self.verdict, self.fd, expected_library_sha256=pin, probe_sources=sources)
        spawn.assert_not_called()
