# SPDX-License-Identifier: GPL-2.0-or-later
"""PRINT approval-byte checks and an OFFLINE rehearsal journal.

No launcher, USB binding, subprocess, service operation or automatic retry.
External digest pins are inputs, NOT obtained from the candidate itself and NOT
user authorization. The old native CLI does not use this module. Before real
integration it must verify its own actual submission buffer and synchronously
record native call boundaries; hashing a pathname in this module is not enough.

Use a stable caller-owned 0700 local directory fd. No hostile same-UID/root,
ACL/mount manipulation, network filesystem or hardware fsync guarantee is
claimed. The append-only hash chain detects corruption, not malicious rewriting.
"""
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import json
import os
import re
import stat
import struct
import threading

from .print_job import PROLOGUE, MAX_PAGES, CODECS
from .print_render import RenderPlan
from .print_zjs import MAX_STREAM, MonoPage

MAX_MANIFEST = 128 * 1024
MAX_RECORD = 4096
MAX_EVENTS = 2048
MAX_JOURNAL = 2 * 1024 * 1024
MAGIC = b'M1136PRINT\x01'
FRAME = struct.Struct('>II32s')
SCHEMA = 'm1136-print-offline-rehearsal-v1'
OPERATIONS = ('initialize', 'enumerate', 'descriptor', 'open', 'identity',
              'claim', 'configuration', 'alt', 'bulk', 'release', 'close', 'exit')
CLEANUP = ('release', 'close', 'exit')
_LIVE = {}


class TransactionFault(ValueError):
    """Do not continue the attempt or infer that no operation occurred."""


def _require(condition, message):
    if not condition:
        raise TransactionFault(message)


def _integer(value, low, high):
    _require(type(value) is int and low <= value <= high, 'Exact bounded integer required')
    return value


def _digest(value):
    _require(type(value) is str and re.fullmatch('[0-9a-f]{64}', value) is not None,
             'Lowercase SHA256 required')
    return value


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def _line(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':'),
                       ensure_ascii=True, allow_nan=False) + '\n').encode('ascii')


def _json(data, maximum):
    _require(type(data) is bytes and 0 < len(data) <= maximum, 'Bounded immutable JSON required')
    def pairs(items):
        result = {}
        for key, value in items:
            _require(key not in result, 'Duplicate JSON key')
            result[key] = value
        return result
    def reject(_):
        raise TransactionFault('Noninteger JSON numbers are not supported')
    try:
        return json.loads(data.decode('utf-8'), object_pairs_hook=pairs,
                          parse_float=reject, parse_constant=reject)
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise TransactionFault('Invalid strict JSON') from exc


