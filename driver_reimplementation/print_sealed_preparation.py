# SPDX-License-Identifier: GPL-2.0-or-later
"""One root-local, permanently sealed fake DATA preparation; NEVER a launcher.

A borrowed owned 0700 readonly/CLOEXEC root must remain stable/private/open.
O_EXCL parent.once consumes that cooperative root across IDs/names, even after
success, empty/partial writes or unknown returns. Same leaf as the old Mac
parent: existence blocks both, but this is a DIFFERENT intent-only format.
Observe seal file/root fsync returns BEFORE calling PrivateFakeSnapshot. Close
all known owned resources without deleting anything. No resume, handoff or
execution. The seal is NOT an outcome journal or genuine approval. Byte parsing
cannot establish fsync/close/prepare returns. Another root or direct use of
lower-level components is NOT prevented; no trusted fixed-root provider/OS lock.

Trust cooperative OS/filesystem/single owner thread, stable descriptors and
internal state. No hostile same-UID/root/ACL/mount/inode/fd reuse protection,
async-exception-window guarantee, hard IO deadline or power-loss proof.
"""
from dataclasses import dataclass, field
import fcntl
import hashlib
import json
import os
import re
import stat
import struct
import threading

from .print_image_snapshot import PrivateFakeSnapshot, SnapshotStatus

SEAL = 'parent.once'
MAGIC = b'M1136PREP\x01'
MAX_SEAL = 1024
MAX_IO_CALLS = 64


class PreparationFault(ValueError):
    """Stop permanently; preserve all entries. No retry authority."""


def _need(ok, message='Sealed preparation stopped'):
    if not ok: raise PreparationFault(message)


def _arguments(root, attempt, directory):
    _need(type(root) is tuple and len(root) == 2 and
          all(type(n) is int and 0 <= n < 2**64 for n in root) and root[1] > 0, 'Root identity required')
    _need(type(attempt) is str and re.fullmatch('[0-9a-f]{64}', attempt) is not None, 'Bounded attempt label required')
    _need(type(directory) is str and directory != SEAL and
          re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.-]{0,63}', directory) is not None, 'New child name required')


