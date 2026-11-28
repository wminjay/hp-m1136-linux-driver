# SPDX-License-Identifier: GPL-2.0-or-later
"""Readback and narrow, successful FAKE-trace crosscheck; not authorization.

Does not execute, open devices/files, recover, or grant retries. A consistent
frame/terminal may have failed its checkpoint. Not a general native failure
trace verifier or a certificate about the running image/kernel/printer.
"""
import hashlib
import struct

from .print_native_plan import inspect_native_journal, parse_plan
from .print_transaction import TransactionFault, _require, _integer, _json

PARENT_MAGIC = b'M1136PARENT\x01'
MAX_PARENT = 64*1024
MAX_FRAME = 4096
MAX_FRAMES = 16
FRAME = struct.Struct('>II32s')
KINDS = ('reserved', 'prepared', 'spawn-intent', 'spawn-returned',
         'child-returned', 'receipts', 'end')


def inspect_parent_journal(data):
    result = dict(schema='m1136-offline-parent-v1', records=[], valid_prefix_bytes=0,
                  structurally_complete=False, problem=None, safe_to_retry=False,
                  global_gate_released=False, device_print_verified=False,
                  durability='not-inferable-from-file', authorization='not-established')
    try:
        _require(type(data) is bytes and len(data) <= MAX_PARENT and data.startswith(PARENT_MAGIC),
                 'Missing/bounded parent header required')
        offset = len(PARENT_MAGIC)
        result['valid_prefix_bytes'] = offset
        chain = hashlib.sha256(PARENT_MAGIC).digest()
        next_kind = 0
        terminal = False
        while offset < len(data):
            _require(not terminal and len(result['records']) < MAX_FRAMES and len(data)-offset >= FRAME.size,
                     'Partial/excess/trailing parent frame')
            sequence, size, checksum = FRAME.unpack_from(data, offset)
            _require(sequence == len(result['records']) and 0 < size <= MAX_FRAME, 'Parent frame bounds/sequence')
            end = offset+FRAME.size+size
            _require(end <= len(data), 'Partial parent payload')
            payload = data[offset+FRAME.size:end]
            _require(hashlib.sha256(chain+data[offset:offset+8]+payload).digest() == checksum, 'Parent chain mismatch')
            value = _json(payload, MAX_FRAME)
            _require(type(value) is dict and set(value) == {'kind', 'execution_kind', 'data'} and
                     value['execution_kind'] == 'audited-fake-only' and type(value['data']) is dict,
                     'Unknown parent schema')
            kind = value['kind']
            _require(kind in KINDS, 'Unknown parent operation')
            if kind == 'end':
                _require(next_kind > 0 and value['data'].get('status') in ('unknown', 'fake-normal-observed'),
                         'Invalid parent end')
                if value['data']['status'] == 'fake-normal-observed':
                    _require(next_kind == 6, 'Incomplete positive parent sequence')
                terminal = True
            else:
                _require(kind == KINDS[next_kind] and next_kind < 6, 'Out-of-order parent operation')
                next_kind += 1
            result['records'].append(value)
            offset, chain = end, checksum
            result['valid_prefix_bytes'] = offset
        result['structurally_complete'] = terminal
        if not terminal:
            result['problem'] = 'Missing parent end'
    except (TransactionFault, struct.error, IndexError) as exc:
        result['problem'] = str(exc)
    return result


