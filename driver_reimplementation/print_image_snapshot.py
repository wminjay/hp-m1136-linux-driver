# SPDX-License-Identifier: GPL-2.0-or-later
"""Exclusive, checkpointed private fake DATA snapshots; never an executable.

Only five previously reviewed immutable fake byte strings are accepted. Creates
one NEW 0700 child and one O_EXCL 0600 backend.data, writes bounded progress,
seals it 0400, observes file/directory fsync returns, closes the writer once,
then acquires the unchanged read-only binding. No launch, fd transfer, production
admission, unlink/rmdir/rename/truncate, overwrite, rollback, resume or retry.

The caller lends an owned private readonly/CLOEXEC directory fd, kept stable for
this object's lifetime. Its absolute path/provisioning/authorization is NOT
established. Directory presence only excludes the same name while it remains;
this is not a root-wide registry seal, crash-resumable journal or trusted lock.
Fsync return observations do not prove power-loss durability. Cooperative OS,
filesystem, single owner thread and no internal/descriptor mutation are trusted.
Malicious same-UID/root writers, ACL/mount/inode/fd reuse and arbitrary Python
async exception windows are outside guarantees. IO has no hard deadline.
"""
from dataclasses import dataclass, field
import fcntl
import os
import re
import stat
import threading

from .print_image_binding import FakeImageBinding, BindingStatus, LEAF
from .print_linux_image import inspect_pinned_fake

MAX_WRITE_CALLS = 64


class SnapshotFault(ValueError):
    """Preserve the name/bytes and stop; never a retry or execution permission."""


def _need(condition, message):
    if not condition:
        raise SnapshotFault(message)


def _identity(s):
    return (s.st_dev, s.st_ino, s.st_mode, s.st_uid, s.st_gid, s.st_nlink,
            s.st_size, s.st_mtime_ns, s.st_ctime_ns)


def _base(s):
    return (s.st_dev, s.st_ino, s.st_uid, s.st_gid, s.st_nlink)


@dataclass
class _FD:
    number: int | None = None
    close_attempted: bool = False


@dataclass(frozen=True, slots=True)
class SnapshotStatus:
    phase: str
    failed: bool
    preparation_attempted: bool
    mkdir_attempted: bool
    mkdir_returned: bool
    mkdir_unknown: bool
    acquisition_unknown: bool
    close_uncertain: bool
    checkpoints_returned: tuple[str, ...]
    pending_checkpoint: str | None
    accepted_write_bytes: int
    write_uncertain: bool
    mode_seal_returned: bool
    writer_close_returned: bool  # normal preparation close gate, NOT cleanup close history
    readback_observed: bool
    verified_and_held: bool
    known_fds_not_close_attempted: int
    historical_role: str | None
    image_sha256: str | None
    reader: BindingStatus | None
    execution_authorized: bool = field(default=False, init=False)
    executable_fd_bound: bool = field(default=False, init=False)
    running_image_attested: bool = field(default=False, init=False)
    dependency_closure_verified: bool = field(default=False, init=False)
    power_loss_durability_proven: bool = field(default=False, init=False)


