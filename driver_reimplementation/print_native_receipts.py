# SPDX-License-Identifier: GPL-2.0-or-later
"""Bytes-only checked-core operation/accounting and selected CLI receipt review.

NOT a general native execution verifier, authorization, runtime attestation,
USB/paper proof or recovery policy. Frames, hashes, stdout and caller-reported
process exits are forgeable observations. A complete frame need not have had a
successful checkpoint; END precedes both its own checkpoint and final budget
check. Historical acquisition flags do NOT denote currently live resources.

Profile: unchanged checked core + direct native journal, offline capsule only.
Checks observable order/counters/selected resource obligations, not descriptor
or control payloads, timestamps, cached getters, output-pointer validity, actual
libraries/kernel or unlogged effects. Unknown/truncated data never proves no
activity. No file/device/process/network operations, continuation or retries.
"""
from copy import deepcopy
from dataclasses import dataclass, field
from types import MappingProxyType

from .print_native_plan import inspect_native_journal, parse_plan, MAX_JOURNAL, MAX_EVENTS
from .print_transaction import TransactionFault, _json

PROFILE = 'checked-native-event-accounting-v1'
SOURCE_PINS = MappingProxyType({
    'print_usb_linux.c': '80be108920df95482f4f92496f2bb047a7d4a1fe5a63cefb6a978f92b8c88ea6',
    'print_usb_linux.h': 'c4ffa403e35a6182578ed92bd1d30709e71ced292027992fcb4897fc929dadab',
    'print_usb_journal.c': 'dfb338d01a8242bf48403450072a539c38b543f28349af7a7d7c3f15f6b5c344',
    'print_usb_transaction_main.c': '8603f6b7e9ec08f50b2a5576482a0ffe89428a9b910d9e66596c4a82c521c0a3',
})
OPERATIONS = ('begin', 'init', 'list', 'device-descriptor', 'config-descriptor', 'open',
              'auto-detach-off', 'languages', 'serial', 'driver-active', 'claim',
              'configuration', 'alt', 'bulk', 'release', 'close', 'free-config', 'free-list', 'exit', 'end')
RESULTS = ('ok', 'argument', 'platform', 'version', 'clock', 'deadline', 'stopped', 'identity',
           'descriptor', 'native', 'short_write', 'invalid_count', 'cleanup', 'digest', 'audit', 'audit_required')
MAX_OUTPUT = 64 * 1024


class ReceiptFault(ValueError): pass


def _need(condition, code):
    if not condition: raise ReceiptFault(code)


def _initial(size):
    return dict(native_rc=0, claim_rc=0, release_rc=0, requested_bytes=size, confirmed_bytes=0,
                bulk_calls=0, last_requested=0, last_raw_count=-1, last_count_known=0, uncertain_delivery=0,
                context_opened=0, device_opened=0, identity_checked=0, claimed=0, claim_attempted=0,
                release_attempted=0, release_returned=0, close_returned=0, exit_returned=0,
                bulk_attempted=0, all_bytes_confirmed=0, digest_checked=1, digest_match=1,
                audit_failed=0, audit_failed_sequence=0, device_print_verified=False)


@dataclass(frozen=True, slots=True)
class TraceFacts:
    header_bound: bool
    structurally_complete: bool
    structure_problem: str | None
    accepted_records: int
    rejected_index: int | None
    semantic_problem: str | None
    accounting_complete: bool
    event_records: int
    pending_operation: str | None
    unreturned_forward_intents: tuple[str, ...]
    bulk_return_records: int
    confirmed_bytes_recorded: int | None
    last_count_known_recorded: bool | None
    uncertain_delivery_recorded: bool | None
    historical_acquisitions: tuple[str, ...]
    cleanup_return_records: tuple[str, ...]
    end_candidate: int | None
    function_return_result: int | None
    audit_delivered_in_last_record: int | None


