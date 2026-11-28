# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only, retained descriptor binding for previously reviewed fake DATA.

No launch/exec/library loading, filesystem writes, chmod, snapshots or device
API. Only the fixed non-executable leaf 'backend.data' is read. A caller-owned
0700 directory fd anchors a named 0700 child with externally supplied dev/ino.
That anchor is BORROWED: the caller must keep it open, unchanged and private.
We do not authenticate its pathname, provision a trusted root or authorize work.

Cooperative filesystem/OS and one controlling thread are required. Malicious
same-UID/root writers, fd reuse, ACL/mount changes and arbitrary async exceptions
are outside guarantees. Pre-stat plus no-follow is not an atomic regular-file
open sandbox. Checks are observations, not protection against later mutation.

Any failed operation poisons this instance. Known owned fds are closed once on
operation failure or explicit close; uncertain acquisition is never guessed,
and uncertain close never retried. No destructor/context-manager/fileno API.
Use a dedicated process for unknown acquisition; no arbitrary Python exception
window or hard I/O deadline guarantee is made. Retaining a DATA fd is NOT Linux
fd-exec binding or running-image/dependency attestation.
"""
from dataclasses import dataclass, field
import fcntl
import os
import re
import stat
import threading

from .print_linux_image import MAX_IMAGE, inspect_pinned_fake

LEAF = 'backend.data'
MAX_READ_CALLS = 64


class BindingFault(ValueError):
    """Binding failed/stopped; does not authorize reopening, repair or execution."""


def _need(condition, message):
    if not condition:
        raise BindingFault(message)


def _identity(s):
    return (s.st_dev, s.st_ino, s.st_mode, s.st_uid, s.st_gid, s.st_nlink,
            s.st_size, s.st_mtime_ns, s.st_ctime_ns)


def _anchor_identity(s):
    return (s.st_dev, s.st_ino, s.st_mode, s.st_uid, s.st_gid)


@dataclass
class _Slot:
    number: int | None = None
    close_attempted: bool = False


@dataclass(frozen=True, slots=True)
class BindingStatus:
    phase: str
    failed: bool
    checks_completed: int
    known_fds_not_close_attempted: int
    acquisition_unknown: bool
    close_uncertain: bool
    historical_role: str | None
    image_sha256: str | None
    execution_authorized: bool = field(default=False, init=False)
    executable_fd_bound: bool = field(default=False, init=False)
    running_image_attested: bool = field(default=False, init=False)
    dependency_closure_verified: bool = field(default=False, init=False)


class FakeImageBinding:
    """One acquisition; explicit checks; owner-thread cleanup even after poison.

    acquire/check return diagnostic snapshots, not transferable capabilities.
    status() performs no I/O and may observe transitional state; it is not an
    atomic cross-thread receipt. Reentrant/foreign control calls poison but do
    not close descriptors underneath an active owner. The owner must close
    after such misuse if it was idle. All inherited fd lifetime assumptions
    remain the caller's responsibility. No public fd access/transfer API.
    """
    def __init__(self, parent_fd, directory_name, *, expected_directory):
        _need(type(parent_fd) is int and parent_fd >= 0, 'Borrowed directory fd required')
        _need(type(directory_name) is str and
              re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}', directory_name) is not None,
              'Single bounded directory component required')
        _need(type(expected_directory) is tuple and len(expected_directory) == 2 and
              all(type(n) is int and 0 <= n < 2**64 for n in expected_directory) and
              expected_directory[1] > 0, 'Expected directory dev/inode required')
        self._parent = parent_fd
        self._name = directory_name
        self._expected = expected_directory
        self._owner = threading.current_thread()
        self._busy = self._failed = self._attempted = self._closed = False
        self._acquisition_unknown = self._close_uncertain = False
        self._phase = 'new'
        self._checks = 0
        self._slots = []
        self._directory = self._image = None
        self._parent_identity = self._directory_identity = self._image_identity = None
        self._facts = None

    def status(self):
        phase = 'poisoned' if self._failed and not self._closed else self._phase
        return BindingStatus(phase, self._failed, self._checks,
                             sum(s.number is not None and not s.close_attempted for s in self._slots),
                             self._acquisition_unknown, self._close_uncertain,
                             None if self._facts is None else self._facts.historical_role,
                             None if self._facts is None else self._facts.image.sha256)

    def _enter(self, *, closing=False):
        if threading.current_thread() is not self._owner or self._busy:
            self._failed = True
            raise BindingFault('Owner thread and non-reentrant operation required')
        if not closing and (self._failed or self._closed):
            self._failed = True
            raise BindingFault('Binding permanently stopped')
        self._busy = True

    def _active(self):
        _need(not self._failed and not self._closed, 'Binding permanently stopped')

    @staticmethod
    def _directory_info(s):
        _need(stat.S_ISDIR(s.st_mode) and stat.S_IMODE(s.st_mode) == 0o700 and
              s.st_uid == os.geteuid() and s.st_nlink > 0, 'Owned 0700 directory required')

    @staticmethod
    def _file_info(s):
        _need(stat.S_ISREG(s.st_mode) and stat.S_IMODE(s.st_mode) in (0o400, 0o600) and
              s.st_uid == os.geteuid() and s.st_nlink == 1 and 52 <= s.st_size <= MAX_IMAGE,
              'Owned bounded non-executable single-link data file required')

    @staticmethod
    def _fd_flags(fd):
        flags = fcntl.fcntl(fd, fcntl.F_GETFL)
        _need(flags & os.O_ACCMODE == os.O_RDONLY and not flags &
              (os.O_APPEND | getattr(os, 'O_PATH', 0)), 'Readonly data descriptor required')
        _need(fcntl.fcntl(fd, fcntl.F_GETFD) & fcntl.FD_CLOEXEC, 'Close-on-exec descriptor required')

    def _parent_ok(self):
        self._active()
        s = os.fstat(self._parent)
        self._directory_info(s)
        self._fd_flags(self._parent)
        if self._parent_identity is None:
            self._parent_identity = _anchor_identity(s)
        _need(_anchor_identity(s) == self._parent_identity, 'Borrowed anchor changed')
        self._active()

    def _root_ok(self):
        self._parent_ok()
        a = os.fstat(self._directory.number)
        b = os.stat(self._name, dir_fd=self._parent, follow_symlinks=False)
        for s in (a, b):
            self._directory_info(s)
            _need((s.st_dev, s.st_ino) == self._expected and
                  _identity(s) == self._directory_identity, 'Named directory binding changed')
        self._fd_flags(self._directory.number)
        self._active()

    def _file_ok(self):
        self._root_ok()
        a = os.fstat(self._image.number)
        b = os.stat(LEAF, dir_fd=self._directory.number, follow_symlinks=False)
        for s in (a, b):
            self._file_info(s)
            _need(_identity(s) == self._image_identity, 'Data name/descriptor identity changed')
        self._fd_flags(self._image.number)
        self._active()

    def _open(self, name, flags, parent):
        self._active()
        slot = _Slot()
        self._slots.append(slot)
        self._acquisition_unknown = True
        slot.number = os.open(name, flags, dir_fd=parent)
        self._acquisition_unknown = False
        self._active()
        return slot

    def _read(self):
        self._file_ok()
        size = self._image_identity[6]
        chunks = []; offset = 0
        for _ in range(MAX_READ_CALLS):
            self._active()
            requested = min(65536, size + 1 - offset)
            block = os.pread(self._image.number, requested, offset)
            self._active()
            _need(type(block) is bytes and len(block) <= requested, 'Invalid pread result')
            if not block:
                _need(offset == size, 'Short data file')
                self._file_ok()
                return b''.join(chunks)
            offset += len(block)
            _need(offset <= size, 'Data file grew during read')
            chunks.append(block)
        raise BindingFault('Read-call bound exceeded')

    def _close_known(self):
        # Cleanup deliberately does not depend on _active() or metadata health.
        interruption = None
        self._phase = 'closing'
        for slot in reversed(self._slots):
            if slot.number is None or slot.close_attempted:
                continue
            prior_uncertainty = self._close_uncertain
            self._close_uncertain = True  # clear this call's uncertainty only on observed return
            slot.close_attempted = True
            try:
                os.close(slot.number)
            except BaseException as exc:
                self._close_uncertain = self._failed = True
                if interruption is None and isinstance(exc, (KeyboardInterrupt, SystemExit)):
                    interruption = exc
            else:
                self._close_uncertain = prior_uncertainty
        self._closed = True
        self._phase = 'closed'
        return interruption

    def _operation(self, acquiring):
        self._enter()
        try:
            if acquiring:
                _need(not self._attempted, 'Acquisition already consumed')
                self._attempted = True
                self._phase = 'acquiring'
                self._parent_ok()
                before = os.stat(self._name, dir_fd=self._parent, follow_symlinks=False)
                self._directory_info(before)
                _need((before.st_dev, before.st_ino) == self._expected, 'Directory pin mismatch')
                self._directory_identity = _identity(before)
                flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
                self._directory = self._open(self._name, flags | os.O_DIRECTORY, self._parent)
                self._root_ok()
                before = os.stat(LEAF, dir_fd=self._directory.number, follow_symlinks=False)
                self._file_info(before)
                self._image_identity = _identity(before)
                self._image = self._open(LEAF, flags, self._directory.number)
            else:
                _need(self._phase == 'held', 'No retained data image')
            data = self._read()
            facts = inspect_pinned_fake(data)
            self._file_ok()
            if self._facts is not None:
                _need(facts == self._facts, 'Reviewed data changed')
            self._active()
            self._facts = facts
            self._checks += 1
            self._phase = 'held'
            return self.status()
        except BaseException as exc:
            self._failed = True
            interruption = self._close_known()
            if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise
            if interruption is not None:
                raise interruption
            # Do not echo paths/content/OS exception messages into diagnostics.
            raise BindingFault('Data binding failed; no reopen or execution authority') from None
        finally:
            self._busy = False

    def acquire(self):
        return self._operation(True)

    def check(self):
        return self._operation(False)

    def close(self):
        self._enter(closing=True)
        try:
            if not self._closed:
                interruption = self._close_known()
                if interruption is not None:
                    raise interruption
            return self.status()  # repeated close is a no-I/O diagnostic, never an OS retry
        finally:
            self._busy = False