class PrivateFakeSnapshot:
    """One prepare; repeated explicit checks until failure; explicit close only.

    No context manager/destructor. Known cleanup is independent of failed
    checkpoints. Unknown open/close is never guessed or retried. Reentrant or
    foreign control calls poison without closing underneath the active owner;
    an idle owner must subsequently close. Status is diagnostic, not an atomic
    thread/process receipt, capability, or permission to choose another name.
    """
    def __init__(self, parent_fd, directory_name):
        _need(type(parent_fd) is int and parent_fd >= 0, 'Borrowed directory fd required')
        _need(type(directory_name) is str and
              re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}', directory_name) is not None,
              'Single bounded new directory name required')
        self._parent, self._name = parent_fd, directory_name
        self._owner = threading.current_thread()
        self._busy = self._failed = self._closed = self._attempted = False
        self._mkdir_attempted = self._mkdir_returned = self._mkdir_unknown = False
        self._acquisition_unknown = self._close_uncertain = False
        self._write_uncertain = self._mode_sealed = self._writer_closed = self._readback = False
        self._reader_close_attempted = self._reader_close_unknown = False
        self._phase = 'new'
        self._parent_identity = self._root_identity = self._file_base = self._final_identity = None
        self._root = self._writer = self._reader = self._facts = None
        self._slots = []; self._checkpoints = []
        self._pending_checkpoint = None
        self._written = 0

    def status(self):
        reader = None if self._reader is None else self._reader.status()
        failed = self._failed or (reader is not None and reader.failed)
        return SnapshotStatus(
            'poisoned' if failed and not self._closed else self._phase, failed, self._attempted,
            self._mkdir_attempted, self._mkdir_returned, self._mkdir_unknown,
            self._acquisition_unknown or (reader is not None and reader.acquisition_unknown),
            self._close_uncertain or self._reader_close_unknown or (reader is not None and reader.close_uncertain),
            tuple(self._checkpoints), self._pending_checkpoint, self._written, self._write_uncertain,
            self._mode_sealed, self._writer_closed, self._readback,
            self._phase == 'held' and not failed and not self._closed,
            sum(s.number is not None and not s.close_attempted for s in self._slots) +
            (0 if reader is None else reader.known_fds_not_close_attempted),
            None if self._facts is None else self._facts.historical_role,
            None if self._facts is None else self._facts.image.sha256, reader)

    def _enter(self, closing=False):
        if self._busy or threading.current_thread() is not self._owner:
            self._failed = True
            raise SnapshotFault('Owner-thread non-reentrant operation required')
        if not closing and (self._failed or self._closed):
            self._failed = True
            raise SnapshotFault('Snapshot permanently stopped')
        self._busy = True

    def _active(self):
        _need(not self._failed and not self._closed, 'Snapshot permanently stopped')

    @staticmethod
    def _directory_info(s):
        _need(stat.S_ISDIR(s.st_mode) and stat.S_IMODE(s.st_mode) == 0o700 and
              s.st_uid == os.geteuid() and s.st_nlink > 0, 'Owned 0700 directory required')

    @staticmethod
    def _flags(fd, writer=False):
        f = fcntl.fcntl(fd, fcntl.F_GETFL)
        _need(f & os.O_ACCMODE == (os.O_WRONLY if writer else os.O_RDONLY) and
              not f & getattr(os, 'O_PATH', 0) and bool(f & os.O_APPEND) == writer,
              'Unexpected descriptor flags')
        _need(fcntl.fcntl(fd, fcntl.F_GETFD) & fcntl.FD_CLOEXEC, 'CLOEXEC required')

    def _parent_ok(self):
        self._active()
        s = os.fstat(self._parent); self._directory_info(s); self._flags(self._parent)
        identity = (s.st_dev, s.st_ino, s.st_mode, s.st_uid, s.st_gid)
        if self._parent_identity is None: self._parent_identity = identity
        _need(identity == self._parent_identity, 'Borrowed anchor changed')
        self._active()

    def _root_ok(self, *, after_create=False):
        self._parent_ok()
        a = os.fstat(self._root.number)
        b = os.stat(self._name, dir_fd=self._parent, follow_symlinks=False)
        for s in (a, b): self._directory_info(s)
        _need(_identity(a) == _identity(b), 'Snapshot directory name changed')
        if after_create:
            # Only this one expected O_EXCL entry creation may update root
            # size/times and filesystem directory link accounting. Linux often
            # leaves nlink unchanged; APFS counts this one added file (+1).
            # This allowance exists ONLY at our own O_EXCL creation boundary.
            _need(_identity(a)[:5] == self._root_identity[:5] and
                  a.st_nlink - self._root_identity[5] in (0, 1), 'Snapshot root replaced')
            _need(os.listdir(self._root.number) == [LEAF], 'Unexpected snapshot entries')
            self._root_identity = _identity(a)
        else:
            _need(_identity(a) == self._root_identity, 'Snapshot directory changed')
        self._flags(self._root.number)
        self._active()

    def _file_ok(self, size, mode, *, stable=False, writer=True):
        self._root_ok()
        named = os.stat(LEAF, dir_fd=self._root.number, follow_symlinks=False)
        values = [named]
        if writer:
            values.append(os.fstat(self._writer.number)); self._flags(self._writer.number, True)
        for s in values:
            _need(stat.S_ISREG(s.st_mode) and stat.S_IMODE(s.st_mode) == mode and
                  s.st_uid == os.geteuid() and s.st_nlink == 1 and s.st_size == size and
                  _base(s) == self._file_base, 'Snapshot file identity/mode/size changed')
            if stable: _need(_identity(s) == self._final_identity, 'Sealed data metadata changed')
        if writer: _need(_identity(values[0]) == _identity(values[1]), 'Writer/name mismatch')
        self._active()

    def _open(self, name, flags, parent, mode=0o600):
        self._active()
        slot = _FD(); self._slots.append(slot)
        self._acquisition_unknown = True
        slot.number = os.open(name, flags, mode, dir_fd=parent)
        self._acquisition_unknown = False
        self._active()
        return slot

    def _checkpoint(self, fd, label):
        self._active()
        self._pending_checkpoint = label
        os.fsync(fd)
        self._checkpoints.append(label)
        self._pending_checkpoint = None
        self._active()

    def _close_fd(self, slot):
        if slot is None or slot.number is None or slot.close_attempted: return None
        previous = self._close_uncertain
        self._close_uncertain = True
        slot.close_attempted = True
        try:
            os.close(slot.number)
        except BaseException as exc:
            self._failed = True
            return exc
        self._close_uncertain = previous
        return None

    def _cleanup(self):
        self._phase = 'closing'
        interruption = None
        if self._reader is not None and not self._reader_close_attempted:
            self._reader_close_attempted = self._reader_close_unknown = True
            try:
                r = self._reader.close()
                self._reader_close_unknown = False
                if r.failed or r.close_uncertain or r.acquisition_unknown: self._failed = True
            except BaseException as exc:
                self._failed = True
                if isinstance(exc, (KeyboardInterrupt, SystemExit)): interruption = exc
        for slot in reversed(self._slots):
            exc = self._close_fd(slot)
            if interruption is None and isinstance(exc, (KeyboardInterrupt, SystemExit)): interruption = exc
        self._closed = True
        self._phase = 'closed'
        return interruption

    def _failed_operation(self, exc):
        self._failed = True
        interrupted = self._cleanup()
        if isinstance(exc, (KeyboardInterrupt, SystemExit)): raise exc
        if interrupted is not None: raise interrupted
        raise SnapshotFault('Snapshot stopped; preserve all entries, no retry or execution authority') from None

    def prepare(self, data):
        self._enter()
        try:
            _need(not self._attempted, 'Preparation already consumed')
            self._attempted = True
            self._phase = 'validating-input'
            self._facts = inspect_pinned_fake(data)  # immutable, bounded, fixed historical pins; no filesystem writes yet
            self._active(); self._parent_ok()
            self._phase = 'creating-directory'
            self._mkdir_attempted = self._mkdir_unknown = True
            os.mkdir(self._name, 0o700, dir_fd=self._parent)
            self._mkdir_returned = True; self._mkdir_unknown = False
            self._active(); self._parent_ok()
            before = os.stat(self._name, dir_fd=self._parent, follow_symlinks=False)
            self._directory_info(before); self._root_identity = _identity(before)
            flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
            self._root = self._open(self._name, flags, self._parent)
            self._root_ok()
            _need(os.listdir(self._root.number) == [], 'New snapshot directory not empty')
            self._checkpoint(self._root.number, 'directory-created'); self._root_ok()
            self._checkpoint(self._parent, 'parent-created-entry'); self._root_ok()
            self._phase = 'writing'
            flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
            self._writer = self._open(LEAF, flags, self._root.number)
            self._file_base = _base(os.fstat(self._writer.number))
            self._root_ok(after_create=True)
            self._file_ok(0, 0o600)
            for _ in range(MAX_WRITE_CALLS):
                self._file_ok(self._written, 0o600)
                self._write_uncertain = True
                count = os.write(self._writer.number, data[self._written:])
                self._active()
                _need(type(count) is int and 0 < count <= len(data) - self._written, 'Invalid write progress')
                self._written += count
                self._file_ok(self._written, 0o600)
                self._write_uncertain = False
                if self._written == len(data): break
            else: raise SnapshotFault('Write-call bound exceeded')
            self._phase = 'sealing'
            self._file_ok(len(data), 0o600)
            os.fchmod(self._writer.number, 0o400)
            self._mode_sealed = True
            self._active(); self._file_ok(len(data), 0o400)
            self._final_identity = _identity(os.fstat(self._writer.number))
            for fd, label in ((self._writer.number, 'sealed-file'),
                              (self._root.number, 'sealed-directory'), (self._parent, 'sealed-parent-entry')):
                self._file_ok(len(data), 0o400, stable=True)
                self._checkpoint(fd, label)
                self._file_ok(len(data), 0o400, stable=True)
            self._phase = 'closing-writer'
            exc = self._close_fd(self._writer)
            if exc is not None: raise exc
            self._writer_closed = True
            self._active(); self._file_ok(len(data), 0o400, stable=True, writer=False)
            self._phase = 'binding-readonly'
            self._reader = FakeImageBinding(self._parent, self._name,
                                           expected_directory=self._root_identity[:2])
            r = self._reader.acquire()
            _need(not r.failed and r.phase == 'held' and r.image_sha256 == self._facts.image.sha256 and
                  r.historical_role == self._facts.historical_role, 'Readonly data verification mismatch')
            self._active(); self._file_ok(len(data), 0o400, stable=True, writer=False)
            self._readback = True
            self._phase = 'held'
            return self.status()
        except BaseException as exc:
            self._failed_operation(exc)
        finally:
            self._busy = False

    def check(self):
        self._enter()
        try:
            _need(self._phase == 'held' and self._reader is not None, 'No held snapshot')
            self._file_ok(self._written, 0o400, stable=True, writer=False)
            r = self._reader.check()
            _need(not r.failed and r.phase == 'held' and r.image_sha256 == self._facts.image.sha256,
                  'Readonly binding failed')
            self._active(); self._file_ok(self._written, 0o400, stable=True, writer=False)
            return self.status()
        except BaseException as exc:
            self._failed_operation(exc)
        finally:
            self._busy = False

    def close(self):
        self._enter(closing=True)
        try:
            if not self._closed:
                interrupted = self._cleanup()
                if interrupted is not None: raise interrupted
            return self.status()
        finally:
            self._busy = False
