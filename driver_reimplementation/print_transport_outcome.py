# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only interpretation of the non-fake *normal-return* receipt shape.

The production CLI currently refuses before reaching its receipt writer.
This is a parser for future records, not a caller, authorizer, root release or
paper verdict. A plan's lane byte, a journal and stdout can all be fabricated.
The process return code must come separately from the parent that waited for the
known child; callers of this DATA API can supply synthetic values for testing.
"""
from dataclasses import dataclass, field

from .print_native_plan import MAX_JOURNAL, parse_plan
from .print_native_receipts import MAX_OUTPUT, ReceiptFault, TraceFacts, _trace
from .print_transaction import TransactionFault, _json


@dataclass(frozen=True, slots=True)
class HostOutcome:
    classification: str
    trace: TraceFacts
    stdout_profile: str
    supplied_parent_wait: int | None
    stderr_nonempty: bool | None
    paper_verified: bool = field(default=False, init=False)
    retry_allowed: bool = field(default=False, init=False)
    restore_allowed: bool = field(default=False, init=False)
    execution_authorized: bool = field(default=False, init=False)


def _normal_stdout(data, size, events):
    if data is None:
        return 'missing'
    try:
        report = _json(data, MAX_OUTPUT)
    except TransactionFault:
        return 'invalid'
    # Match only the unextended non-fake shape in print_usb_transaction_main.c.
    # An intact function-return frame is NOT a receipt that its fsync or journal
    # close returned. Independently require the matching CLI claims as well.
    expected = dict(stage='return-record', transport_called=True, transport_result='ok',
                    confirmed_bytes=size, bulk_calls=(size+65535)//65536,
                    audit_callbacks=events, audit_delivered=events, acknowledged_records=events+1,
                    audit_failed=0, release_returned=1, close_returned=1, exit_returned=1,
                    journal_created=1, journal_failed=0, journal_finished=1, journal_close_uncertain=0,
                    exit_code_candidate=0, safe_to_retry=False, device_print_verified=False)
    if type(report) is not dict or set(report) != set(expected):
        return 'unexpected-schema'
    if not all(type(report[key]) is type(value) for key,value in expected.items()):
        return 'unexpected-types'
    if report['journal_close_uncertain'] == 1:
        return 'close-uncertainty-reported'
    return 'matching-normal-claims' if report == expected else 'not-matching-normal-claims'


def assess_transport_outcome(capsule, journal, *, stdout=None, stderr=None, parent_wait=None):
    """Separate an accepted trace prefix, claimed return, supplied wait and paper.

    Failures and incomplete/unrecognized reports intentionally do not qualify
    as normal delivery. No inference of non-delivery, complete device cleanup,
    durable storage, a retry opportunity or permission to restart clients.
    """
    if type(journal) is not bytes or len(journal)>MAX_JOURNAL or any(
            b is not None and (type(b) is not bytes or len(b)>MAX_OUTPUT) for b in (stdout,stderr)):
        raise ReceiptFault('bounded receipt bytes required')
    if parent_wait is not None and (type(parent_wait) is not int or not -255<=parent_wait<=255):
        raise ReceiptFault('invalid parent wait value')
    try:
        plan=parse_plan(capsule)
    except TransactionFault:
        raise ReceiptFault('invalid capsule') from None
    if plan['offline_test']:
        raise ReceiptFault('fake lane not accepted by transport outcome reader')
    size=plan['job_bytes']
    trace,model=_trace(capsule,journal,plan)
    stdout_profile=_normal_stdout(stdout,size,trace.event_records)
    if not trace.header_bound or trace.semantic_problem:
        status='unbound-or-inconsistent-trace'
    elif not trace.accounting_complete:
        status='incomplete-trace'
    elif trace.end_candidate != 0 or trace.function_return_result != 0:
        status='native-nonnormal-return-recorded'
    elif (trace.confirmed_bytes_recorded!=size or trace.uncertain_delivery_recorded is not False or
          trace.unreturned_forward_intents or trace.bulk_return_records!=(size+65535)//65536 or
          trace.cleanup_return_records!=('release','close','free-config','free-list','exit') or
          model.state['release_rc']!=0):
        status='inconsistent-normal-accounting'
    elif stdout_profile!='matching-normal-claims':
        status='normal-function-frame-only-or-cli-disagreement'
    elif stderr is None or parent_wait is None:
        status='missing-process-receipts'
    elif stderr or parent_wait!=0:
        status='process-receipts-not-normal'
    else:
        status='matching-host-return-reports-only'
    return HostOutcome(status,trace,stdout_profile,parent_wait,None if stderr is None else bool(stderr))
