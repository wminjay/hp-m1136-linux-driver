# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only Pi entry for checking a stopped strip window after USB reconnect."""

from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
import fcntl
import grp
import os
import stat
import struct
from typing import Callable

from tools import print_first_page_issue as issue
from tools import print_first_page_window as service_window
from tools import scan_recover_reconnect as legacy
from tools import scan_strip_reconnect as reconnect
from tools import scan_strip_recovery_evidence as evidence
from tools.scan_capture_package import need, sha256_pin
from tools.scan_strip_root import DIR_FLAGS, EVIDENCE


LEASE = legacy.LEASE
LOCK = fcntl.LOCK_EX | fcntl.LOCK_NB


def require_host():
    machine = os.uname()
    if (machine.sysname, machine.nodename, machine.machine, os.getuid(), os.geteuid(),
        os.getgid(), os.getegid(), struct.calcsize('P')) != ('Linux', 'printpi', 'armv6l', 0, 0, 0, 0, 4):
        raise PermissionError('Strip reconnect check requires the fixed root Pi process')


def check_directory(fd, name, mode, parent=None):
    held = os.fstat(fd)
    named = os.stat(name, dir_fd=parent, follow_symlinks=False)
    need(all(stat.S_ISDIR(info.st_mode) and info.st_nlink > 0 and
             (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (0, 0, mode)
             for info in (held, named)) and os.path.samestat(held, named), 'Fixed root strip directory changed')


def open_directory(stack, name, mode, parent=None):
    fd = os.open(name, DIR_FLAGS, dir_fd=parent)
    stack.callback(os.close, fd)
    check_directory(fd, name, mode, parent)
    return fd


def lease_metadata(info, group):
    need(stat.S_ISREG(info.st_mode) and
         (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode), info.st_nlink) == (0, group, 0o660, 1),
         'Fixed root:lp USB lease metadata required')
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def lease_observation(fd, parent, name, group):
    before = lease_metadata(os.fstat(fd), group)
    need(0 < before[2] <= 32, 'Expected a bounded retained strip lease marker')
    marker = os.pread(fd, 33, 0)
    need(len(marker) == before[2] and before == lease_metadata(os.fstat(fd), group) ==
         lease_metadata(os.stat(name, dir_fd=parent, follow_symlinks=False), group), 'USB lease changed during observation')
    return dict(lease_identity=before[:2], lease_marker=marker, lease_changed_usec=max(before[3:]) // 1000)


@dataclass(frozen=True)
class LockedEvidence:
    receipts: dict
    lease: int
    state: int
    control: int
    group: int
    observe: Callable
    check_paths: Callable


@contextmanager
def _locked_evidence(package_pin, child_pin):
    """Borrow the retained read-only lease FD and trusted observations under both locks."""
    require_host()
    need(sha256_pin(package_pin) and sha256_pin(child_pin), 'Independent strip package and child receipt pins required')
    with ExitStack() as stack:
        state = open_directory(stack, LEASE.parent, 0o755)
        anchor = open_directory(stack, EVIDENCE.name, 0o700, state)
        fcntl.flock(anchor, LOCK)
        control = open_directory(stack, package_pin, 0o700, anchor)
        lease = os.open(LEASE.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=state)
        stack.callback(os.close, lease)
        fcntl.flock(lease, LOCK)
        group = grp.getgrnam('lp').gr_gid

        def check_paths():
            check_directory(state, LEASE.parent, 0o755)
            check_directory(anchor, EVIDENCE.name, 0o700, state)
            check_directory(control, package_pin, 0o700, anchor)

        def observe():
            check_paths()
            before = lease_observation(lease, state, LEASE.name, group)
            boot = legacy.current_boot_id()
            address = legacy.address()
            units = service_window.snapshot() | legacy.independent_states()
            census = issue.device_holders({'device': {'address': address}}, scanner=True)
            need(boot == legacy.current_boot_id() and address == legacy.address(), 'Scanner changed during metadata census')
            need(before == lease_observation(lease, state, LEASE.name, group), 'USB lease changed during metadata census')
            check_paths()
            return dict(before, boot_id=boot, address=address, units=units, census=census)

        check_paths()
        receipts = evidence.inspect(EVIDENCE / package_pin, package_sha256=package_pin, child_sha256=child_pin)
        check_paths()
        yield LockedEvidence(receipts, lease, state, control, group, observe, check_paths)
        check_paths()


def check(package_pin, child_pin):
    """Check trusted reconnect evidence while holding the evidence and USB lease locks."""
    with _locked_evidence(package_pin, child_pin) as held:
        return reconnect.verify_reconnect(held.receipts, observe=held.observe)