def verify_fake_success(capsule, native_bytes, stdout, stderr, returncode, *, fault_build):
    """Accept ONLY the pinned fake implementation's full normal path.

    Checks all native operations/edges and evolving host counters against the
    immutable capsule, plus separate process/stdout receipts. Still not image,
    actual execution, storage durability, authorization or paper attestation.
    Any failure remains unknown; no recovery/retry permission is produced.
    """
    _require(type(returncode) is int and returncode == 0 and stderr == b'', 'Process/error receipt failed')
    plan = parse_plan(capsule)
    _require(plan['offline_test'] is True, 'Only offline capsules permitted')
    native = inspect_native_journal(native_bytes)
    _require(native['structurally_complete'] and native['problem'] is None and native['offline_test'] is True and
             native['plan_sha256'] == hashlib.sha256(capsule).hexdigest() and
             native_bytes[8:288] == capsule, 'Wrong/incomplete native receipt')
    size = plan['job_bytes']
    sequence = [(0, 0, 0, size)]
    for op in range(1, 13):
        length = 254 if op in (7, 8) else (1 if op == 12 else 0)
        sequence.extend(((op, 0, 0, length), (op, 1, 0, length)))
    for offset in range(0, size, 65536):
        length = min(65536, size-offset)
        sequence.extend(((13, 0, offset, length), (13, 1, offset, length)))
    for op in range(14, 19):
        sequence.extend(((op, 0, 0, 0), (op, 1, 0, 0)))
    sequence.append((19, 1, 0, size))
    records = native['records']
    _require(len(records) == len(sequence)+1, 'Wrong normal trace length')
    state = dict(native_rc=0, claim_rc=0, release_rc=0, requested_bytes=size,
                 confirmed_bytes=0, bulk_calls=0, last_requested=0, last_raw_count=-1,
                 last_count_known=0, uncertain_delivery=0, context_opened=0, device_opened=0,
                 identity_checked=0, claimed=0, claim_attempted=0, release_attempted=0,
                 release_returned=0, close_returned=0, exit_returned=0, bulk_attempted=0,
                 all_bytes_confirmed=0, digest_checked=1, digest_match=1, audit_failed=0,
                 audit_failed_sequence=0, device_print_verified=False)
    for index, (op, edge, offset, length) in enumerate(sequence):
        if op == 9:
            state['identity_checked'] = 1  # After serial RETURN validation, before next INTENT.
        if edge == 1:
            if op == 1: state['context_opened'] = 1
            elif op == 5: state['device_opened'] = 1
            elif op == 10: state.update(claim_attempted=1, claimed=1)
            elif op == 13:
                state.update(confirmed_bytes=offset+length, bulk_calls=state['bulk_calls']+1,
                             last_requested=length, last_raw_count=length, last_count_known=1,
                             bulk_attempted=1, all_bytes_confirmed=int(offset+length == size))
            elif op == 14: state.update(release_attempted=1, release_returned=1)
            elif op == 15: state['close_returned'] = 1
            elif op == 18: state['exit_returned'] = 1
        has_result = int(edge == 1 and 1 <= op <= 14)
        native_result = {2:2, 7:4, 8:2+2*len(plan['target'].serial), 12:1}.get(op, 0) if has_result else 0
        expected = dict(state, kind='event', operation=op, edge=edge, offset=offset, length=length,
                        has_native_result=has_result, native_result=native_result,
                        has_raw_count=int(op == 13 and edge == 1), raw_count=length if op == 13 and edge == 1 else -1,
                        candidate_result=0 if op == 19 else -1, audit_callbacks=index+1, audit_delivered=index)
        _require(records[index] == expected, 'Normal native snapshot mismatch')
    count = len(sequence)
    final = dict(state, kind='function-returned', operation=-1, edge=-1, offset=0, length=0,
                 has_native_result=0, native_result=0, has_raw_count=0, raw_count=0,
                 candidate_result=0, audit_callbacks=count, audit_delivered=count)
    _require(records[-1] == final, 'Native final snapshot mismatch')
    out = _json(stdout, 64*1024)
    expected_stdout = dict(stage='return-record', transport_called=True, transport_result='ok',
                           confirmed_bytes=size, bulk_calls=state['bulk_calls'], audit_callbacks=count,
                           audit_delivered=count, audit_failed=0, release_returned=1, close_returned=1,
                           exit_returned=1, journal_created=1, journal_failed=0, journal_finished=1,
                           journal_close_uncertain=0, acknowledged_records=count+1, exit_code_candidate=0,
                           safe_to_retry=False, device_print_verified=False, offline_test_build=True,
                           fake_init_calls=1, fake_opens=1, fake_claims=1, fake_releases=1, fake_closes=1,
                           fake_exits=1, fake_live_resources=0)
    _require(type(out) is dict, 'Expected stdout object')
    if fault_build:
        for key in ('test_write_calls', 'test_fsync_calls', 'test_close_calls'):
            _require(key in out, 'Missing fault build counters')
        _integer(out['test_write_calls'], count+2, 64*(count+2))
        _require(type(out['test_fsync_calls']) is int and out['test_fsync_calls'] == 2*count+4 and
                 type(out['test_close_calls']) is int and out['test_close_calls'] == 2, 'Wrong I/O counts')
        out = {k:v for k,v in out.items() if not k.startswith('test_')}
    _require(set(out) == set(expected_stdout), 'Unknown stdout fields')
    for key, value in expected_stdout.items():
        _require(type(out[key]) is type(value) and out[key] == value, 'Stdout/trace disagreement')
    return dict(classification='fake-normal-observed', native_records=len(records), confirmed_bytes=size,
                safe_to_retry=False, device_print_verified=False, running_image_attested=False)
