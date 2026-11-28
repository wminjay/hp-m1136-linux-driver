# SPDX-License-Identifier: GPL-2.0-or-later
"""Canonical native rehearsal capsule + conservative native journal inspection.

No launcher or device/service operation. External capsule pins aren't actual
user authorization. Current C integration CLI has production activation OFF.
A trusted future launcher must verify the executed build, libraries, runtime,
registry provisioning and real approval before enabling any live route.
"""
from dataclasses import dataclass
import hashlib
import os
import stat
import struct

from .print_transaction import VerifiedJob, TransactionFault, _require, _integer, _json

PLAN_SIZE = 280
HEADER_SIZE = 320
MAX_PAYLOAD = 2048
MAX_EVENTS = 2048
MAX_JOURNAL = 2*1024*1024
PLAN_MAGIC = b'M1136P1\0'
JOURNAL_MAGIC = b'M1136J1\0'
FRAME = struct.Struct('>II32s')


@dataclass(frozen=True)
class NativeTarget:
    bus: int
    address: int
    ports: tuple
    serial: str
    call_ms: int
    total_ms: int

    def __post_init__(self):
        _integer(self.bus, 1, 255)
        _integer(self.address, 1, 127)
        _require(type(self.ports) is tuple and 1 <= len(self.ports) <= 7, 'Exact bounded port tuple required')
        for port in self.ports:
            _integer(port, 1, 255)
        _require(type(self.serial) is str and 1 <= len(self.serial) <= 126 and
                 all(32 <= ord(c) <= 126 for c in self.serial), 'Printable ASCII serial required')
        _integer(self.call_ms, 1, 30000)
        _integer(self.total_ms, 1, 300000)


def make_plan(job, registry_fd, *, approval, target, offline_test):
    """Return bytes only; does not create files or execute anything.

    Use a newly prepared bundle, never add to/overwrite historical exports.
    Registry identity binds this capsule to one directory, not to a selectable
    per-attempt output path. Its trusted provisioner must keep it stable.
    """
    _require(type(job) is VerifiedJob and type(target) is NativeTarget, 'Verified job and native target required')
    _require(type(approval) is bytes and len(approval) == 32 and any(approval), 'Nonzero 32-byte approval identifier required')
    _require(type(offline_test) is bool, 'Explicit execution lane required')
    _integer(registry_fd, 0, 2**31-1)
    info = os.fstat(registry_fd)
    _require(stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o700 and
             info.st_uid == os.geteuid() and info.st_nlink > 0, 'Owned 0700 registry required')
    _integer(info.st_dev, 0, 2**64-1)
    _integer(info.st_ino, 1, 2**64-1)
    data = bytearray(PLAN_SIZE)
    data[:8] = PLAN_MAGIC
    data[8] = int(offline_test)
    struct.pack_into('>III', data, 12, job.job_bytes, target.call_ms, target.total_ms)
    data[24:28] = bytes((target.bus, target.address, len(target.ports), len(target.serial)))
    data[28:28+len(target.ports)] = bytes(target.ports)
    data[36:36+len(target.serial)] = target.serial.encode('ascii')
    data[168:200] = approval
    data[200:232] = bytes.fromhex(job.manifest_sha256)
    data[232:264] = bytes.fromhex(job.job_sha256)
    struct.pack_into('>QQ', data, 264, info.st_dev, info.st_ino)
    return bytes(data)


def parse_plan(data):
    """Validate canonical shape, not approval, current root or job contents."""
    _require(type(data) is bytes and len(data) == PLAN_SIZE, 'Exact capsule required')
    _require(data[:8] == PLAN_MAGIC and data[8] in (0, 1) and
             not any(data[9:12] + data[35:36] + data[162:168]), 'Unknown capsule version/flags')
    size, call, total = struct.unpack_from('>III', data, 12)
    _integer(size, 1, 16*1024*1024)
    bus, address, ports, serial = data[24:28]
    _integer(ports, 1, 7)
    _integer(serial, 1, 126)
    _require(not any(data[28+ports:35] + data[36+serial:162]), 'Noncanonical padding')
    try:
        target = NativeTarget(bus, address, tuple(data[28:28+ports]), data[36:36+serial].decode('ascii'), call, total)
    except UnicodeError as exc:
        raise TransactionFault('Non-ASCII serial') from exc
    device, inode = struct.unpack_from('>QQ', data, 264)
    _require(any(data[168:200]) and inode != 0, 'Missing approval/root identity')
    return dict(offline_test=bool(data[8]), job_bytes=size, target=target,
                approval=data[168:200].hex(), manifest_sha256=data[200:232].hex(),
                job_sha256=data[232:264].hex(), registry_dev=device, registry_ino=inode)


