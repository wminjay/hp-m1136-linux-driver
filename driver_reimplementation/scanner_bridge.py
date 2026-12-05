# SPDX-License-Identifier: GPL-2.0-or-later
"""Restricted synchronous session/channel bridge, with injected backend only.

No hardware backend, autonomous loop, reset, retry, callbacks to pixel consumers,
or service arbitration. One explicit send/read per call; no cross-session reuse.
The bridge owns its session/channel. Callers must not mutate private objects or
use the same backend outside it. This is not a security boundary or thread lock.
"""
from contextlib import contextmanager
from dataclasses import dataclass
from .scanner_session import ScanSession,Limits,Phase,Ownership,Outcome,Intent,Operation,SendResult,SessionError
from .scanner_transport import BoundedChannel,Policy,Lease,TransportFault,intent_segments

ACTIVE=(Phase.LOCKING,Phase.SETTING,Phase.STARTING,Phase.SCANNING,Phase.CANCELLING,Phase.RELEASING)


@dataclass(frozen=True)
class BridgeState:
    phase: Phase
    scanner_ownership: Ownership
    outcome: Outcome | None
    local_lease: Lease
    possibly_inflight: bool
    send_pending: bool
    intent: Intent | None
    deadline_ms: int | None
    hard_stopped: bool
    cleanup_advice: str


class BridgeFault(RuntimeError):
    """Caller-owned evidence; first and latest failures also retained by bridge."""
    def __init__(self,stage,source,*,session_error=None,frame=None,receipt=None):
        super().__init__(f'Bridge {stage} failed')
        self.stage=stage
        self.source=source
        self.session_error=session_error
        self.frame=frame
        self.receipt=receipt

    @property
    def transport_fault(self):
        return self.source if isinstance(self.source,TransportFault) else None


