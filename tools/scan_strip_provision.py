# SPDX-License-Identifier: GPL-2.0-or-later
"""Provision the two fixed root-owned strip maintenance directories on printpi."""
from contextlib import ExitStack
import os
from pathlib import Path
import re
import stat
import struct


ANCHOR = Path('/var/lib/m1136-independent')
LEAVES = ('strip-consumed', 'strip-windows')
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


def _require_host():
    host = os.uname()
    if ((host.nodename, host.machine, struct.calcsize('P')) != ('printpi', 'armv6l', 4) or
            (os.getuid(), os.geteuid(), os.getgid(), os.getegid()) != (0, 0, 0, 0)):
        raise PermissionError('Expected the fixed root process on printpi')


def _mount_id(fd):
    # st_dev and st_ino alone cannot distinguish a bind mount of the same inode.
    info = os.open(f'/proc/self/fdinfo/{fd}', os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        raw = os.read(info, 4097)
    finally:
        os.close(info)
    ids = re.findall(rb'^mnt_id:[ \t]+([0-9]+)$', raw, re.MULTILINE)
    if len(raw) > 4096 or len(ids) != 1:
        raise OSError('Cannot establish the Linux mount identity')
    return int(ids[0])


def _identity(fd, *, private):
    info = os.fstat(fd)
    mode = stat.S_IMODE(info.st_mode)
    if (not stat.S_ISDIR(info.st_mode) or info.st_nlink <= 0 or
            (info.st_uid, info.st_gid) != (0, 0) or mode & 0o022 or (private and mode != 0o700)):
        raise PermissionError('Untrusted strip directory ownership or mode')
    return info.st_dev, info.st_ino, _mount_id(fd)


def _run(create):
    _require_host()
    with ExitStack() as stack:
        bound = {}

        def inspect(name, parent, *, private=False, optional=False):
            try:
                fd = os.open(name, DIR_FLAGS, dir_fd=parent)
            except FileNotFoundError:
                if optional:
                    return None
                raise
            stack.callback(os.close, fd)
            identity = _identity(fd, private=private)
            if root_mount is not None and identity[2] != root_mount:
                raise PermissionError('Unexpected mount on the strip directory path')
            return fd, identity

        def recheck():
            for (name, parent), (initial, private) in bound.items():
                # A fresh open detects a replacement or new mount even if it
                # exposes an inode with the original device and inode number.
                try:
                    fd = os.open(name, DIR_FLAGS, dir_fd=parent)
                except FileNotFoundError:
                    if initial is None:
                        continue
                    raise PermissionError('Strip directory binding disappeared') from None
                try:
                    if initial is None or _identity(fd, private=private) != initial[1]:
                        raise PermissionError('Strip directory binding changed')
                finally:
                    os.close(fd)

        anchor = None
        root_mount = None
        for name in ANCHOR.parts:
            parent = anchor
            binding = inspect(name, parent)
            anchor = binding[0]
            if root_mount is None:
                root_mount = binding[1][2]
            bound[name, parent] = (binding, False)

        for name in LEAVES:
            bound[name, anchor] = (inspect(name, anchor, private=True, optional=True), True)
        recheck()

        statuses = {}
        for name in LEAVES:
            binding, _ = bound[name, anchor]
            if binding is None and create:
                recheck()
                os.mkdir(name, 0o700, dir_fd=anchor)
                bound[name, anchor] = (inspect(name, anchor, private=True), True)
                statuses[name] = 'created'
            else:
                statuses[name] = 'missing' if binding is None else 'existing'
        if create:
            recheck()
            for name in LEAVES:
                os.fsync(bound[name, anchor][0][0])
            os.fsync(anchor)
        recheck()
        return dict(anchor=str(ANCHOR), ready='missing' not in statuses.values(), directories=statuses)


def check():
    """Report missing and existing state without writing or syncing anything."""
    return _run(False)


def provision():
    """Create only missing directories and sync the established bindings."""
    return _run(True)