@dataclass(frozen=True, slots=True)
class ProcessFacts:
    stdout_status: str
    selected_receipt_issues: tuple[str, ...]
    transport_called_reported: bool | None
    transport_result_reported: str | None
    journal_finished_reported: bool | None
    journal_failed_reported: bool | None
    journal_close_uncertain_reported: bool | None
    stdout_exit_candidate: int | None
    caller_reported_returncode: int | None
    exit_candidate_matches: bool | None
    stderr_nonempty: bool | None
    unverified_test_counter_fields: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class NativeReceiptAssessment:
    profile: str
    classification: str
    trace: TraceFacts
    process: ProcessFacts
    safe_to_retry: bool = field(default=False, init=False)
    root_released: bool = field(default=False, init=False)
    execution_authorized: bool = field(default=False, init=False)
    no_device_activity_proven: bool = field(default=False, init=False)
    cleanup_completeness_proven: bool = field(default=False, init=False)
    full_native_semantics_verified: bool = field(default=False, init=False)
    running_image_attested: bool = field(default=False, init=False)
    dependency_closure_verified: bool = field(default=False, init=False)
    durability_proven: bool = field(default=False, init=False)
    device_print_verified: bool = field(default=False, init=False)


class _Model:
    def __init__(self, plan):
        self.size = plan['job_bytes']; self.serial_length = 2 + 2 * len(plan['target'].serial)
        self.state = _initial(self.size); self.events = self.accepted = 0
        self.next_op = 1; self.pending = None; self.begun = self.cleaning = False
        self.end = self.final = None; self.identity_eligible = False
        self.stop_results = {4, 5, 6}; self.can_continue = True
        self.possible_cleanup = set(); self.required_cleanup = set(); self.cleaned = set()
        self.last_cleanup = 13; self.returns = {}; self.unreturned = []; self.delivered = None

    def _veto(self):
        if self.pending is not None:
            _need(self.pending[0] < 14, 'missing-cleanup-return')
            self.unreturned.append(OPERATIONS[self.pending[0]])
            self.pending = None; self.stop_results = {4, 5, 6}; self.can_continue = False

    def _return(self, op, rc, raw, length):
        s = self.state
        _need(-(2**31) <= rc and (rc < 2**31 or op == 2), 'native-result-outside-profile')
        self.returns[op] = self.returns.get(op, 0) + 1
        if op <= 13:
            self.can_continue = True
            self.stop_results = {4, 5, 6}
            if op in (7, 8, 12): s['native_rc'] = min(rc, 0)
            elif op == 2:
                if rc < 0: s['native_rc'] = rc
            else: s['native_rc'] = rc
            if op in (1, 2, 4, 5): self.possible_cleanup.add({1:18, 2:17, 4:16, 5:15}[op])
            if op in (1, 5):
                key, clean = ('context_opened', 18) if op == 1 else ('device_opened', 15)
                s[key] = int(rc == 0)
                if rc == 0: self.required_cleanup.add(clean)
            if op == 10:
                s.update(claim_attempted=1, claim_rc=rc, claimed=int(rc == 0))
                if rc == 0: self.required_cleanup.add(14); self.possible_cleanup.add(14)
            if op == 13:
                known = rc in (0, -7) and 0 <= raw <= length
                s.update(bulk_attempted=1, bulk_calls=s['bulk_calls']+1, last_requested=length,
                         last_raw_count=raw, last_count_known=int(known))
                if known: s['confirmed_bytes'] += raw
                else: s['uncertain_delivery'] = 1
                s['all_bytes_confirmed'] = int(s['confirmed_bytes'] == self.size)
                if not known and rc in (0, -7): self.stop_results = {11}
                elif rc != 0: self.stop_results = {9}
                elif raw != length: self.stop_results = {10}
                else:
                    self.stop_results = {0, 4, 5, 6} if s['all_bytes_confirmed'] else {4, 5, 6, 7}
                    self.can_continue = not bool(s['all_bytes_confirmed']); return
                self.can_continue = False; return
            zero = op not in (2, 7, 8, 12)
            if (zero and rc != 0) or (not zero and rc < 0):
                self.stop_results = {9}; self.can_continue = False
            elif op in (2, 3, 7, 8, 11):
                self.stop_results.add(7)
                if op == 2 and rc == 0: self.can_continue = False
                if op == 7 and (rc < 4 or rc > 254 or rc % 2): self.can_continue = False
                if op == 8:
                    self.can_continue = rc == self.serial_length
                    self.identity_eligible = self.can_continue
            elif op == 4: self.stop_results.add(8)
            elif op == 12:
                self.stop_results.add(8)
                self.can_continue = rc == 1
                if self.can_continue: self.stop_results.add(7)
        else:
            self.cleaned.add(op)
            if op == 14:
                s.update(release_attempted=1, release_returned=1, release_rc=rc)
                if rc != 0 and 0 in self.stop_results:
                    self.stop_results.remove(0); self.stop_results.add(12)
            elif op == 15: s['close_returned'] = 1
            elif op == 18: s['exit_returned'] = 1

    def accept(self, r):
        _need(self.final is None, 'record-after-function-return')
        op, edge = r['operation'], r['edge']
        if r['identity_checked'] != self.state['identity_checked']:
            _need(self.identity_eligible and r['identity_checked'] == 1 and self.pending is None,
                  'impossible-identity-transition')
            self.state['identity_checked'] = 1; self.identity_eligible = False
            self.stop_results.discard(7)
        if r['kind'] == 'function-returned':
            value = r['candidate_result']
            if not self.begun:
                _need(self.accepted == 0 and value in (1, 2, 3, 4, 5, 6, 13, 15), 'invalid-prebegin-return')
                pair = (r['digest_checked'], r['digest_match'])
                allowed = {(1, 0)} if value == 13 else ({(1, 1)} if value in (3, 5, 6) else
                          ({(0, 0), (1, 1)} if value == 4 else {(0, 0)}))
                _need(pair in allowed, 'invalid-prebegin-digest-state')
                self.state.update(digest_checked=pair[0], digest_match=pair[1])
            else:
                _need(self.end is not None and value in ({0, 4, 5, 6} if self.end == 0 else {self.end}),
                      'function-return-does-not-follow-end')
            expected = dict(self.state, kind='function-returned', operation=-1, edge=-1, offset=0, length=0,
                            has_native_result=0, native_result=0, has_raw_count=0, raw_count=0,
                            candidate_result=value, audit_callbacks=self.events, audit_delivered=self.events)
            self.final = value
        else:
            _need(self.end is None, 'event-after-end')
            offset = 0; length = 0; has_result = 0; native_result = 0; has_raw = 0; raw = -1; candidate = -1
            if op == 0:
                _need(not self.begun and self.events == 0 and edge == 0, 'invalid-begin')
                self.begun = True; length = self.size
            else:
                _need(self.begun, 'event-before-begin')
                if op == 19:
                    _need(edge == 1, 'invalid-end-edge'); self._veto()
                    _need(not (self.required_cleanup - self.cleaned), 'required-cleanup-missing')
                    candidate = r['candidate_result']
                    _need(candidate in self.stop_results, 'incompatible-end-candidate')
                    self.end = candidate; length = self.size
                elif edge == 0:
                    if op < 14:
                        _need(self.pending is None and not self.cleaning and self.can_continue and op == self.next_op,
                              'forward-operation-order')
                        if op == 9: _need(self.state['identity_checked'] == 1, 'driver-query-before-identity')
                        if op == 3: self.required_cleanup.add(17)
                        if op == 5: self.required_cleanup.add(16)
                        if op == 13:
                            offset = self.state['confirmed_bytes']; length = min(65536, self.size-offset)
                            _need(length > 0, 'bulk-after-complete')
                        else: length = 254 if op in (7, 8) else (1 if op == 12 else 0)
                    else:
                        self._veto(); self.cleaning = True
                        _need(op > self.last_cleanup and op in self.possible_cleanup and
                              not any(n < op for n in self.required_cleanup - self.cleaned), 'cleanup-operation-order')
                        self.last_cleanup = op
                    self.pending = (op, offset, length)
                else:
                    _need(self.pending is not None and self.pending[0] == op, 'return-without-matching-intent')
                    _, offset, length = self.pending
                    has_result = int(op <= 14); native_result = r['native_result'] if has_result else 0
                    has_raw = int(op == 13); raw = r['raw_count'] if has_raw else -1
                    self._return(op, native_result, raw, length)
                    self.pending = None
                    if op <= 13: self.next_op = min(13, op+1)
            expected = dict(self.state, kind='event', operation=op, edge=edge, offset=offset, length=length,
                            has_native_result=has_result, native_result=native_result, has_raw_count=has_raw,
                            raw_count=raw, candidate_result=candidate, audit_callbacks=self.events+1,
                            audit_delivered=self.events)
            self.events += 1
        _need(r == expected, 'event-or-report-snapshot-mismatch')
        self.accepted += 1; self.delivered = r['audit_delivered']


