# SPDX-License-Identifier: GPL-2.0-or-later
"""Create only the fixed printpi registry, in a separately approved admin run.

Standalone stdlib source for isolated Python; no imports from the working tree.
No adopt, repair, delete, retry, alternate path or print capability. Use a
single controlling process with a separately consumed invocation record. If a
call does not return, stop even if the directory is absent or looks complete.
Assumes cooperative OS/admin/consumer, trusted local filesystem, stable fds.
"""
from contextlib import ExitStack
import json
import os
import stat
import struct
import sys


class ProvisionFault(ValueError):
    pass


def need(ok, why):
    if not ok:
        raise ProvisionFault(why)


def provision():
    u = os.uname()
    need((u.sysname, u.nodename, u.machine, os.getuid(), os.geteuid(), os.getgid(), os.getegid()) ==
         ('Linux', 'printpi', 'armv6l', 0, 0, 0, 0), 'wrong host or admin identity')
    dirs = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    held = []
    with ExitStack() as stack:
        def retain(name, flags, parent):
            fd = os.open(name, flags, 0o600, dir_fd=parent)
            stack.callback(os.close, fd)  # known descriptors, once each, even on error
            return fd

        def directory(name, parent, expected=None):
            fd = retain(name, dirs, parent)
            ident = os.fstat(fd)
            held.append((name, parent, fd, ident, expected))
            check_dirs()
            return fd

        def check_dirs():
            for name, parent, fd, initial, expected in held:
                for s in (os.fstat(fd), os.stat(name, dir_fd=parent, follow_symlinks=False)):
                    need(os.path.samestat(initial, s) and stat.S_ISDIR(s.st_mode) and s.st_nlink > 0,
                         'directory identity changed')
                    if expected is None:
                        need(s.st_uid == 0 and not (s.st_mode & 0o022), 'untrusted ancestor')
                    else:
                        need((s.st_uid, s.st_gid, stat.S_IMODE(s.st_mode)) == expected, 'unexpected directory mode/owner')

        parent = None
        for name in ('/', 'var', 'lib'):
            parent = directory(name, parent)
        # mkdir itself decides exclusivity; never open/adopt an existing anchor.
        anchor_name = 'm1136-first-page'
        private = (0, 0, 0o700)
        os.mkdir(anchor_name, 0o700, dir_fd=parent)
        anchor = directory(anchor_name, parent, private)
        os.fsync(parent)
        check_dirs()
        os.mkdir('registry', 0o700, dir_fd=anchor)
        registry = directory('registry', anchor, private)
        reg = os.fstat(registry)
        os.fchown(registry, 1000, 1000)
        held[-1] = (*held[-1][:4], (1000, 1000, 0o700))
        check_dirs()
        os.fsync(registry)
        data = struct.pack('>8sQQ', b'M1136R1\0', reg.st_dev, reg.st_ino)
        leaf = 'registry.id'

        def stamp_meta(s, size, mode):
            need(os.path.samestat(first, s) and stat.S_ISREG(s.st_mode) and s.st_nlink == 1 and
                 (s.st_uid, s.st_gid, stat.S_IMODE(s.st_mode), s.st_size) == (0, 0, mode, size),
                 'wrong stamp identity, type, size or permissions')

        # Separate scope: a missing close return must stop publication.
        check_dirs()
        fd = os.open(leaf, os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=anchor)
        try:
            first = os.fstat(fd)
            stamp_meta(first, 0, 0o600)
            stamp_meta(os.stat(leaf, dir_fd=anchor, follow_symlinks=False), 0, 0o600)
            need(os.write(fd, data) == len(data), 'short stamp write')
            need(os.pread(fd, len(data) + 1, 0) == data, 'stamp readback mismatch')
            os.fchmod(fd, 0o444)
            stamp_meta(os.fstat(fd), len(data), 0o444)
            os.fsync(fd)
        finally:
            os.close(fd)
        check_dirs()
        stamp_meta(os.stat(leaf, dir_fd=anchor, follow_symlinks=False), len(data), 0o444)
        os.fsync(anchor)
        # Until this transition the reader rejects the anchor and uid 1000
        # cannot traverse it, including after a partial write or failed close.
        check_dirs()
        os.fchmod(anchor, 0o755)
        held[-2] = (*held[-2][:4], (0, 0, 0o755))
        check_dirs()
        os.fsync(anchor)
        os.fsync(parent)
        check_dirs()
        stamp_meta(os.stat(leaf, dir_fd=anchor, follow_symlinks=False), len(data), 0o444)
    # Only after all known directory closes returned as well. No lookup of jobs.
    return {'result': 'provision-calls-returned', 'registry_dev': reg.st_dev, 'registry_ino': reg.st_ino,
            'attempt_reserved': False, 'execution_authorized': False}


if __name__ == '__main__':
    need(sys.argv[1:] == ['--create-first-page-registry'] and sys.flags.isolated and sys.flags.no_site and
         sys.dont_write_bytecode, 'fixed isolated invocation required')
    print(json.dumps(provision(), sort_keys=True), flush=True)