@dataclass(frozen=True)
class VerifiedJob:
    """Exact immutable bytes checked against separately supplied review pins.

    Pins bind the entire manifest (including page parameters), not just its
    self-reported job hash. Not a JBIG decoder, asset verifier, or authorization
    capability. Originals/PBMs are NOT opened by this class.
    """
    manifest: bytes
    data: bytes
    manifest_sha256: str
    job_sha256: str
    job_bytes: int

    def __post_init__(self):
        _digest(self.manifest_sha256)
        _digest(self.job_sha256)
        _integer(self.job_bytes, 1, MAX_STREAM)
        _require(type(self.manifest) is bytes and 0 < len(self.manifest) <= MAX_MANIFEST,
                 'Bounded immutable manifest required')
        _require(type(self.data) is bytes and len(self.data) == self.job_bytes,
                 'Exact immutable job bytes required')
        _require(_hash(self.manifest) == self.manifest_sha256, 'Approved manifest digest mismatch')
        _require(_hash(self.data) == self.job_sha256, 'Approved job digest mismatch')
        value = _json(self.manifest, MAX_MANIFEST)
        _require(type(value) is dict and value.get('format') == 'm1136-offline-pgm-job-v1',
                 'Expected offline export manifest')
        _require(value.get('transport_attempted') is False and
                 value.get('device_acceptance_verified') is False, 'Offline export facts required')
        _require(type(value.get('files')) is dict and type(value.get('pages')) is list,
                 'Explicit files and pages required')
        _integer(len(value['pages']), 1, MAX_PAGES)
        _integer(value.get('max_job_bytes'), self.job_bytes, MAX_STREAM)
        job = value['files'].get('offline-only.job')
        _require(type(job) is dict and set(job) == {'bytes', 'sha256'}, 'Exact job entry required')
        _integer(job['bytes'], 1, MAX_STREAM)
        _require(job['bytes'] == self.job_bytes and job['sha256'] == self.job_sha256,
                 'Manifest/job binding mismatch')
        expected_files = {'offline-only.job'}
        for index, page in enumerate(value['pages'], 1):
            source, bitmap = f'page-{index:03d}.input.pgm', f'page-{index:03d}.rendered.pbm'
            expected_files.update((source, bitmap))
            _require(type(page) is dict and page.get('input') == source and page.get('rendered') == bitmap,
                     'Ordered fixed page names required')
            try:
                settings = MonoPage(**page['settings'])
                plan = RenderPlan(**page['render_plan'])
            except (KeyError, TypeError, ValueError) as exc:
                raise TransactionFault('Invalid page parameters') from exc
            width = _integer(page.get('input_width'), 1, 65535)
            height = _integer(page.get('input_height'), 1, 65535)
            _integer(page.get('input_raster_offset'), 1, 65536)
            _integer(page.get('stripe_height'), 1, 65535)
            _integer(page.get('raster_width'), settings.raster_width, settings.raster_width)
            _require(page.get('codec') in CODECS, 'Unsupported codec')
            _digest(page.get('input_pixel_sha256'))
            _digest(page.get('rendered_bitmap_sha256'))
            tw, th = (height, width) if plan.rotation in (90, 270) else (width, height)
            _require(plan.left + tw <= settings.width and plan.top + th <= settings.height,
                     'Source geometry does not fit approved canvas')
        _require(set(value['files']) == expected_files, 'Unexpected or missing artifact entries')
        for entry in value['files'].values():
            _require(type(entry) is dict and set(entry) == {'bytes', 'sha256'}, 'Exact artifact entry required')
            _integer(entry['bytes'], 1, 64 * 1024 * 1024 + 65536)
            _digest(entry['sha256'])
        # Only an envelope sanity check, not arbitrary PJL/JBIG validation.
        end = bytes.fromhex('00000010000000010000000000005a5a')
        _require(self.data.startswith(PROLOGUE + b'JZJZ') and self.data.endswith(end),
                 'Offline job envelope mismatch')


def _private(fd, directory):
    info = os.fstat(fd)
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    _require(kind(info.st_mode) and info.st_uid == os.geteuid() and
             stat.S_IMODE(info.st_mode) == (0o700 if directory else 0o600),
             'Owned private directory/regular file required')
    if not directory:
        _require(info.st_nlink == 1, 'Hard-linked file refused')
    return info


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_uid,
            info.st_nlink, info.st_mtime_ns, info.st_ctime_ns)


def _read_at(directory_fd, name, maximum):
    before = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
    _require(stat.S_ISREG(before.st_mode) and 0 < before.st_size <= maximum,
             'Bounded regular leaf required')
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                 dir_fd=directory_fd)
    try:
        opened = _private(fd, False)
        _require(_identity(before) == _identity(opened), 'File changed during open')
        chunks = []
        remaining = opened.st_size + 1
        while remaining:
            data = os.read(fd, min(65536, remaining))
            if not data:
                break
            chunks.append(data)
            remaining -= len(data)
        data = b''.join(chunks)
        _require(len(data) == opened.st_size and
                 _identity(opened) == _identity(os.fstat(fd)), 'File changed during read')
        return data
    finally:
        os.close(fd)  # No close retry after an uncertain result.