def _trace(capsule, journal, plan):
    parsed = inspect_native_journal(journal)
    bound = parsed['header_valid'] and journal[8:288] == capsule
    problem = None if not parsed['header_valid'] or bound else 'capsule-header-mismatch'
    model = _Model(plan); rejected = None
    if bound:
        for index, event in enumerate(parsed['records']):
            candidate = deepcopy(model)
            try: candidate.accept(event)
            except ReceiptFault as exc: problem = str(exc); rejected = index; break
            model = candidate  # Failed transitions never contaminate accepted-prefix facts.
    s = model.state; has = model.accepted > 0
    facts = TraceFacts(bool(bound), parsed['structurally_complete'], parsed['problem'], model.accepted, rejected, problem,
                       bool(bound and not problem and parsed['structurally_complete'] and model.final is not None),
                       model.events, None if model.pending is None else OPERATIONS[model.pending[0]], tuple(model.unreturned),
                       model.returns.get(13, 0), s['confirmed_bytes'] if has else None,
                       bool(s['last_count_known']) if has else None, bool(s['uncertain_delivery']) if has else None,
                       tuple(k for k in ('context_opened', 'device_opened', 'claimed') if has and s[k]),
                       tuple(OPERATIONS[n] for n in sorted(model.cleaned)), model.end, model.final, model.delivered)
    return facts, model


