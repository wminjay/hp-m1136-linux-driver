# SPDX-License-Identifier: GPL-2.0-or-later
"""Bounded channel mechanics with an injected backend; NO hardware backend.

All callbacks must honor timeouts and retain native buffers until settled.
Python cannot preempt a stuck callback. Zero-byte reads are not EOF. A short or
uncertain write is never resumed/retried. Closing a local channel is NOT the
scanner protocol's ReleaseScanResource acknowledgement.
"""
from dataclasses import dataclass
from enum import Enum
from typing import Protocol
from .scanner_wire import Frame,FrameDecoder,WireHeader,MAX_PAYLOAD,MAX_FEED
from .scanner_session import Intent,Operation,SendResult
from .scanner_completion import CallTicket,Completion,CancelReply,RecoveryReceipt,RecoveryError

MAX_TIME=2**63-1


@dataclass(frozen=True)
class ClaimResult:
    handle: object | None
    acquired: bool | None
    settled: bool=True
    error: str | None=None


@dataclass(frozen=True)
class ReadResult:
    data: bytes
    eof: bool=False  # Explicit backend indication; NEVER inferred from b''.
    settled: bool=True
    error: str | None=None


@dataclass(frozen=True)
class WriteResult:
    count: int | None  # Authoritative count when known, not an OS return code.
    settled: bool=True
    error: str | None=None


@dataclass(frozen=True)
class CloseResult:
    released: bool | None
    settled: bool=True
    error: str | None=None


class Backend(Protocol):
    def claim(self,timeout_ms: int) -> ClaimResult: ...
    def read(self,handle,max_bytes: int,timeout_ms: int) -> ReadResult: ...
    def write(self,handle,data: bytes,timeout_ms: int) -> WriteResult: ...
    def close(self,handle,timeout_ms: int) -> CloseResult: ...


class Lease(str,Enum):
    NONE='none'
    HELD='local-channel-held'
    UNKNOWN='local-channel-ownership-uncertain'


@dataclass(frozen=True)
class Policy:
    max_payload: int=MAX_PAYLOAD
    chunk: int=MAX_FEED
    read_calls: int=65536
    zero_reads: int=8
    call_ms: int=30_000
    reap_calls: int=8

    def __post_init__(self):
        for name,lo,hi in (('max_payload',0,MAX_PAYLOAD),('chunk',1,MAX_FEED),
                           ('read_calls',1,1_000_000),('zero_reads',0,1024),('call_ms',1,3_600_000),('reap_calls',1,1024)):
            _integer(getattr(self,name),lo,hi,name)


def _integer(value,lo,hi,name):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError(f'{name} must be integer {lo}..{hi}')
    return value


def _metadata(result):
    return (type(result.settled) is bool and
            (result.error is None or isinstance(result.error,str) and 1 <= len(result.error) <= 256))


@dataclass(frozen=True)
class WriteReceipt:
    outcome: SendResult
    confirmed_bytes: int  # Lower bound if a later result is unknown.
    calls: int
    segments_completed: int
    at_ms: int | None


class TransportFault(RuntimeError):
    def __init__(self,reason,at_ms,*,received=b'',truncated=False,completed_frame=None,receipt=None,backend_error=None):
        super().__init__(reason)
        self.at_ms=at_ms
        self.received=received  # Retained bounded evidence; may be a full late frame.
        self.evidence_truncated=truncated
        self.completed_frame=completed_frame
        self.receipt=receipt
        self.backend_error=backend_error