def load_verified_job(directory_fd, *, manifest_sha256, job_sha256, job_bytes):
    """Read exactly two fixed leaves relative to a borrowed private dir fd.

    The returned bytes, not their source path, are verified. Caller must not
    close/reuse the borrowed directory fd concurrently. No document images read.
    """
    _digest(manifest_sha256)
    _digest(job_sha256)
    _integer(job_bytes, 1, MAX_STREAM)
    _private(directory_fd, True)
    manifest = _read_at(directory_fd, 'manifest.json', MAX_MANIFEST)
    _require(_hash(manifest) == manifest_sha256, 'Approved manifest digest mismatch')
    data = _read_at(directory_fd, 'offline-only.job', job_bytes)
    return VerifiedJob(manifest, data, manifest_sha256, job_sha256, job_bytes)


@dataclass
class _Descriptor:
    fd: int
    attempted: bool = False
    closed: bool = False


class AttemptJournal:
    """One-use local OFFLINE model, deliberately not enabled for production.

    One controlling Thread object; no destructor/unlink/resume/reopen. Register
    before create so the owner can explicitly close after any failure. Existence
    permanently consumes an approval id in this stable registry, even if create
    failed later. Changing registry roots or deleting evidence is outside this
    cooperative protocol, not prevented by a cryptographic/global device lock.
    """
    def __init__(self, job, *, approval_id, target_sha256, backend_sha256):
        _require(type(job) is VerifiedJob, 'Verified immutable job required')
        _require(type(approval_id) is str and
                 re.fullmatch('[A-Za-z0-9_-]{1,64}', approval_id) is not None, 'Safe approval id required')
        _digest(target_sha256)
        _digest(backend_sha256)
        self._binding = {'schema': SCHEMA, 'execution_kind': 'offline-model',
                         'approval_sha256': _hash(approval_id.encode('ascii')),
                         'manifest_sha256': job.manifest_sha256, 'job_sha256': job.job_sha256,
                         'job_bytes': job.job_bytes, 'target_sha256': target_sha256,
                         'backend_sha256': backend_sha256}
        self._thread = threading.current_thread()
        self._busy = self._failed = self._closed = self._acquisition_unknown = False
        self._create_attempted = False
        self._descriptors = []
        self._parent = self._file = None
        self._sequence = self._size = self._confirmed = 0
        self._chain = bytes(32)
        self._phase = 'new'
        self._pending = None
        self._rank = -1
        self._stopped = False
        _require(len(_LIVE) < 32, 'Retained journal budget exhausted')
        _LIVE[id(self)] = self

    @property
    def name(self):
        # No caller-selectable attempt filename to bypass approval-id reuse.
        return self._binding['approval_sha256'] + '.journal'

    @contextmanager
    def _guard(self):
        _require(threading.current_thread() is self._thread, 'Wrong controlling Thread object')
        _require(not self._busy, 'Reentrant journal use refused')
        self._busy = True
        try:
            yield
        except BaseException:
            self._failed = True
            raise
        finally:
            self._busy = False

    def _active(self):
        _require(not self._failed and not self._closed, 'Journal permanently stopped')

    def _acquire(self, function, *args, **kwargs):
        self._acquisition_unknown = True
        descriptor = _Descriptor(function(*args, **kwargs))
        self._descriptors.append(descriptor)
        self._acquisition_unknown = False
        return descriptor

    def _write(self, data):
        offset = 0
        for _ in range(64):
            count = os.write(self._file.fd, data[offset:])
            _require(type(count) is int and 0 < count <= len(data) - offset,
                     'Invalid file write progress')
            offset += count
            if offset == len(data):
                return
        raise TransactionFault('File write-call budget exceeded')

    def _append(self, value):
        payload = _line(value)
        _require(len(payload) <= MAX_RECORD and self._sequence < MAX_EVENTS, 'Event bound exceeded')
        prefix = struct.pack('>II', self._sequence, len(payload))
        chain = hashlib.sha256(self._chain + prefix + payload).digest()
        packet = prefix + chain + payload
        _require(self._size + len(packet) <= MAX_JOURNAL, 'Journal bound exceeded')
        self._write(packet)
        os.fsync(self._file.fd)
        os.fsync(self._parent.fd)
        # Advance only after both synchronization calls return. Missing return
        # or interruption poisons the attempt, even if disk bytes look complete.
        self._chain = chain
        self._sequence += 1
        self._size += len(packet)

    def create(self, registry_fd):
        with self._guard():
            self._active()
            _require(not self._create_attempted, 'Create is single-attempt')
            self._create_attempted = True
            _private(registry_fd, True)
            self._parent = self._acquire(os.dup, registry_fd)
            self._file = self._acquire(os.open, self.name,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                0o600, dir_fd=self._parent.fd)
            _private(self._file.fd, False)
            self._write(MAGIC)
            self._size = len(MAGIC)
            self._append({'kind': 'binding', **self._binding})
            self._phase = 'prepared'

    def start(self):
        with self._guard():
            self._active()
            _require(self._phase == 'prepared', 'Startup is single-attempt')
            self._append({'kind': 'startup_intent'})
            self._phase = 'active'

    def begin(self, operation, *, offset=None, length=None):
        with self._guard():
            self._active()
            _require(self._phase == 'active' and self._pending is None, 'No overlapping calls')
            _require(type(operation) is str and operation in OPERATIONS, 'Known model operation required')
            rank = OPERATIONS.index(operation)
            _require(rank > self._rank or rank == self._rank and operation in ('identity', 'bulk'),
                     'Repeated or out-of-order operation')
            _require(self._rank >= 0 or operation == 'initialize', 'Initialize must be first')
            _require(not self._stopped or operation in CLEANUP, 'Only cleanup after a stopped transfer')
            if operation == 'bulk':
                _integer(offset, self._confirmed, self._confirmed)
                _integer(length, 1, min(65536, self._binding['job_bytes'] - offset))
            else:
                _require(offset is None and length is None, 'Unexpected bulk fields')
            self._pending = {'operation': operation, 'offset': offset, 'length': length}
            self._append({'kind': 'call_intent', **self._pending})
            self._rank = rank

    def returned(self, rc, *, count=None):
        """Model normalized rc: zero success; close/exit use None (void return).

        A raw bulk count is trustworthy only for success/timeout (-7) in range.
        Even full-length timeout stops further work; cleanup stays separately
        recordable. Log failure never instructs a caller to skip necessary
        cleanup; a future native integration must manage resources independently.
        """
        with self._guard():
            self._active()
            _require(self._phase == 'active' and self._pending is not None, 'No pending call')
            operation = self._pending['operation']
            if operation in ('close', 'exit'):
                _require(rc is None, 'Void API return is not an error code')
            else:
                _integer(rc, -2**31, 2**31 - 1)
            confirmed = self._confirmed
            stopped = self._stopped or rc not in (0, None)
            if operation == 'bulk':
                if count is not None:
                    _integer(count, -2**31, 2**31 - 1)
                known = rc in (0, -7) and type(count) is int and 0 <= count <= self._pending['length']
                if known:
                    confirmed += count
                stopped = stopped or not known or count != self._pending['length']
            else:
                _require(count is None, 'Unexpected transfer count')
            self._append({'kind': 'call_return', 'operation': operation, 'rc': rc, 'count': count})
            self._confirmed, self._stopped = confirmed, stopped
            self._pending = None

    def finish(self):
        with self._guard():
            self._active()
            _require(self._phase == 'active' and self._pending is None, 'Pending call cannot be finished')
            self._append({'kind': 'end', 'model_confirmed_bytes': self._confirmed,
                          'model_stopped': self._stopped, 'device_print_verified': False})
            self._phase = 'ended'

    def status(self):
        return {'failed': self._failed, 'closed': self._closed, 'phase': self._phase,
                'pending_operation': None if self._pending is None else self._pending['operation'],
                'model_confirmed_bytes': self._confirmed, 'model_stopped': self._stopped,
                'descriptor_acquisition_uncertain': self._acquisition_unknown,
                'uncertain_closes': sum(d.attempted and not d.closed for d in self._descriptors),
                'safe_to_retry': False, 'device_print_verified': False}

    def close(self):
        """Close known local journal fds once; NEVER native/device cleanup."""
        with self._guard():
            errors = []
            for descriptor in reversed(self._descriptors):
                if descriptor.attempted:
                    continue
                descriptor.attempted = True
                try:
                    os.close(descriptor.fd)
                    descriptor.closed = True
                except OSError as exc:
                    errors.append(exc)
            if errors:
                raise errors[0]
            _require(not self._acquisition_unknown and all(d.closed for d in self._descriptors),
                     'Descriptor outcome unknown; no close retry or fd guessing')
            self._closed = True
            _LIVE.pop(id(self), None)