_STD_BOOLS = ('transport_called', 'safe_to_retry', 'device_print_verified', 'offline_test_build')
_STD_BITS = ('audit_failed', 'release_returned', 'close_returned', 'exit_returned', 'journal_created',
             'journal_failed', 'journal_finished', 'journal_close_uncertain')
_FAKE = {'fake_init_calls':1, 'fake_opens':5, 'fake_claims':10, 'fake_releases':14, 'fake_closes':15, 'fake_exits':18}
_STD_COUNTS = ('confirmed_bytes', 'bulk_calls', 'audit_callbacks', 'audit_delivered', 'acknowledged_records',
               'exit_code_candidate', 'fake_live_resources', *_FAKE)
_TEST_COUNTS = ('test_write_calls', 'test_fsync_calls', 'test_close_calls')
_STD_KEYS = set(_STD_BOOLS + _STD_BITS + _STD_COUNTS + ('stage', 'transport_result'))


def _stdout(data, size):
    out = _json(data, MAX_OUTPUT)
    _need(type(out) is dict and set(out) in (_STD_KEYS, _STD_KEYS | set(_TEST_COUNTS)), 'stdout-schema')
    for k in _STD_BOOLS: _need(type(out[k]) is bool, 'stdout-boolean-type')
    for k in _STD_BITS: _need(type(out[k]) is int and out[k] in (0, 1), 'stdout-bit-type')
    for k in _STD_COUNTS + (_TEST_COUNTS if 'test_write_calls' in out else ()):
        _need(type(out[k]) is int and 0 <= out[k] < 2**32, 'stdout-counter-type')
    _need(out['safe_to_retry'] is False and out['device_print_verified'] is False and out['offline_test_build'] is True,
          'stdout-authority-or-lane')
    _need(type(out['transport_result']) is str and out['transport_result'] in RESULTS, 'stdout-transport-result')
    _need(type(out['stage']) is str and out['stage'] in ('inputs', 'plan', 'manifest', 'job', 'reservation', 'return-record'),
          'stdout-stage')
    _need(out['confirmed_bytes'] <= min(size, out['bulk_calls']*65536) and out['bulk_calls'] <= (size+65535)//65536 and
          out['audit_callbacks'] <= MAX_EVENTS and out['audit_delivered'] <= out['audit_callbacks'], 'stdout-counter-bound')
    _need(out['audit_callbacks'] - out['audit_delivered'] == out['audit_failed'], 'stdout-audit-counts')
    _need(out['acknowledged_records'] == out['audit_delivered'] + out['journal_finished'], 'stdout-journal-counts')
    _need(not out['journal_close_uncertain'] or out['journal_failed'], 'stdout-close-failure-flag')
    _need(not out['audit_failed'] or (out['journal_failed'] and not out['journal_finished']), 'stdout-audit-failure-flag')
    _need(not out['journal_finished'] or (out['journal_created'] and
          out['journal_failed'] == out['journal_close_uncertain']), 'stdout-finished-journal-state')
    _need(all(out[k] <= 1 for k in _FAKE), 'stdout-fake-call-bound')
    _need(out['fake_opens'] <= out['fake_init_calls'] and out['fake_claims'] <= out['fake_opens'] and
          out['fake_releases'] <= out['fake_claims'] and out['fake_closes'] <= out['fake_opens'] and
          out['fake_exits'] <= out['fake_init_calls'], 'stdout-fake-call-prerequisites')
    _need(out['fake_releases'] == out['release_returned'] and out['fake_closes'] == out['close_returned'] and
          out['fake_exits'] == out['exit_returned'], 'stdout-fake-cleanup-flags')
    if out['transport_called']:
        _need(out['stage'] == 'return-record' and out['journal_created'], 'stdout-called-stage')
        _need(out['journal_failed'] or out['journal_finished'], 'stdout-missing-finish')
        _need(out['transport_result'] != 'audit' or out['audit_failed'], 'stdout-audit-result')
        if out['transport_result'] == 'ok':
            _need(out['confirmed_bytes'] == size and out['bulk_calls'] == (size+65535)//65536 and
                  all(out[k] == 1 for k in _FAKE), 'stdout-ok-accounting')
    else:
        _need(out['stage'] != 'return-record' and out['transport_result'] == 'argument', 'stdout-not-called-placeholder')
        if out['stage'] == 'reservation':
            _need(out['journal_failed'] == 1, 'stdout-reservation-without-failure')
        else:
            _need(not any(out[k] for k in ('journal_created', 'journal_failed', 'journal_finished',
                                          'journal_close_uncertain')), 'stdout-journal-before-reservation')
        _need(all(out[k] == 0 for k in ('confirmed_bytes', 'bulk_calls', 'audit_callbacks', 'audit_delivered',
                                       'audit_failed', 'release_returned', 'close_returned', 'exit_returned',
                                       'journal_finished', 'fake_live_resources', *_FAKE)), 'stdout-not-called-counters')
    expected_exit = 3 if out['journal_failed'] else (int(out['transport_result'] != 'ok') if out['transport_called'] else 2)
    _need(out['exit_code_candidate'] == expected_exit, 'stdout-exit-candidate')
    return out


