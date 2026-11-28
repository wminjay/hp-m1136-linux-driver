# SPDX-License-Identifier: GPL-2.0-or-later
"""Borrow the one pre-provisioned registry for a future printpi first-page run.

No path arguments, creation, repair, reservation, GO, USB or service calls.
Administrative provisioning is separate: /var/lib/m1136-first-page must be
root:root 0755; inside it `registry` is uid/gid 1000 0700 and `registry.id`
is root:root 0444, single-link, exact >8sQQ (magic, registry st_dev, st_ino).
Never recreate any of these to recover a consumed/unknown attempt. The stamp
binds a directory; it does not identify an approval, a program or a job.
"""
from contextlib import contextmanager, ExitStack
import os
import stat
import struct

STAMP = struct.Struct('>8sQQ')
MAGIC = b'M1136R1\0'


class RegistryFault(ValueError):
    pass


def _require(ok, msg):
    if not ok:
        raise RegistryFault(msg)


def _directory(s, role):
    _require(stat.S_ISDIR(s.st_mode) and s.st_nlink > 0, 'registry path is not a linked directory')
    mode = stat.S_IMODE(s.st_mode)
    if role == 'registry':
        _require((s.st_uid,s.st_gid,mode) == (1000,1000,0o700), 'registry owner or permissions')
    elif role == 'anchor':
        _require((s.st_uid,s.st_gid,mode) == (0,0,0o755), 'anchor owner or permissions')
    else:
        _require(s.st_uid == 0 and not mode & 0o022, 'writable or untrusted ancestor')


def _stamp(s):
    _require(stat.S_ISREG(s.st_mode) and s.st_size == STAMP.size and s.st_nlink == 1 and
             (s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode)) == (0,0,0o444), 'registry stamp metadata')
    return (s.st_dev,s.st_ino,s.st_mtime_ns,s.st_ctime_ns)


@contextmanager
def open_first_page_registry():
    """Yield (borrowed fd, recheck function) in a stable, cooperative OS/tree.

    A caller must recheck at each side-effect boundary while inside the context.
    Do not close, escape or replace the borrowed fd; no external fd reaper. This
    is not exclusion against malicious root/the owning uid, mount replacement,
    inode reuse or a client that ignores the registry. There is no fallback.
    """
    u = os.uname()
    _require((u.sysname,u.nodename,u.machine,os.getuid(),os.geteuid()) ==
             ('Linux','printpi','armv6l',1000,1000), 'unexpected registry consumer')
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
    with ExitStack() as stack:
        def held(name, flags, parent=None):
            fd = os.open(name,flags,dir_fd=parent)
            stack.callback(os.close,fd)
            return fd

        entries = []
        parent = None
        for name,role in (('/','ancestor'),('var','ancestor'),('lib','ancestor'),
                          ('m1136-first-page','anchor'),('registry','registry')):
            fd = held(name,flags | os.O_DIRECTORY,parent)
            info = os.fstat(fd)
            _directory(info,role)
            entries.append((parent,name,fd,role,info))
            parent = fd
        anchor,registry = entries[-2][2],entries[-1][2]
        def no_renewal():
            try:os.stat('renew.once',dir_fd=anchor,follow_symlinks=False)
            except FileNotFoundError:return
            raise RegistryFault('registry renewal is pending or has an unknown result')
        no_renewal()
        named_stamp = os.stat('registry.id',dir_fd=anchor,follow_symlinks=False)
        stamp_id = _stamp(named_stamp)  # reject special files before any open
        sf = held('registry.id',flags | os.O_NONBLOCK,anchor)

        active = True
        def recheck():
            _require(active, 'registry borrow has ended')
            no_renewal()
            for parent,name,fd,role,initial in entries:
                for current in (os.fstat(fd),os.stat(name,dir_fd=parent,follow_symlinks=False)):
                    _directory(current,role)
                    _require(os.path.samestat(initial,current),'registry path changed')
            _require(_stamp(os.fstat(sf)) == stamp_id, 'stamp changed before read')
            raw = os.pread(sf,STAMP.size+1,0)
            _require(len(raw)==STAMP.size and STAMP.unpack(raw)==(MAGIC,entries[-1][4].st_dev,entries[-1][4].st_ino),
                     'stamp does not name the held registry')
            _require(_stamp(os.fstat(sf))==stamp_id and
                     _stamp(os.stat('registry.id',dir_fd=anchor,follow_symlinks=False))==stamp_id,'stamp changed after read')

        try:
            recheck()
            yield registry,recheck
            recheck()  # Normal exit only; do not mask the caller's exception.
        finally:
            active = False  # A retained recheck cannot inspect recycled fd numbers.