class BoundedChannel:
    """Single-use local lease; operations are synchronous and single-threaded.

    Deadline is an absolute injected monotonic millisecond value. Each backend
    receives a positive remaining timeout, never 0 (which libusb treats as
    infinite). Exceptions/invalid/unsettled results quarantine possible I/O.
    Explicit close is allowed after settled faults, but never while I/O may be
    outstanding. No destructor, detach, reset, reopen or implicit close/retry.
    """
    def __init__(self,backend: Backend,clock,*,policy=Policy(),recovery=False):
        if not callable(clock) or not isinstance(policy,Policy):
            raise TypeError('Callable monotonic clock and Policy required')
        if type(recovery) is not bool:
            raise TypeError('Explicit boolean recovery opt-in required')
        if recovery and any(not callable(getattr(backend,name,None)) for name in ('bind_call','reap_call','cancel_call')):
            raise TypeError('Recovery backend must bind, reap and cancel exact call tickets')
        self.backend=backend
        self.clock=clock
        self.policy=policy
        self._lease=Lease.NONE
        self._handle=None
        self._claimed=False
        self._close_attempted=False
        self._inflight=False
        self._failed=False
        self._last=None
        self._pinned_write=None
        self._recovery=recovery
        self._pending_ticket=None
        self._pending_initial=None
        self._callback_active=False
        self._recovery_deadline=None
        self._reap_count=0
        self._cancel_attempted=False

    @property
    def pending_io(self): return self._pending_ticket
    @property
    def lease(self): return self._lease
    @property
    def possibly_inflight(self): return self._inflight
    @property
    def retained_write(self): return self._pinned_write
    @property
    def now_ms(self): return self._last
    @property
    def usable(self):
        return self._lease==Lease.HELD and not self._failed and not self._inflight and not self._close_attempted

    def _fault(self,reason,**evidence):
        self._failed=True
        raise TransportFault(reason,self._last,**evidence)

    def _now(self,*,backend_error=None):
        try:
            value=self.clock()
        except Exception:
            self._fault('Monotonic clock callback failed',backend_error=backend_error)
        if type(value) is not int or not 0 <= value <= MAX_TIME or (self._last is not None and value<self._last):
            self._fault('Invalid or backwards monotonic clock',backend_error=backend_error)
        self._last=value
        return value

    def sample_time(self):
        """Validate the shared clock without any backend/device callback."""
        return self._now()

    def _remaining(self,deadline,call_ms=None):
        now=self._now()
        if now>=deadline:
            self._fault('Deadline expired before backend call')
        return min(deadline-now,self.policy.call_ms if call_ms is None else call_ms)

    def _ready(self):
        if not self.usable:
            raise RuntimeError('Channel not usable; no automatic recovery or reopen')

    def _transfer_call(self,kind,amount,data,timeout):
        if self._recovery:
            if self._pending_ticket is not None:
                raise RuntimeError('Previous transfer ticket has not settled')
            self._pending_ticket=CallTicket(kind,self._handle,amount,data)
            self._pending_initial=None
            self._recovery_deadline=None
            self._reap_count=0
            self._cancel_attempted=False
        self._callback_active=True
        try:
            if self._recovery: self.backend.bind_call(self._pending_ticket)
            return (self.backend.read(self._handle,amount,timeout) if kind=='read'
                    else self.backend.write(self._handle,data,timeout))
        finally:
            self._callback_active=False

    def _transfer_observed(self,result):
        if self._pending_ticket is not None:
            if result.settled:
                self._pending_ticket=None
                self._pending_initial=None
            else:
                self._pending_initial=result

    def _require_pending(self,ticket):
        if self._callback_active:
            raise RuntimeError('Cannot recover inside an active backend callback')
        if (not self._recovery or not self._inflight or self._pending_ticket is None or
            ticket is not self._pending_ticket):
            raise ValueError('Current identity-bound recoverable transfer required')

    def _recovery_timeout(self,deadline):
        _integer(deadline,0,MAX_TIME,'recovery deadline')
        if self._recovery_deadline is not None and deadline>self._recovery_deadline:
            raise ValueError('Cannot extend an established recovery deadline')
        try: timeout=self._remaining(deadline)
        except TransportFault as exc:
            raise RecoveryError('No valid recovery time budget',ticket=self._pending_ticket,cause=exc) from exc
        self._recovery_deadline=deadline
        self._failed=True  # Settlement is for teardown only, never I/O resumption.
        return timeout

    def request_transfer_cancel(self,ticket,deadline_ms):
        """One explicit HOST transfer cancellation request; NOT protocol op 3.

        Acceptance never means completion. Even a failed/raised request does not
        authorize freeing buffers; an exact final completion must still be reaped.
        """
        self._require_pending(ticket)
        if self._cancel_attempted:
            raise RuntimeError('Transfer cancellation is single-attempt')
        timeout=self._recovery_timeout(deadline_ms)
        self._cancel_attempted=True; self._callback_active=True
        try:
            reply=self.backend.cancel_call(ticket,timeout)
        except Exception as exc:
            raise RecoveryError('Cancellation request raised; completion unknown',ticket=ticket,cause=exc) from exc
        finally:
            self._callback_active=False
        if (not isinstance(reply,CancelReply) or reply.ticket is not ticket or
            reply.accepted is not None and type(reply.accepted) is not bool or
            reply.error is not None and (not isinstance(reply.error,str) or not 1<=len(reply.error)<=256)):
            raise RecoveryError('Invalid cancellation reply; not completion',ticket=ticket,candidate=reply)
        try: now=self._now(backend_error=reply.error)
        except TransportFault as exc:
            raise RecoveryError('Cancellation clock failed; not completion',ticket=ticket,candidate=reply,cause=exc) from exc
        if reply.accepted is not True or reply.error or now>=deadline_ms:
            raise RecoveryError('Cancellation rejected, uncertain, failed or late',ticket=ticket,candidate=reply)
        return reply

    def reap_pending(self,ticket,deadline_ms):
        """One bounded observation of the SAME transfer; no read/write resubmit.

        A final result attests that workers and callbacks no longer use buffers.
        It is cumulative for one backend call. Never append it to old frame data
        or replay it into a failed scanner session. Claim/close recovery excluded.
        """
        self._require_pending(ticket)
        if self._reap_count>=self.policy.reap_calls:
            raise RecoveryError('Completion observation budget exhausted',ticket=ticket)
        timeout=self._recovery_timeout(deadline_ms)
        self._reap_count+=1; self._callback_active=True
        try:
            completion=self.backend.reap_call(ticket,timeout)
        except Exception as exc:
            raise RecoveryError('Completion observation raised; buffers retained',ticket=ticket,cause=exc) from exc
        finally:
            self._callback_active=False
        if not isinstance(completion,Completion) or completion.ticket is not ticket:
            raise RecoveryError('Foreign or malformed completion',ticket=ticket,candidate=completion)
        result=completion.result; initial=self._pending_initial
        if result is not None:
            expected=ReadResult if ticket.kind=='read' else WriteResult
            valid=isinstance(result,expected) and _metadata(result) and result.settled
            if valid and ticket.kind=='read':
                valid=(isinstance(result.data,bytes) and len(result.data)<=ticket.limit and
                       type(result.eof) is bool and not (result.eof and result.data))
                if valid and initial is not None: valid=result.data.startswith(initial.data)
            elif valid:
                valid=(result.count is None or type(result.count) is int and 0<=result.count<=ticket.limit)
                if valid and initial is not None and initial.count is not None:
                    valid=result.count is not None and result.count>=initial.count
            if not valid:
                raise RecoveryError('Invalid or contradictory final completion',ticket=ticket,candidate=completion)
            # Preserve confirmed quiescence even if the following clock check
            # fails or finds a late observation. It does NOT repair the session.
            self._inflight=False
            self._pinned_write=None
            self._pending_ticket=None
            self._pending_initial=None
        receipt=RecoveryReceipt(ticket,result is not None,initial,result,self._last)
        try: now=self._now(backend_error=result.error if result is not None else None)
        except TransportFault as exc:
            raise RecoveryError('Completion clock failed',ticket=ticket,receipt=receipt,cause=exc) from exc
        receipt=RecoveryReceipt(ticket,result is not None,initial,result,now)
        if now>=deadline_ms:
            raise RecoveryError('Completion observation deadline expired',ticket=ticket,receipt=receipt)
        return receipt

    def claim(self,deadline_ms):
        _integer(deadline_ms,0,MAX_TIME,'deadline')
        if self._claimed or self._failed:
            raise RuntimeError('Claim is single-attempt')
        timeout=self._remaining(deadline_ms)
        self._claimed=True; self._inflight=True; self._lease=Lease.UNKNOWN
        try:
            result=self.backend.claim(timeout)
        except Exception:
            self._fault('Claim raised; ownership/completion unknown')
        if (not isinstance(result,ClaimResult) or not _metadata(result) or
            result.acquired is not None and type(result.acquired) is not bool or
            result.acquired is True and result.handle is None or
            result.acquired is False and result.handle is not None):
            self._fault('Invalid claim result; ownership unknown')
        self._handle=result.handle
        self._lease=(Lease.HELD if result.acquired is True else
                     Lease.NONE if result.acquired is False and result.settled else Lease.UNKNOWN)
        self._inflight=not result.settled
        now=self._now(backend_error=result.error)
        if not result.settled or result.acquired is not True or result.error or now>=deadline_ms:
            self._fault('Claim failed, uncertain or late; retain local ownership evidence',backend_error=result.error)

    def read_frame(self,deadline_ms,*,call_ms=None):
        """Read exactly one frame, without read-ahead into the following frame."""
        _integer(deadline_ms,0,MAX_TIME,'deadline'); self._ready()
        if call_ms is not None:
            _integer(call_ms,1,90_000,'extended frame read limit')
        decoder=FrameDecoder(max_payload=self.policy.max_payload)
        observed=bytearray(); total=32; calls=0; zeros=0; completed=None
        try:
            while len(observed)<total:
                if calls>=self.policy.read_calls:
                    self._fault('Read call budget exhausted')
                timeout=self._remaining(deadline_ms,call_ms)
                want=min(self.policy.chunk,total-len(observed))
                self._inflight=True; calls+=1
                try:
                    result=self._transfer_call('read',want,None,timeout)
                except Exception:
                    self._fault('Read raised; completion unknown')
                if not isinstance(result,ReadResult):
                    self._fault('Invalid read result')
                # Keep bounded returned bytes even when the backend violates the
                # requested maximum. Do not trust/continue that stream.
                if isinstance(result.data,bytes):
                    take=result.data[:MAX_FEED]
                    if len(result.data)>want:
                        observed.extend(take)
                        self._fault('Backend exceeded requested read size',truncated=len(take)<len(result.data))
                if (not _metadata(result) or not isinstance(result.data,bytes) or
                    type(result.eof) is not bool or result.eof and result.data):
                    if isinstance(result.data,bytes): observed.extend(result.data)
                    self._fault('Invalid read contract')
                self._inflight=not result.settled
                self._transfer_observed(result)
                observed.extend(result.data)
                try:
                    frames=decoder.feed(result.data)
                    if frames and result.settled:
                        completed=frames[0]
                except ValueError:
                    self._fault('Malformed scanner frame',backend_error=result.error)
                now=self._now(backend_error=result.error)
                if not result.settled or result.error or result.eof or now>=deadline_ms:
                    self._fault('Read unsettled, failed, EOF or late',backend_error=result.error)
                if result.data:
                    zeros=0
                else:
                    zeros+=1
                    if zeros>self.policy.zero_reads:
                        self._fault('Zero-progress read budget exhausted; not EOF')
                if len(observed)==32:
                    total=32+WireHeader.from_wire(bytes(observed)).payload_length
            decoder.finish()
            if completed is None:
                self._fault('No complete frame despite satisfied byte count')
            return completed
        except TransportFault as exc:
            exc.received=bytes(observed)
            exc.completed_frame=completed
            raise

    def write_segments(self,segments,deadline_ms):
        """At most two positive segments (e.g. 32-byte header then 100-byte SET).

        A short successful write is still a partial command: stop, never resend
        prefix or suffix. One absolute deadline covers both segments. FULL means
        all bytes are confirmed settled, NOT a successful device transaction.
        """
        _integer(deadline_ms,0,MAX_TIME,'deadline'); self._ready()
        if (not isinstance(segments,tuple) or not 1<=len(segments)<=2 or
            any(not isinstance(s,bytes) or not 1<=len(s)<=MAX_FEED for s in segments)):
            raise ValueError('Supply one/two immutable nonempty segments, each <=64 KiB')
        confirmed=0; calls=0; complete=0; uncertain=False
        try:
            for data in segments:
                timeout=self._remaining(deadline_ms)
                self._pinned_write=data; self._inflight=True; calls+=1; uncertain=True
                try:
                    result=self._transfer_call('write',len(data),data,timeout)
                except Exception:
                    self._fault('Write raised; possible side effects')
                if (not isinstance(result,WriteResult) or not _metadata(result) or
                    result.count is not None and (type(result.count) is not int or not 0<=result.count<=len(data))):
                    self._fault('Invalid write accounting')
                self._inflight=not result.settled
                self._transfer_observed(result)
                if result.settled:
                    self._pinned_write=None
                if result.count is not None:
                    confirmed+=result.count
                uncertain=not result.settled or result.count is None
                if result.settled and result.count==len(data):
                    complete+=1
                now=self._now(backend_error=result.error)
                if (not result.settled or result.count!=len(data) or result.error or now>=deadline_ms):
                    self._fault('Write short, failed, unsettled or late; not retried',backend_error=result.error)
            return WriteReceipt(SendResult.FULL,confirmed,calls,complete,self._last)
        except TransportFault as exc:
            outcome=(SendResult.FULL if complete==len(segments) and not uncertain else
                     SendResult.NOT_SENT if confirmed==0 and not uncertain else SendResult.UNCERTAIN)
            exc.receipt=WriteReceipt(outcome,confirmed,calls,complete,self._last)
            raise

    def close(self,deadline_ms):
        """Explicit local close only; does not issue protocol RELEASE/CANCEL."""
        _integer(deadline_ms,0,MAX_TIME,'deadline')
        if self._inflight:
            raise RuntimeError('Potential in-flight I/O; backend must settle it before release')
        if self._lease==Lease.NONE:
            return False  # No owned handle; idempotent and no backend callback.
        if self._lease!=Lease.HELD or self._handle is None or self._close_attempted:
            raise RuntimeError('No safe local close attempt available')
        timeout=self._remaining(deadline_ms)
        self._close_attempted=True; self._inflight=True; self._lease=Lease.UNKNOWN
        try:
            result=self.backend.close(self._handle,timeout)
        except Exception:
            self._fault('Close raised; local release unconfirmed')
        if (not isinstance(result,CloseResult) or not _metadata(result) or
            result.released is not None and type(result.released) is not bool):
            self._fault('Invalid close result')
        self._inflight=not result.settled
        if result.settled:
            self._lease=(Lease.NONE if result.released is True else
                         Lease.HELD if result.released is False else Lease.UNKNOWN)
        if self._lease==Lease.NONE:
            self._handle=None
        now=self._now(backend_error=result.error)
        if not result.settled or result.released is not True or result.error or now>=deadline_ms:
            self._fault('Close failed, uncertain or late; retain release evidence',backend_error=result.error)
        self._handle=None
        return True


def intent_segments(intent: Intent,header: WireHeader):
    """Caller supplies EVERY header word; no guessed/default wire template."""
    if not isinstance(intent,Intent) or not isinstance(header,WireHeader):
        raise TypeError('Intent and explicit WireHeader required')
    if type(intent.operation) is not Operation or intent.operation not in (Operation.LOCK,Operation.SET,Operation.START,Operation.CANCEL,Operation.RELEASE):
        raise ValueError('Operation outside the bounded profile')
    if not isinstance(intent.payload,bytes) or len(intent.payload)!=(100 if intent.operation==Operation.SET else 0):
        raise ValueError('Wrong intent payload')
    if header.operation!=intent.operation or header.status!=0 or header.payload_length!=len(intent.payload):
        raise ValueError('Header does not describe the intent')
    return (header.to_wire(),intent.payload) if intent.payload else (header.to_wire(),)