def _wire(root, attempt, directory):
    payload = json.dumps(dict(format='m1136-fake-preparation-intent-v1', root=list(root),
                              attempt_id=attempt, directory=directory, scope='fake-data-only'),
                         sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')
    prefix = MAGIC + struct.pack('>I', len(payload)) + payload
    return prefix + hashlib.sha256(prefix).digest()


@dataclass(frozen=True, slots=True)
class SealFacts:
    root: tuple[int, int]
    attempt_id: str
    directory: str
    reservation_acknowledged: bool = field(default=False, init=False)
    snapshot_observed: bool = field(default=False, init=False)
    safe_to_retry: bool = field(default=False, init=False)
    execution_authorized: bool = field(default=False, init=False)


def inspect_preparation_seal(data):
    """Bounded bytes-only canonical intent inspection; NOT evidence of outcome."""
    _need(type(data) is bytes and len(MAGIC) + 36 <= len(data) <= MAX_SEAL, 'Invalid preparation intent')
    _need(data.startswith(MAGIC), 'Invalid preparation intent')
    size = struct.unpack_from('>I', data, len(MAGIC))[0]
    _need(len(data) == len(MAGIC) + 4 + size + 32 and
          hashlib.sha256(data[:-32]).digest() == data[-32:], 'Invalid preparation intent')
    try:
        record = json.loads(data[len(MAGIC) + 4:-32])
        _need(type(record) is dict and set(record) == {'format', 'scope', 'root', 'attempt_id', 'directory'})
        _need(record['format'] == 'm1136-fake-preparation-intent-v1' and record['scope'] == 'fake-data-only')
        _need(type(record['root']) is list)
        root = tuple(record['root']); _arguments(root, record['attempt_id'], record['directory'])
        _need(data == _wire(root, record['attempt_id'], record['directory']))
        return SealFacts(root, record['attempt_id'], record['directory'])
    except (ValueError, TypeError, KeyError, RecursionError):
        raise PreparationFault('Invalid preparation intent') from None


def _identity(s):
    return (s.st_dev, s.st_ino, s.st_mode, s.st_uid, s.st_gid, s.st_nlink,
            s.st_size, s.st_mtime_ns, s.st_ctime_ns)


@dataclass(frozen=True, slots=True)
class PreparationStatus:
    phase: str
    failed: bool
    run_attempted: bool
    exclusive_open_returned: bool
    acquisition_unknown: bool
    accepted_seal_bytes: int
    write_uncertain: bool
    checkpoint_returns: tuple[str, ...]
    pending_checkpoint: str | None
    reservation_acknowledged: bool
    snapshot_call_started: bool
    snapshot_prepare_returned: bool
    snapshot_close_returned: bool
    snapshot_close_unknown: bool
    seal_close_returned: bool
    close_uncertain: bool
    known_fds_not_close_attempted: int
    preparation_completed: bool
    snapshot: SnapshotStatus | None
    safe_to_retry: bool = field(default=False, init=False)
    root_released: bool = field(default=False, init=False)
    execution_authorized: bool = field(default=False, init=False)
    executable_fd_bound: bool = field(default=False, init=False)
    running_image_attested: bool = field(default=False, init=False)
    dependency_closure_verified: bool = field(default=False, init=False)
    power_loss_durability_proven: bool = field(default=False, init=False)


class SealedFakePreparation:
    """One run, closes resources before return; explicit close also available.

    No public fd/child handoff, continuation, context manager or destructor.
    run may return a failed status for a final ordinary seal-close error: callers
    MUST inspect it. Earlier failures raise sanitized PreparationFault after
    cleanup; interrupts propagate after the other known cleanup attempts.
    Foreign/nested control poisons but never closes underneath an active owner.
    """
    def __init__(self, root_fd, *, expected_root, attempt_id, directory_name):
        _need(type(root_fd) is int and root_fd >= 0, 'Borrowed root fd required')
        _arguments(expected_root, attempt_id, directory_name)
        self._root, self._expected = root_fd, expected_root
        self._name = directory_name
        self._payload = _wire(expected_root, attempt_id, directory_name)
        self._owner = threading.current_thread()
        self._busy = self._failed = self._closed = self._attempted = False
        self._opened = self._open_unknown = self._write_unknown = False
        self._ack = self._started = self._prepared = False
        self._child_close_attempted = self._child_close_returned = self._child_close_unknown = False
        self._seal_close_attempted = self._seal_close_returned = self._close_unknown = False
        self._fd = self._child = self._root_identity = self._file_base = self._sealed_identity = None
        self._phase = 'new'; self._written = 0; self._checkpoints = []; self._pending = None

    def status(self):
        child = None if self._child is None else self._child.status()
        failed = self._failed or (child is not None and child.failed)
        return PreparationStatus(
            'poisoned' if failed and not self._closed else self._phase, failed, self._attempted,
            self._opened, self._open_unknown or (child is not None and child.acquisition_unknown),
            self._written, self._write_unknown, tuple(self._checkpoints), self._pending, self._ack,
            self._started, self._prepared, self._child_close_returned, self._child_close_unknown,
            self._seal_close_returned, self._close_unknown or self._child_close_unknown or
            (child is not None and child.close_uncertain),
            int(self._fd is not None and not self._seal_close_attempted) +
            (0 if child is None else child.known_fds_not_close_attempted),
            self._closed and not failed and self._ack and self._prepared and
            self._child_close_returned and self._seal_close_returned, child)

    def _enter(self, closing=False):
        if self._busy or threading.current_thread() is not self._owner:
            self._failed = True
            raise PreparationFault('Owner-thread non-reentrant control required')
        if not closing and (self._failed or self._closed):
            self._failed = True
            raise PreparationFault('Preparation permanently stopped')
        self._busy = True

    def _active(self):
        _need(not self._failed and not self._closed)

    def _root_ok(self):
        self._active()
        s = os.fstat(self._root)
        _need(stat.S_ISDIR(s.st_mode) and stat.S_IMODE(s.st_mode) == 0o700 and
              s.st_uid == os.geteuid() and s.st_nlink > 0 and (s.st_dev, s.st_ino) == self._expected)
        flags = fcntl.fcntl(self._root, fcntl.F_GETFL)
        _need(flags & os.O_ACCMODE == os.O_RDONLY and not flags & (os.O_APPEND | getattr(os, 'O_PATH', 0)))
        _need(fcntl.fcntl(self._root, fcntl.F_GETFD) & fcntl.FD_CLOEXEC)
        identity = _identity(s)[:5]
        if self._root_identity is None: self._root_identity = identity
        _need(identity == self._root_identity)
        self._active()

    def _file_ok(self, size, stable=False):
        self._root_ok()
        a = os.fstat(self._fd); b = os.stat(SEAL, dir_fd=self._root, follow_symlinks=False)
        for s in (a, b):
            _need(stat.S_ISREG(s.st_mode) and stat.S_IMODE(s.st_mode) == 0o600 and
                  s.st_uid == os.geteuid() and s.st_nlink == 1 and s.st_size == size)
            _need(_identity(s)[:6] == self._file_base)
            if stable: _need(_identity(s) == self._sealed_identity)
        _need(_identity(a) == _identity(b))
        flags = fcntl.fcntl(self._fd, fcntl.F_GETFL)
        _need(flags & os.O_ACCMODE == os.O_RDWR and flags & os.O_APPEND and not flags & getattr(os, 'O_PATH', 0))
        _need(fcntl.fcntl(self._fd, fcntl.F_GETFD) & fcntl.FD_CLOEXEC)
        self._active()

    def _verify_seal(self):
        self._file_ok(len(self._payload), stable=True)
        content = bytearray()
        for _ in range(MAX_IO_CALLS):
            self._active()
            part = os.pread(self._fd, len(self._payload) + 1 - len(content), len(content))
            _need(type(part) is bytes and len(part) <= len(self._payload) + 1 - len(content))
            if not part: break
            content.extend(part); _need(len(content) <= len(self._payload))
        else: raise PreparationFault('Seal read bound exceeded')
        _need(content == self._payload)
        self._file_ok(len(self._payload), stable=True)

    def _reserve(self):
        self._root_ok(); self._phase = 'reserving'
        self._open_unknown = True
        self._fd = os.open(SEAL, os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_EXCL |
                           os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, 0o600, dir_fd=self._root)
        self._opened = True; self._open_unknown = False
        self._active(); self._file_base = _identity(os.fstat(self._fd))[:6]
        self._phase = 'writing-seal'
        for _ in range(MAX_IO_CALLS):
            self._file_ok(self._written)
            self._write_unknown = True
            count = os.write(self._fd, self._payload[self._written:])
            self._active()
            _need(type(count) is int and 0 < count <= len(self._payload) - self._written)
            self._written += count; self._file_ok(self._written); self._write_unknown = False
            if self._written == len(self._payload): break
        else: raise PreparationFault('Seal write bound exceeded')
        self._sealed_identity = _identity(os.fstat(self._fd))
        self._phase = 'syncing-seal'
        for fd, label in ((self._fd, 'seal-file'), (self._root, 'seal-root')):
            self._verify_seal(); self._pending = label
            os.fsync(fd)
            self._checkpoints.append(label); self._pending = None
            self._verify_seal()
        self._active(); self._ack = True

    def _close_child(self):
        if self._child is None or self._child_close_attempted: return None
        self._child_close_attempted = self._child_close_unknown = True
        try:
            result = self._child.close()
            _need(type(result) is SnapshotStatus and result.phase == 'closed')
            self._child_close_returned = True; self._child_close_unknown = False
            if result.failed or result.close_uncertain or result.acquisition_unknown: self._failed = True
        except BaseException as exc:
            self._failed = True
            return exc
        return None

    def _cleanup(self):
        self._phase = 'closing'
        exc = self._close_child()
        interrupt = exc if isinstance(exc, (KeyboardInterrupt, SystemExit)) else None
        if self._fd is not None and not self._seal_close_attempted:
            self._seal_close_attempted = self._close_unknown = True
            try:
                os.close(self._fd)
                self._seal_close_returned = True; self._close_unknown = False
            except BaseException as exc:
                self._failed = True
                if interrupt is None and isinstance(exc, (KeyboardInterrupt, SystemExit)): interrupt = exc
        self._closed = True; self._phase = 'closed'
        return interrupt

    def run(self, data):
        self._enter()
        try:
            _need(not self._attempted); self._attempted = True
            self._reserve()
            self._verify_seal(); self._active()
            self._child = PrivateFakeSnapshot(self._root, self._name)
            self._active(); self._phase = 'preparing'; self._started = True
            result = self._child.prepare(data)
            self._prepared = True
            _need(type(result) is SnapshotStatus and result.verified_and_held and not result.failed)
            self._verify_seal()
            self._phase = 'closing-snapshot'
            exc = self._close_child()
            if exc is not None: raise exc
            self._active(); self._verify_seal()
            interrupt = self._cleanup()
            if interrupt is not None: raise interrupt
            return self.status()
        except BaseException as exc:
            self._failed = True
            interrupt = self._cleanup()
            if isinstance(exc, (KeyboardInterrupt, SystemExit)): raise
            if interrupt is not None: raise interrupt
            raise PreparationFault('Preparation stopped; preserve root and entries, no retry or execution authority') from None
        finally:
            self._busy = False

    def close(self):
        self._enter(closing=True)
        try:
            if not self._closed:
                interrupt = self._cleanup()
                if interrupt is not None: raise interrupt
            return self.status()
        finally:
            self._busy = False