# Exact payload key/type checks; intentionally NOT a full native trace verifier.
_BOOLEAN = ('has_native_result', 'has_raw_count', 'last_count_known', 'uncertain_delivery',
            'context_opened', 'device_opened', 'identity_checked', 'claimed', 'claim_attempted',
            'release_attempted', 'release_returned', 'close_returned', 'exit_returned',
            'bulk_attempted', 'all_bytes_confirmed', 'digest_checked', 'digest_match', 'audit_failed')
_UNSIGNED = ('offset', 'length', 'requested_bytes', 'confirmed_bytes', 'bulk_calls', 'last_requested',
             'audit_callbacks', 'audit_delivered', 'audit_failed_sequence')
_SIGNED = ('raw_count', 'native_rc', 'claim_rc', 'release_rc', 'last_raw_count')
_KEYS = set(_BOOLEAN + _UNSIGNED + _SIGNED + ('kind', 'operation', 'edge', 'candidate_result', 'native_result', 'device_print_verified'))


def _event(payload):
    value = _json(payload, MAX_PAYLOAD)
    _require(type(value) is dict and set(value) == _KEYS and value['device_print_verified'] is False,
             'Unknown native event schema')
    _require(value['kind'] in ('event', 'function-returned'), 'Unknown event kind')
    for key in _BOOLEAN:
        _integer(value[key], 0, 1)
    for key in _UNSIGNED:
        _integer(value[key], 0, 2**64-1)
    for key in _SIGNED:
        _integer(value[key], -2**31, 2**31-1)
    _integer(value['native_result'], -2**63, 2**63-1)
    _integer(value['candidate_result'], -1, 15)
    if value['kind'] == 'event':
        _integer(value['operation'], 0, 19)
        _integer(value['edge'], 0, 1)
        _require(value['operation'] == 19 or value['candidate_result'] == -1, 'Unexpected result candidate')
    else:
        _require(value['operation'] == value['edge'] == -1 and value['candidate_result'] >= 0,
                 'Invalid function-returned snapshot')
    return value


def inspect_native_journal(data):
    """Bounded structural readback of supplied bytes; never opens a device/file.

    A fully written 'function-returned' frame may have failed its fsync. Output
    never grants a retry, authenticates an approval, attests persistence, proves
    paper output, or claims complete native trace/state-machine validation.
    """
    result = dict(format='m1136-native-journal-v1', structurally_complete=False, header_valid=False,
                  records=[], valid_prefix_bytes=0, problem=None, safe_to_retry=False,
                  device_print_verified=False, durability='not-inferable-from-file',
                  native_outcome='not-established', authorization='not-established')
    try:
        _require(type(data) is bytes and len(data) <= MAX_JOURNAL, 'Bounded immutable journal required')
        _require(len(data) >= HEADER_SIZE and data[:8] == JOURNAL_MAGIC, 'Missing/partial native header')
        plan = parse_plan(data[8:288])
        chain = hashlib.sha256(data[:288]).digest()
        _require(chain == data[288:320], 'Header digest mismatch')
        result.update(header_valid=True, valid_prefix_bytes=HEADER_SIZE, offline_test=plan['offline_test'],
                      plan_sha256=hashlib.sha256(data[8:288]).hexdigest(), approval=plan['approval'])
        offset = HEADER_SIZE
        terminal = False
        while offset < len(data):
            _require(not terminal, 'Bytes after function-returned snapshot')
            _require(len(result['records']) < MAX_EVENTS and len(data)-offset >= FRAME.size, 'Partial/excess frame header')
            sequence, size, digest = FRAME.unpack_from(data, offset)
            _require(sequence == len(result['records']) and 0 < size <= MAX_PAYLOAD, 'Invalid frame bounds/sequence')
            end = offset + FRAME.size + size
            _require(end <= len(data), 'Partial frame payload')
            payload = data[offset+FRAME.size:end]
            _require(hashlib.sha256(chain + data[offset:offset+8] + payload).digest() == digest, 'Frame digest mismatch')
            event = _event(payload)
            result['records'].append(event)
            terminal = event['kind'] == 'function-returned'
            offset, chain = end, digest
            result['valid_prefix_bytes'] = offset
        result['structurally_complete'] = terminal
        if not terminal:
            result['problem'] = 'No function-returned snapshot'
    except (TransactionFault, struct.error) as exc:
        result['problem'] = str(exc)
    return result