def inspect_journal(data):
    """Offline chain inspection ONLY, not execution, authenticity or fsync proof.

    Always forbids automatic retry, including empty/truncated/valid files. A
    complete terminal record is not semantic validation of a native trace.
    """
    _require(type(data) is bytes and len(data) <= MAX_JOURNAL, 'Bounded immutable journal required')
    result = {'file_consistent': False, 'terminal_record_present': False,
              'verified_frames': 0, 'verified_prefix_bytes': 0,
              'pending_operation': None, 'reason': 'invalid-magic',
              'durability': 'not-inferable-from-file', 'safe_to_retry': False,
              'device_print_verified': False, 'native_outcome': 'not-established'}
    if not data.startswith(MAGIC):
        return result
    offset, sequence, chain = len(MAGIC), 0, bytes(32)
    phase, pending = 'binding', None
    result['verified_prefix_bytes'] = offset
    result['reason'] = 'missing-terminal-record'
    while offset < len(data):
        result['reason'] = 'invalid-or-partial-frame'
        if sequence >= MAX_EVENTS or len(data) - offset < FRAME.size:
            break
        number, length, expected = FRAME.unpack_from(data, offset)
        end = offset + FRAME.size + length
        if number != sequence or not 0 < length <= MAX_RECORD or end > len(data):
            break
        payload = data[offset + FRAME.size:end]
        actual = hashlib.sha256(chain + data[offset:offset + 8] + payload).digest()
        if actual != expected:
            break
        try:
            event = _json(payload, MAX_RECORD)
            _require(type(event) is dict, 'Object event required')
            kind = event.get('kind')
            if phase == 'binding':
                _require(kind == 'binding' and event.get('schema') == SCHEMA and
                         event.get('execution_kind') == 'offline-model', 'Offline binding required')
                phase = 'startup'
            elif phase == 'startup':
                _require(kind == 'startup_intent', 'Startup required')
                phase = 'active'
            elif phase == 'active' and kind == 'call_intent':
                _require(pending is None and event.get('operation') in OPERATIONS, 'Overlapping/unknown call')
                pending = event['operation']
            elif phase == 'active' and kind == 'call_return':
                _require(pending is not None and event.get('operation') == pending, 'Unmatched return')
                pending = None
            elif phase == 'active' and kind == 'end':
                _require(pending is None and event.get('device_print_verified') is False, 'Invalid end')
                phase = 'ended'
            else:
                raise TransactionFault('Unexpected event')
        except (TransactionFault, TypeError):
            break
        sequence += 1
        offset, chain = end, actual
        result.update(verified_frames=sequence, verified_prefix_bytes=offset, pending_operation=pending)
    result['terminal_record_present'] = phase == 'ended'
    if phase == 'ended' and offset == len(data):
        result.update(file_consistent=True, reason='offline-chain-complete')
    elif offset == len(data):
        result['reason'] = 'missing-terminal-record'
    return result
