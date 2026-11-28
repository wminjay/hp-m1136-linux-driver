# SPDX-License-Identifier: GPL-2.0-or-later
"""Internal observe-and-stop adapter. No entry point, spawn, wait, decision or USB.

Requires a dedicated cooperative owner at READY with retained registry,
artifacts and readonly image descriptors. Does not operate on the B2 namespace.
The surrounding owner must close the IPC writer before waiting its child once,
including on failure here. Stop is only a flag and is not child termination.
"""
from dataclasses import asdict
import fcntl
import hashlib
import os
import stat
import struct
import threading

from . import print_child_maps_v2 as maps
from .print_child_maps import MAX_MAPS, MAX_STAT, MAX_READS, parse_stat
from .print_transaction import TransactionFault, _identity, _integer, _require

_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
_REGISTRY = maps.OBSERVER_IMAGE.rsplit('/', 2)[0]


def _proc_id(s):
    return s.st_dev, s.st_ino, s.st_mode, s.st_uid, s.st_gid


def _hash_fd(owner, fd, size):
    """pread: never disturb the offset shared with the READY child."""
    digest = hashlib.sha256()
    offset = 0
    for _ in range(64):
        owner._active()
        wanted = min(65536, size+1-offset)
        data = os.pread(fd, wanted, offset)
        owner._active()
        _require(type(data) is bytes and len(data) <= wanted, 'File read contract')
        if not data:
            _require(offset == size, 'Short fixed file')
            return digest.hexdigest()
        offset += len(data)
        _require(offset <= size, 'Oversize fixed file')
        digest.update(data)
    raise TransactionFault('Fixed file read-call bound')


class _View:
    # Fixed for the observation entry point; distinct sealed experiments can
    # reuse the fd mechanics without rewriting paths read from procfs.
    _spec = maps._OBSERVER_FILES
    _assess = staticmethod(maps.assess_observer_maps)

    def __init__(self, owner):
        self.o = owner
        self.dirs = []
        self.files = []
        self.child = owner._child
        self.pid = _integer(owner._pid, 1, 2**31-1)
        self.ppid = os.getpid()

    def ready(self):
        o = self.o
        o._active()
        _require(o._lane == 'linux' and o._busy and o._spawn_returned and not o._exit_observed and
                 self.child is not None and self.child is o._child and self.pid == o._pid == self.child.pid and
                 self.child.returncode is None and not o._acquisition_unknown and not o._close_uncertain,
                 'Known retained child and clean owner required')
        s = o._channel.status()
        _require(s.stage == 'ready' and s.ready_packet_and_eof_observed and s.child_pid_reported_by_caller == self.pid
                 and not (s.failed or s.stop_requested or s.decision_write_attempted or s.acquisition_uncertain or s.close_uncertain)
                 and s.decision is None and s.pending_known_descriptors == 1, 'Undecided READY channel required')

    def open(self, name, parent=None, directory=False):
        return self.o._acquire(os.open, name, _FLAGS | (os.O_DIRECTORY if directory else 0), dir_fd=parent)

    def directory(self, name, parent=None, uid=0):
        fd = self.open(name, parent, True).number
        s = os.fstat(fd)
        _require(stat.S_ISDIR(s.st_mode) and s.st_uid == uid and not s.st_mode & 0o022, 'Directory mode/owner')
        self.dirs.append((parent, name, fd, _proc_id(s)))
        return fd

    def prepare(self):
        self.private_dirs()
        root = self.directory('/')
        self.proc = self.directory(str(self.pid), self.directory('proc', root), 1000)
        libs = self.directory('arm-linux-gnueabihf', self.directory('lib', self.directory('usr', root)))
        etc = self.directory('etc', root)
        for i, (path, size, pin, uid, mode) in enumerate(self._spec):
            parent = self.o._artifacts.number if i == 0 else etc if i == 4 else libs
            name = path.rsplit('/', 1)[1]
            before = os.stat(name, dir_fd=parent, follow_symlinks=False)
            _require((before.st_mode, before.st_size, before.st_uid) == (mode, size, uid) and
                     (before.st_nlink == 1 if i == 0 else before.st_nlink > 0), 'Fixed leaf profile')
            fd = self.o._image.number if i == 0 else self.open(name, parent).number
            _require(fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE == os.O_RDONLY, 'Readonly files required')
            stamp = _identity(before)
            _require(_identity(os.fstat(fd)) == stamp and (i or stamp == self.o._image_identity), 'Fixed leaf changed at open')
            self.files.append((parent, name, fd, stamp))

    def private_dirs(self):
        o = self.o
        o._root_ok()
        a = os.fstat(o._artifacts.number)
        o._directory_info(a)
        _require(_proc_id(a) == _proc_id(os.stat('parent-artifacts', dir_fd=o._root.number, follow_symlinks=False)),
                 'Private artifacts directory changed')

    def stable(self):
        self.ready()
        self.private_dirs()
        for parent, name, fd, ident in self.dirs:
            _require(_proc_id(os.fstat(fd)) == ident == _proc_id(os.stat(name, dir_fd=parent, follow_symlinks=False)),
                     'Fixed directory replaced')
        for parent, name, fd, stamp in self.files:
            _require(_identity(os.fstat(fd)) == stamp == _identity(os.stat(name, dir_fd=parent, follow_symlinks=False)),
                     'Fixed leaf replaced')
        _require(_identity(os.stat('exe', dir_fd=self.proc, follow_symlinks=True)) == self.o._image_identity, 'Known child exe differs')

    def proc_bytes(self, name, limit):
        token = self.open(name, self.proc)
        try:
            s = os.fstat(token.number)
            _require(stat.S_ISREG(s.st_mode) and s.st_uid == 1000 and not s.st_mode & 0o222, 'Proc leaf profile')
            out = bytearray()
            for _ in range(MAX_READS):
                self.o._active()
                wanted = min(4096, limit+1-len(out))
                data = os.read(token.number, wanted)
                self.o._active()
                _require(type(data) is bytes and len(data) <= wanted, 'Proc read contract')
                if not data:
                    break
                out.extend(data)
                _require(len(out) <= limit, 'Proc read bound')
            else:
                raise TransactionFault('Proc read-call bound')
            _require(_proc_id(os.fstat(token.number)) == _proc_id(s) ==
                     _proc_id(os.stat(name, dir_fd=self.proc, follow_symlinks=False)), 'Proc leaf changed')
            return bytes(out)
        finally:
            self.o._close(token)

    def life(self):
        return parse_stat(self.proc_bytes('stat', MAX_STAT), pid=self.pid, ppid=self.ppid)

    def sample(self, previous_life=None):
        self.stable()
        life = self.life()
        if previous_life is not None:
            _require(life == previous_life, 'Different child lifetime before second sample')
        files = []
        for (path, size, pin, uid, mode), (_, _, fd, stamp) in zip(self._spec, self.files, strict=True):
            measured = _hash_fd(self.o, fd, size)
            _require(measured == pin, 'Fixed file digest differs')
            files.append(maps.FileFact(path, size, measured, uid, mode, os.major(stamp[0]), os.minor(stamp[0]), stamp[1]))
        raw = self.proc_bytes('maps', MAX_MAPS)
        facts = self._assess(raw, tuple(files))
        _require(self.life() == life, 'Child lifetime changed during sample')
        self.stable()
        return raw, tuple(files), life, facts