def assess_native_receipts(capsule, journal, *, stdout=None, stderr=None, reported_returncode=None):
    """Assess supplied DATA, not actual execution. No supplied exit is inferred.

    Caller-reported returncode is deliberately separate from stdout candidate,
    END candidate and function-return record. Missing/invalid evidence cannot
    acquire authority. Supports only the offline capsule/CLI receipt lane.
    """
    _need(type(journal) is bytes and len(journal) <= MAX_JOURNAL, 'bounded-immutable-journal-required')
    for data in (stdout, stderr):
        _need(data is None or (type(data) is bytes and len(data) <= MAX_OUTPUT), 'bounded-immutable-output-required')
    _need(reported_returncode is None or (type(reported_returncode) is int and -255 <= reported_returncode <= 255),
          'bounded-reported-returncode-required')
    try: plan = parse_plan(capsule)
    except TransactionFault: raise ReceiptFault('invalid-capsule') from None
    _need(plan['offline_test'], 'offline-data-profile-only')
    trace, model = _trace(capsule, journal, plan)
    out = None; issues = []; status = 'not-supplied'
    if stdout is not None:
        try: out = _stdout(stdout, plan['job_bytes']); status = 'selected-fields-valid'
        except (TransactionFault, ReceiptFault): status = 'invalid'; issues.append('stdout-schema-or-accounting')
    if out is not None and trace.semantic_problem is None:
        if model.accepted and not out['transport_called']: issues.append('native-records-but-stdout-not-called')
        if out['journal_finished'] and not trace.accounting_complete: issues.append('stdout-finished-without-matching-terminal')
        if trace.accounting_complete:
            if out['transport_result'] != RESULTS[model.final]: issues.append('function-result-stdout-disagreement')
            for k in ('confirmed_bytes', 'bulk_calls', 'audit_failed', 'release_returned', 'close_returned', 'exit_returned'):
                if out[k] != model.state[k]: issues.append('terminal-stdout-' + k)
            if out['audit_callbacks'] != model.events or out['audit_delivered'] != model.events:
                issues.append('terminal-stdout-audit-counts')
            for key, operation in _FAKE.items():
                if out[key] != model.returns.get(operation, 0): issues.append('terminal-' + key)
        else:
            if out['audit_callbacks'] < model.events: issues.append('stdout-callbacks-below-prefix')
            if model.delivered is not None and out['audit_delivered'] < model.delivered: issues.append('stdout-acks-below-prefix')
            for k in ('confirmed_bytes', 'bulk_calls', 'release_returned', 'close_returned', 'exit_returned'):
                if out[k] < model.state[k]: issues.append('stdout-below-prefix-' + k)
            for key, operation in _FAKE.items():
                if out[key] < model.returns.get(operation, 0): issues.append('stdout-below-prefix-' + key)
        if out['fake_live_resources']: issues.append('fake-live-resources-reported')
    exit_match = None if out is None or reported_returncode is None else out['exit_code_candidate'] == reported_returncode
    process = ProcessFacts(status, tuple(issues), None if out is None else out['transport_called'],
                           None if out is None else out['transport_result'],
                           None if out is None else bool(out['journal_finished']),
                           None if out is None else bool(out['journal_failed']),
                           None if out is None else bool(out['journal_close_uncertain']),
                           None if out is None else out['exit_code_candidate'], reported_returncode, exit_match,
                           None if stderr is None else bool(stderr),
                           _TEST_COUNTS if out is not None and 'test_write_calls' in out else ())
    if trace.semantic_problem is not None: classification = 'rejected-trace-accounting'
    elif issues: classification = 'receipt-disagreement'
    elif out is not None and out['journal_close_uncertain']: classification = 'reported-close-unknown'
    elif out is not None and out['audit_failed']: classification = 'reported-audit-failure'
    elif out is not None and not out['transport_called']: classification = 'reported-not-called'
    elif out is not None and not out['journal_finished']: classification = 'reported-final-record-incomplete'
    elif exit_match is False: classification = 'reported-exit-differs-from-candidate'
    elif not trace.accounting_complete: classification = 'prefix-only'
    elif out is None or stderr is None or reported_returncode is None: classification = 'native-return-record-only'
    elif stderr: classification = 'stderr-present'
    elif model.final == 0 and reported_returncode == 0: classification = 'selected-normal-receipts-consistent'
    else: classification = 'selected-failure-receipts-consistent'
    return NativeReceiptAssessment(PROFILE, classification, trace, process)