class ScanBridge:
    def __init__(self,settings,backend,clock,*,limits=Limits(),policy=Policy(),recovery=False):
        self._session=ScanSession(settings,limits=limits)
        self._channel=BoundedChannel(backend,clock,policy=policy,recovery=recovery)
        self._started=False
        self._busy=False
        self._hard_stopped=False
        self._failure=None
        self._latest_failure=None

    @property
    def pending_io(self): return self._channel.pending_io
    @property
    def intent(self): return self._session.intent
    @property
    def failure(self): return self._failure
    @property
    def latest_failure(self): return self._latest_failure
    @property
    def first_image_read_ms(self): return self._session.first_image_read_ms
    @property
    def state(self):
        s=self._session
        advice=s.cleanup_advice
        if self._hard_stopped and s.ownership!=Ownership.NONE:
            advice='external-recovery-required'
        return BridgeState(s.phase,s.ownership,s.outcome,self._channel.lease,
                           self._channel.possibly_inflight,s.send_pending,s.intent,
                           s.next_deadline_ms,self._hard_stopped,advice)

    @contextmanager
    def _guard(self):
        if self._busy:
            raise RuntimeError('Reentrant bridge mutation is not allowed')
        self._busy=True
        try: yield
        finally: self._busy=False

    def _remember(self,stage,source,**evidence):
        error=BridgeFault(stage,source,**evidence)
        if self._failure is None: self._failure=error
        self._latest_failure=error
        return error

    def _known_time(self):
        # Only already validated observations; never sample a broken clock while
        # accounting for effects, nor fabricate time to make an operation succeed.
        values=[v for v in (self._channel.now_ms,self._session.last_time_ms) if v is not None]
        return max(values) if values else None

    def _stop(self,stage,source,*,attempted=None):
        self._hard_stopped=True
        s=self._session; session_error=None
        receipt=source.receipt if isinstance(source,TransportFault) else None
        frame=source.completed_frame if isinstance(source,TransportFault) else None
        now=self._known_time()
        if attempted is not None:
            # A BaseException/unknown channel exception has no reliable receipt:
            # pessimistically account for an attempted command, never NOT_SENT.
            outcome=receipt.outcome if receipt is not None else SendResult.UNCERTAIN
            try: s.record_send(attempted.ticket,outcome,now)
            except SessionError as exc: session_error=exc
        if s.phase in ACTIVE:
            try: s.transport_failed(now,completed_frame=frame)
            except SessionError as exc: session_error=exc
        return self._remember(stage,source,session_error=session_error,frame=frame,receipt=receipt)

    def _io_error(self,stage,source,*,attempted=None):
        error=self._stop(stage,source,attempted=attempted)
        if not isinstance(source,Exception):
            # KeyboardInterrupt/SystemExit still propagate after conservative
            # accounting. In-flight flags/buffers remain owned by the channel.
            raise source
        raise error from source

    def _sample(self):
        try: return self._channel.sample_time()
        except BaseException as exc: self._io_error('clock',exc)

    def _active(self):
        if not self._started or self._hard_stopped or self._session.phase not in ACTIVE:
            raise RuntimeError('Bridge is not active; no automatic recovery')
        if not self._channel.usable:
            self._io_error('unusable-channel',RuntimeError('Channel not usable'))

    def _tick(self):
        now=self._sample()
        try: self._session.tick(now)
        except SessionError as exc: raise self._remember('deadline',exc,session_error=exc) from exc
        return now

    def begin(self):
        """Create the session before claim. Initial LOCK budget includes claim."""
        with self._guard():
            if self._started: raise RuntimeError('Bridge is single-use')
            self._started=True
            now=self._sample()
            try: self._session.begin(now)
            except ValueError as exc:
                self._hard_stopped=True
                raise self._remember('begin',exc) from exc
            try: self._channel.claim(self._session.next_deadline_ms)
            except BaseException as exc: self._io_error('claim',exc)
            return self._session.intent

    def send(self,intent,header):
        """Identity-bound local intent, not just an equal/reused numeric ticket.

        Validate identity/pending state/header BEFORE time sampling or any backend
        callback. FULL is accounted before evaluating transport failure. Never
        sends the next intent automatically, including during cleanup.
        """
        with self._guard():
            self._active()
            if (not isinstance(intent,Intent) or intent is not self._session.intent or
                not self._session.send_pending):
                raise ValueError('Foreign, stale or already submitted intent')
            segments=intent_segments(intent,header)
            self._tick()
            try: receipt=self._channel.write_segments(segments,self._session.next_deadline_ms)
            except BaseException as exc: self._io_error('write',exc,attempted=intent)
            try: self._session.record_send(intent.ticket,receipt.outcome,receipt.at_ms)
            except SessionError as exc:
                raise self._remember('send-observation',exc,session_error=exc,receipt=receipt) from exc
            return receipt

    def poll(self):
        """One framed read only; caller owns returned/rejected/drained bytes.

        No read is permitted while an intent remains unsent. Error-bearing frames
        update ACK ownership facts only, never deliver images/events or advance.
        """
        with self._guard():
            self._active()
            if self._session.send_pending:
                raise RuntimeError('Pending intent must be sent or cancelled before reading')
            self._tick()
            try: frame=self._channel.read_frame(self._session.next_deadline_ms,call_ms=self.first_image_read_ms)
            except BaseException as exc: self._io_error('read',exc)
            try: return self._session.receive(frame,self._channel.now_ms)
            except SessionError as exc:
                raise self._remember('receive',exc,session_error=exc,frame=frame) from exc

    def tick(self):
        """Local deadline check only, not a device poll/keepalive."""
        with self._guard():
            self._active()
            return self._tick()

    def cancel(self):
        """Between calls only; cannot preempt a blocking backend callback.

        The sole sender can prove pending LOCK/SET/START was not submitted, so
        cancel withdraws it locally. Outstanding replies instead defer cancel.
        """
        with self._guard():
            self._active(); now=self._tick()
            accepted=self._session.request_cancel(now)
            intent=self._session.intent
            if (accepted and self._session.send_pending and
                intent.operation in (Operation.LOCK,Operation.SET,Operation.START)):
                self._session.record_send(intent.ticket,SendResult.NOT_SENT,now)
            return accepted

    def content_failed(self,reason):
        """Explicit pixel-consumer rejection. No frame/row buffer is discarded."""
        with self._guard():
            if not isinstance(reason,str) or not 1<=len(reason)<=256:
                raise ValueError('Bounded content failure reason required')
            self._active(); now=self._tick()
            try: self._session.content_failed(reason,now)
            except SessionError as exc:
                raise self._remember('content',exc,session_error=exc) from exc

    def request_cleanup(self):
        """Only explicit trusted protocol/content cleanup on a usable channel."""
        with self._guard():
            if self._hard_stopped or not self._channel.usable:
                raise RuntimeError('Transport unavailable; external recovery required')
            if self._session.phase!=Phase.FAILED:
                raise RuntimeError('Cleanup requires a failed session')
            return self._session.request_cleanup(self._sample())

    def request_transfer_cancel(self,ticket,deadline_ms):
        """Explicit HOST cancellation after a hard stop, not scanner CANCEL."""
        with self._guard():
            if not self._hard_stopped:
                raise RuntimeError('Transfer recovery requires an already stopped bridge')
            try: return self._channel.request_transfer_cancel(ticket,deadline_ms)
            except BaseException as exc: self._io_error('transfer-cancel',exc)

    def reap_pending(self,ticket,deadline_ms):
        """Observe final host completion for teardown only; never revive a job.

        Late cumulative read data is returned as evidence, not fed into framing
        or the failed protocol session. Its interpretation requires separate work.
        """
        with self._guard():
            if not self._hard_stopped:
                raise RuntimeError('Transfer recovery requires an already stopped bridge')
            try: return self._channel.reap_pending(ticket,deadline_ms)
            except BaseException as exc: self._io_error('completion',exc)

    def close_local(self,deadline_ms):
        """Explicit independent local cleanup budget; never protocol RELEASE.

        Terminal/failed sessions only. The channel still refuses close while I/O
        may be active. Close failure does not erase an observed protocol outcome.
        """
        with self._guard():
            if not self._started or (self._session.phase in ACTIVE and not self._hard_stopped):
                raise RuntimeError('Cancel/finish the active session before local close')
            # Validate caller input before treating an exception as channel failure.
            if type(deadline_ms) is not int or not 0<=deadline_ms<=2**63-1:
                raise ValueError('Valid absolute cleanup deadline required')
            try: return self._channel.close(deadline_ms)
            except BaseException as exc: self._io_error('local-close',exc)