def observe_ready_then_stop(owner):
    """Observe only in a distinct pre-decision stage. Stop on every owner-thread exit."""
    _require(threading.current_thread() is owner._owner, 'Wrong observer thread')
    start = len(owner._descriptors)
    try:
        _require(owner._stage == 'observe-ready', 'Dedicated observation stage required')
        owner._stage = 'observe-ready-v2'  # Not reentrant; no production controller enters this stage.
        host = os.uname()
        _require((host.sysname, host.nodename, host.machine, host.release, struct.calcsize('P'), os.geteuid(), os.sysconf('SC_PAGE_SIZE')) ==
                 ('Linux','printpi','armv6l','6.12.109+rpt-rpi-v6',4,1000,4096), 'Fixed Linux observation host required')
        _require(owner._policy['registry_path'] == _REGISTRY and owner._policy['build_sha256'] == maps._OBSERVER_FILES[0][2],
                 'Fixed observation namespace and fake image required')
        view = _View(owner)
        view.ready()
        view.prepare()
        first = view.sample()
        second = view.sample(first[2])
        _require(first == second, 'Changed samples or child lifetime')
        owner._active()
        return dict(**second[3], **second[2], samples=2, files=[asdict(f) for f in second[1]],
                    decision_permitted=False, continuous_identity_proven=False)
    finally:
        try:
            owner.request_stop()  # Only sets flags. Owner must still abort pipes before its wait.
        finally:
            failure = None
            for i in reversed(range(start, len(owner._descriptors))):
                try:
                    owner._close(owner._descriptors[i])  # Skips unknown or already attempted.
                except BaseException as exc:
                    if failure is None:
                        failure = exc
            if failure is not None:
                raise failure
