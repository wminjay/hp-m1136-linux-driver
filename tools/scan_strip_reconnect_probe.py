# SPDX-License-Identifier: GPL-2.0-or-later
"""Run one read-only GET6 through a root supervisor's retained strip lease."""
import argparse
import fcntl
import grp
import os
from pathlib import Path
import re
import resource
import stat

from driver_reimplementation.scanner_capture_profile import CONFIGURE_1200_NATIVE_BYTES, CONFIGURE_1200_NATIVE_CALLS
from driver_reimplementation.scanner_linux import Library, LinuxBackend
from tools.scan_capture_once import require_pi_account
from tools.scan_capture_package import sha256_pin
from tools.scan_reconnect_probe import ProbeError, verify_settings
from tools.scan_sane_1200 import connection


LEASE = Path('/var/lib/m1136-independent/usb.lease')
PHASES = ('scan-settings', 'scan-query', 'scan')
LOCK_ROW = re.compile(rb'^lock:[ \t]+[0-9]+: FLOCK[ \t]+ADVISORY[ \t]+WRITE[ \t]+'
                      rb'([0-9]+) ([0-9a-f]+):([0-9a-f]+):([0-9]+) 0 EOF$', re.MULTILINE)


def _proc(path):
    with open(path, 'rb') as stream:
        raw = stream.read(16385)
    if len(raw) > 16384:
        raise ValueError('Unexpected procfs metadata size')
    return raw


def _inherited_lock(fd, meta):
    parent = os.getppid()
    if parent <= 1:
        raise ValueError('Missing root supervisor')
    status = _proc(f'/proc/{parent}/status')
    if not re.search(rb'^Uid:[ \t]+0[ \t]+0[ \t]+0[ \t]+0$', status, re.MULTILINE):
        raise ValueError('Root supervisor required')
    rows = LOCK_ROW.findall(_proc(f'/proc/self/fdinfo/{fd}'))
    if len(rows) != 1:
        raise ValueError('Missing exclusive inherited USB lease lock')
    pid, major, minor, inode = rows[0]
    if ((int(pid), int(major, 16), int(minor, 16), int(inode)) !=
            (parent, os.major(meta.st_dev), os.minor(meta.st_dev), meta.st_ino) or os.getppid() != parent):
        raise ValueError('USB lease lock is not held by the root supervisor')


def _lease_snapshot(fd, marker):
    try:
        anchor = LEASE.parent.lstat()
        if ((anchor.st_uid, anchor.st_gid) != (0, 0) or anchor.st_mode & 0o022 or
                not stat.S_ISDIR(anchor.st_mode)):
            raise ValueError('Untrusted lease directory')
        group = grp.getgrnam('lp').gr_gid

        def checked(info):
            if (not stat.S_ISREG(info.st_mode) or
                    (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode), info.st_nlink, info.st_size) !=
                    (0, group, 0o660, 1, len(marker))):
                raise ValueError('Untrusted USB lease file')
            return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns

        if fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE != os.O_RDONLY:
            raise ValueError('Inherited USB lease must be read-only')
        original = os.fstat(fd)
        expected = checked(original)
        if checked(LEASE.lstat()) != expected or os.pread(fd, len(marker) + 1, 0) != marker:
            raise ValueError('Retained USB lease path or phase changed')
        _inherited_lock(fd, original)
        if (checked(os.fstat(fd)) != expected or checked(LEASE.lstat()) != expected
                or not os.path.samestat(anchor, LEASE.parent.lstat())):
            raise ValueError('USB lease changed during observation')
        return (anchor.st_dev, anchor.st_ino), expected
    except (OSError, ValueError, KeyError) as error:
        raise ProbeError('lease') from error


def probe(address, phase, boot_id, node_identity, port_identity, library, library_sha256, lease_fd):
    """One settled settings exchange. Never clear, unlock, or close the inherited lease FD."""
    try:
        require_pi_account(1000)
        if (os.getgid(), os.getegid()) != (1000, 1000):
            raise PermissionError('Fixed ordinary scanner group required')
        if (type(address) is not int or not 1 <= address <= 127 or phase not in PHASES or
                type(boot_id) is not str or not re.fullmatch('[0-9a-f]{32}', boot_id) or
                len(node_identity) != 3 or len(port_identity) != 2 or
                any(type(number) is not int or number < 0 for number in (*node_identity, *port_identity)) or
                not Path(library).is_absolute() or not sha256_pin(library_sha256) or
                type(lease_fd) is not int or lease_fd < 3):
            raise ValueError('Exact reconnect probe arguments required')
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    except (TypeError, OSError, ValueError, RuntimeError) as error:
        raise ProbeError('setup') from error

    marker = (phase + '\n').encode('ascii')
    retained = _lease_snapshot(lease_fd, marker)
    expected = boot_id, tuple(node_identity), tuple(port_identity)

    def bookend():
        if _lease_snapshot(lease_fd, marker) != retained:
            raise ProbeError('lease')
        try:
            if connection(address) != expected:
                raise ValueError('Reconnected USB identity changed')
        except (OSError, ValueError, RuntimeError) as error:
            raise ProbeError('identity') from error
        if _lease_snapshot(lease_fd, marker) != retained:
            raise ProbeError('lease')

    bookend()
    try:
        backend = LinuxBackend(Library(library, library_sha256), address, byte_budget=CONFIGURE_1200_NATIVE_BYTES,
                               call_budget=CONFIGURE_1200_NATIVE_CALLS)
    except (TypeError, OSError, ValueError, RuntimeError) as error:
        raise ProbeError('setup') from error
    bookend()
    try:
        verify_settings(backend)
    finally:
        bookend()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--address', type=int, required=True)
    parser.add_argument('--phase', choices=PHASES, required=True)
    parser.add_argument('--boot-id', required=True)
    parser.add_argument('--node-identity', type=int, nargs=3, metavar=('DEV', 'INO', 'RDEV'), required=True)
    parser.add_argument('--port-identity', type=int, nargs=2, metavar=('DEV', 'INO'), required=True)
    parser.add_argument('--library', type=Path, required=True)
    parser.add_argument('--library-sha256', required=True)
    parser.add_argument('--lease-fd', type=int, required=True)
    args = parser.parse_args(argv)
    try:
        probe(**vars(args))
    except ProbeError as error:
        print(error)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
