# SPDX-License-Identifier: GPL-2.0-or-later
"""Parent half of the fixed-page pre-spawn handoff. No launcher or GO.

prepare_first_page is read-only on the fixed registry. The private reservation
step is for a future already-authorized controller, NOT a preflight probe; it
permanently consumes the registry before yielding, even on failure after open.
Single owner, cooperative filesystem, no fd manipulation or cleanup/retry of
unknown calls. No durability, approval or spawn can be inferred from the file.
"""
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import os
import stat
import struct

from .print_first_page_registry import open_first_page_registry
from .print_native_plan import NativeTarget, make_plan
from .print_transaction import VerifiedJob, _require

MANIFEST = '2dc06d8992cace8d331654711c02cd788f7c1f3e416b88f9b10ee21c07492b4d'
JOB = '5fdd2ce82d546594c6ea2332176c30d5fe8803450bb4eb6627211ad3c8428623'
ONCE = 'parent.once'
RECORD = struct.Struct('>8sIIIQQ32s')


@dataclass(frozen=True)
class _Prepared:
    root: int  # borrowed only inside prepare_first_page
    capsule: bytes
    record: bytes


@contextmanager
def prepare_first_page(manifest, job, *, attempt_label, current_address, call_ms, total_ms):
    """Bind fixed bytes to the registry, fresh address and reviewed budgets.

    The integer/label sources must be verified elsewhere. No saved historical
    address default, caller-selected root/digests, or permission boolean.
    """
    fixed = VerifiedJob(manifest, job, MANIFEST, JOB, 2807)
    target = NativeTarget(1, current_address, (1, 3), '000000000QHDAGR6PR1a', call_ms, total_ms)
    _require(call_ms <= total_ms, 'call budget exceeds total')
    with open_first_page_registry() as (root, recheck):
        prepared = _bind(fixed, root, target, attempt_label)
        recheck()
        yield prepared, recheck


def _bind(fixed, root, target, label):
    capsule = make_plan(fixed, root, approval=label, target=target, offline_test=False)
    s = os.fstat(root)
    record = RECORD.pack(b'M1136S1\0', target.address, target.call_ms, target.total_ms,
                         s.st_dev, s.st_ino, hashlib.sha256(capsule).digest())
    return _Prepared(root, capsule, record)


def _identity(s):
    return (s.st_dev, s.st_ino, s.st_mode, s.st_uid, s.st_gid, s.st_size,
            s.st_nlink, s.st_mtime_ns, s.st_ctime_ns)


@contextmanager
def _reserved(prepared, recheck):
    """Private wiring, no installed command. Never use to test the actual root.

    On successful yield the exact file write, file/root fsync and writer close
    have all returned. Existing seal of ANY format blocks even a different ID.
    The caller must call check() at the spawn boundary and again before GO.
    """
    root, record = prepared.root, prepared.record
    recheck()
    flags = os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
    fd = os.open(ONCE, flags, 0o600, dir_fd=root)
    try:
        _require(os.write(fd, record) == len(record), 'incomplete reservation; no retry')
        seal = os.fstat(fd)
        _require(stat.S_ISREG(seal.st_mode) and stat.S_IMODE(seal.st_mode) == 0o600 and
                 seal.st_uid == os.geteuid() and seal.st_nlink == 1 and seal.st_size == RECORD.size,
                 'invalid reservation metadata')
        identity = _identity(seal)
        _require(os.pread(fd, RECORD.size + 1, 0) == record, 'reservation readback')
        os.fsync(fd)
        os.fsync(root)
    finally:
        os.close(fd)  # never retry an uncertain close, never unlink
    active = True

    def check():
        _require(active, 'reservation borrow ended')
        recheck()
        s = os.stat(ONCE, dir_fd=root, follow_symlinks=False)
        _require(_identity(s) == identity, 'reservation changed')

    try:
        check()
        yield check
        check()
    finally:
        active = False
