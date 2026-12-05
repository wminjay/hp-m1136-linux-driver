# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline single-page flatbed transaction model, NOT a device transport.

Intents are local records, not serialized commands. No callbacks, I/O, sleep,
retries, defaults (8), resets (21), or guessed job IDs. Strict event ordering
and bounded failures are project policies, not full Windows/HPLIP emulation.
"""
from dataclasses import dataclass
from enum import Enum
from .scanner_settings import ScanJobSettings
from .scanner_wire import Frame, ImageDataHeader, MAX_PAYLOAD


class Operation(int, Enum):
    LOCK=0
    RELEASE=1
    START=2
    CANCEL=3
    ABORT=4
    IMAGE=5
    SET=7
    JOB_START=9
    SHEET_START=10
    PAGE_START=11
    JOB_END=12
    SHEET_END=13
    PAGE_END=14


class Phase(str, Enum):
    NEW='new'
    LOCKING='locking'
    SETTING='setting'
    STARTING='starting'
    SCANNING='scanning'
    CANCELLING='cancelling'
    RELEASING='releasing'
    DONE='done'
    FAILED='failed'


class Ownership(str, Enum):
    NONE='none'
    POSSIBLE='possible'
    HELD='lock-acknowledged-release-unconfirmed'


class Outcome(str, Enum):
    PROTOCOL_COMPLETE='protocol-complete-not-pixel-validation'
    CANCELLED='cancelled'
    ABORTED='aborted'
    FAILED='failed'


class SendResult(str, Enum):
    FULL='full'
    NOT_SENT='not-sent'
    UNCERTAIN='uncertain-or-partial'


def _integer(value,minimum,maximum,name):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f'{name} must be integer {minimum}..{maximum}')
    return value


@dataclass(frozen=True)
class Limits:
    command_ms: int=30_000
    idle_ms: int=30_000
    total_ms: int=180_000
    frames: int=10_000
    payload_bytes: int=256*1024*1024
    drain_frames: int=64
    drain_bytes: int=8*1024*1024
    first_image_ms: int=0

    def __post_init__(self):
        for name in ('command_ms','idle_ms','total_ms'):
            _integer(getattr(self,name),1,3_600_000,name)
        if self.first_image_ms != 0 or type(self.first_image_ms) is not int:
            _integer(self.first_image_ms,self.idle_ms,90_000,'first_image_ms')
        _integer(self.frames,1,1_000_000,'frames')
        _integer(self.payload_bytes,0,1024**3,'payload_bytes')
        _integer(self.drain_frames,0,100_000,'drain_frames')
        _integer(self.drain_bytes,0,MAX_PAYLOAD*16,'drain_bytes')


@dataclass(frozen=True)
class Intent:
    ticket: int  # Local accounting only; NOT a field in the wire protocol.
    operation: Operation
    payload: bytes  # SET has the explicit settings; other intents have none.
    deadline_ms: int


@dataclass(frozen=True)
class Failure:
    reason: str
    phase: Phase
    operation: int | None
    status: int | None
    expected_operation: int | None
    ownership: Ownership


class SessionError(ValueError):
    def __init__(self,failure):
        super().__init__(failure.reason)
        self.failure=failure


@dataclass(frozen=True)
class Delivery:
    kind: str  # ack, event, image, drained, abort
    frame: Frame  # Caller keeps original frames; the model keeps no frame log.


class ScanSession:
    """Strict offline profile: LOCK -> SET(explicit template) -> START -> RELEASE.

    record_send is an injected observation, never a send operation. Call it for
    every attempted intent before supplying other observations; no concurrent or
    unreported writes are modeled. Cancellation during a control exchange is
    deferred until its acknowledgement. At most one intent per operation.

    Caller supplies monotonic integer milliseconds. Deadlines do not advance on
    polling or unrelated frames. tick() checks time without polling a device.
    Resource ownership and outcome are separate: failure never implies release.
    """
    def __init__(self,settings: ScanJobSettings,*,limits=Limits()):
        if not isinstance(settings,ScanJobSettings) or not isinstance(limits,Limits):
            raise TypeError('Explicit ScanJobSettings and Limits required')
        self._settings=settings
        self._limits=limits
        self._phase=Phase.NEW
        self._ownership=Ownership.NONE
        self._outcome=None
        self._failure=None
        self._latest_failure=None
        self._intent=None
        self._sent=False
        self._issued=set()
        self._clock=None
        self._end_at=None
        self._idle_at=None
        self._first_image_at=None
        self._job_possible=False
        self._trusted=True
        self._cancel=False
        self._event='before-job'
        self._frames=0
        self._bytes=0
        self._drain_frames=0
        self._drain_bytes=0
        self._reported_settings=None

    @property
    def phase(self): return self._phase
    @property
    def ownership(self): return self._ownership
    @property
    def outcome(self): return self._outcome
    @property
    def failure(self): return self._failure
    @property
    def latest_failure(self): return self._latest_failure
    @property
    def intent(self): return self._intent
    @property
    def send_pending(self): return self._intent is not None and not self._sent
    @property
    def last_time_ms(self): return self._clock
    @property
    def next_deadline_ms(self):
        """Earliest live deadline, including event idle time; None if inactive."""
        if self._phase in (Phase.NEW,Phase.DONE,Phase.FAILED): return None
        values=[self._end_at]
        if self._intent is not None: values.append(self._intent.deadline_ms)
        if self._idle_at is not None: values.append(self._idle_at)
        return min(values)
    @property
    def reported_settings(self): return self._reported_settings
    @property
    def event_stage(self): return self._event
    @property
    def first_image_read_ms(self):
        return self._limits.first_image_ms if self._first_image_at is not None and self._phase==Phase.SCANNING else None
    @property
    def counters(self):
        return {'frames':self._frames,'payload_bytes':self._bytes,
                'drain_frames':self._drain_frames,'drain_bytes':self._drain_bytes}

    @property
    def cleanup_advice(self):
        if self._ownership==Ownership.NONE:
            return 'no-observed-owned-resource'
        if self._ownership==Ownership.POSSIBLE:
            return 'ownership-uncertain-no-blind-release'
        if (not self._trusted or Operation.RELEASE in self._issued or
            (self._end_at is not None and self._clock >= self._end_at)):
            return 'external-recovery-required'
        if self._job_possible:
            return ('external-recovery-required' if Operation.CANCEL in self._issued
                    else 'explicit-cancel-then-release')
        return 'explicit-release'

    def _time(self,now_ms):
        _integer(now_ms,0,2**63-1,'now_ms')
        if self._clock is not None and now_ms < self._clock:
            raise ValueError('Clock moved backwards')
        self._clock=now_ms

    def _active(self):
        if self._phase in (Phase.NEW,Phase.DONE,Phase.FAILED):
            raise RuntimeError('Session is not active')

    def _fail(self,reason,*,frame=None,trusted=False):
        previous=self._phase
        self._latest_failure=Failure(reason,previous,
            frame.header.operation if frame else None,
            frame.header.status if frame else None,
            int(self._intent.operation) if self._intent else None,self._ownership)
        if self._failure is None:
            self._failure=self._latest_failure
        self._trusted=self._trusted and trusted
        self._outcome=Outcome.FAILED
        self._phase=Phase.FAILED
        self._intent=None
        self._sent=False
        raise SessionError(self._latest_failure)

    def _check_deadline(self,frame=None):
        if self._clock >= self._end_at:
            self._fail('Overall deadline expired',frame=frame)
        if self._intent and self._clock >= self._intent.deadline_ms:
            self._fail('Command deadline expired',frame=frame)
        if self._idle_at is not None and self._clock >= self._idle_at:
            self._fail('Event idle deadline expired',frame=frame)

    def _offer(self,op):
        if op in self._issued:
            self._fail('No retry is permitted for an already issued operation')
        self._issued.add(op)
        payload=self._settings.to_wire() if op==Operation.SET else b''
        self._intent=Intent(len(self._issued),op,payload,
                            min(self._clock+self._limits.command_ms,self._end_at))
        self._sent=False
        self._idle_at=None
        self._first_image_at=None
        self._phase={Operation.LOCK:Phase.LOCKING,Operation.SET:Phase.SETTING,
                     Operation.START:Phase.STARTING,Operation.CANCEL:Phase.CANCELLING,
                     Operation.RELEASE:Phase.RELEASING}[op]

    def begin(self,now_ms):
        if self._phase!=Phase.NEW:
            raise RuntimeError('A session cannot be reused')
        _integer(now_ms,0,2**63-1-self._limits.total_ms,'begin time with deadline headroom')
        self._time(now_ms)
        self._end_at=self._clock+self._limits.total_ms
        self._offer(Operation.LOCK)
        return self._intent

    def record_send(self,ticket,result,now_ms):
        self._active()
        if type(ticket) is not int or not self._intent or ticket!=self._intent.ticket or self._sent:
            raise ValueError('Unknown, stale or already recorded local ticket')
        result=SendResult(result)
        self._time(now_ms)
        op=self._intent.operation
        # Record possible effects BEFORE testing time: a late confirmation must
        # not falsely say that an actually attempted lock/start was never sent.
        if result!=SendResult.NOT_SENT:
            if op==Operation.LOCK:
                self._ownership=Ownership.POSSIBLE
            if op==Operation.START:
                self._job_possible=True
        if result==SendResult.UNCERTAIN:
            self._fail('Partial/uncertain write; no automatic retry')
        if result==SendResult.NOT_SENT:
            if self._cancel and op in (Operation.LOCK,Operation.SET,Operation.START):
                self._check_deadline()
                self._intent=None
                if self._ownership==Ownership.NONE:
                    self._phase=Phase.DONE
                else:
                    self._release()
                return
            self._fail('Intent was not sent',trusted=True)
        self._sent=True
        self._check_deadline()

    def tick(self,now_ms):
        self._active(); self._time(now_ms); self._check_deadline()

    def request_cancel(self,now_ms):
        self._active(); self._time(now_ms); self._check_deadline()
        if self._phase==Phase.RELEASING or self._event in ('ended','aborted') or self._cancel:
            return False
        self._cancel=True
        if self._outcome is None:
            self._outcome=Outcome.CANCELLED
        if self._phase==Phase.SCANNING:
            self._offer(Operation.CANCEL)
        return True  # Otherwise deferred until the outstanding command settles.

    def content_failed(self,reason,now_ms):
        """Caller reports a row/content error after successful frame decoding."""
        self._active()
        if not isinstance(reason,str) or not 1 <= len(reason) <= 256:
            raise ValueError('Supply a bounded content error description')
        self._time(now_ms); self._check_deadline()
        # Cleanup is safe to plan only if no control reply remains outstanding.
        self._fail('Content validation failed: '+reason,trusted=self._intent is None)

    def _observe_ack(self,frame):
        """Ownership facts only; never advance the transaction or deliver data."""
        matched=bool(self._intent and self._sent and frame.header.operation==self._intent.operation)
        if matched and frame.header.status==0 and not frame.payload:
            if frame.header.operation==Operation.LOCK: self._ownership=Ownership.HELD
            elif frame.header.operation==Operation.RELEASE: self._ownership=Ownership.NONE
            elif frame.header.operation==Operation.CANCEL: self._job_possible=False
        return matched

    def transport_failed(self,now_ms,*,completed_frame=None):
        """Fail without advancement, optionally retaining a settled ACK fact.

        The transport must supply only its complete, settled frame evidence.
        No events/images are delivered and no follow-up intent is generated.
        """
        self._active()
        if completed_frame is not None and not isinstance(completed_frame,Frame):
            raise TypeError('Complete validated Frame evidence required')
        self._time(now_ms)
        if completed_frame is not None: self._observe_ack(completed_frame)
        self._fail('Transport/framing failed; stream alignment not established',frame=completed_frame)

    def request_cleanup(self,now_ms):
        """Explicit bounded cleanup after a trusted failure, never a retry."""
        if self._phase!=Phase.FAILED:
            raise RuntimeError('Cleanup is only for a failed session')
        advice=self.cleanup_advice
        if advice not in ('explicit-release','explicit-cancel-then-release'):
            raise RuntimeError(advice)
        self._time(now_ms)
        if self._clock >= self._end_at:
            raise RuntimeError('No cleanup budget remains; external recovery required')
        self._cancel=True
        self._offer(Operation.CANCEL if self._job_possible else Operation.RELEASE)
        return self._intent

    def _release(self):
        if self._ownership!=Ownership.HELD:
            self._fail('Refusing release without a successful lock acknowledgement')
        self._offer(Operation.RELEASE)

    def _ack(self,op):
        self._intent=None; self._sent=False
        if op==Operation.LOCK:
            if self._cancel: self._release()
            else: self._offer(Operation.SET)
        elif op==Operation.SET:
            if self._cancel: self._release()
            else: self._offer(Operation.START)
        elif op==Operation.START:
            if self._event in ('ended','aborted'):
                if self._outcome is None: self._outcome=Outcome.PROTOCOL_COMPLETE
                self._release()
            elif self._cancel: self._offer(Operation.CANCEL)
            else:
                self._phase=Phase.SCANNING
                self._idle_at=self._first_image_at or self._clock+self._limits.idle_ms
        elif op==Operation.CANCEL:
            self._release()
        elif op==Operation.RELEASE:
            self._phase=Phase.DONE
            self._idle_at=None

    def _payload(self,frame):
        op=frame.header.operation
        try:
            if op==Operation.JOB_START:
                return frame.settings()
            if op==Operation.IMAGE:
                if len(frame.payload)<24:
                    raise ValueError('Truncated image subheader')
                return ImageDataHeader.from_wire(frame.payload[:24])
        except ValueError as exc:
            self._fail(str(exc),frame=frame)
        if frame.payload:
            self._fail('Nonempty control/event payload outside selected profile',frame=frame)
        return None

    def receive(self,frame: Frame,now_ms):
        self._active()
        if not isinstance(frame,Frame):
            raise TypeError('Supply a complete validated Frame')
        self._time(now_ms)
        op=frame.header.operation
        if len(frame.payload)>MAX_PAYLOAD:
            self._fail('Frame exceeds payload policy',frame=frame)
        # Late acknowledgements establish facts, not permission to advance.
        is_ack=self._observe_ack(frame)
        self._check_deadline(frame)
        if self._frames >= self._limits.frames or self._bytes+len(frame.payload)>self._limits.payload_bytes:
            self._fail('Total input budget exceeded',frame=frame)
        self._frames+=1; self._bytes+=len(frame.payload)
        if frame.header.status!=0:
            # A matched SET rejection leaves an owned lock and no started job.
            # Other errors retain uncertainty; never assume status means released.
            self._fail('Nonzero device status',frame=frame,
                       trusted=is_ack and not frame.payload)
        if is_ack:
            self._payload(frame)
            self._ack(Operation(op))
            return Delivery('ack',frame)
        starting=(self._phase==Phase.STARTING and self._sent)
        if self._phase not in (Phase.SCANNING,Phase.CANCELLING) and not starting:
            self._fail('Unexpected frame while awaiting control acknowledgement',frame=frame)
        if op==Operation.ABORT:
            self._payload(frame)
            self._job_possible=False
            self._event='aborted'
            if self._outcome is None: self._outcome=Outcome.ABORTED
            if not starting: self._release()
            return Delivery('abort',frame)
        if op not in (5,9,10,11,12,13,14):
            self._fail('Unknown or mismatched operation',frame=frame)
        value=self._payload(frame)
        if self._cancel:
            if (self._drain_frames >= self._limits.drain_frames or
                self._drain_bytes+len(frame.payload)>self._limits.drain_bytes):
                self._fail('Cancellation drain budget exceeded',frame=frame)
            self._drain_frames+=1; self._drain_bytes+=len(frame.payload)
            if op==Operation.JOB_END:
                self._job_possible=False
                self._event='ended'
            return Delivery('drained',frame)
        transitions={9:('before-job','job'),10:('job','sheet'),11:('sheet','page'),
                     5:('page','page'),14:('page','page-ended'),
                     13:('page-ended','sheet-ended'),12:('sheet-ended','ended')}
        before,after=transitions[op]
        if self._event!=before:
            self._fail('Event order outside selected single-page profile',frame=frame)
        self._event=after
        if op==Operation.JOB_START:
            self._reported_settings=value
        if op==Operation.PAGE_START and self._limits.first_image_ms:
            self._first_image_at=self._clock+self._limits.first_image_ms
        elif op in (Operation.IMAGE,Operation.PAGE_END):
            self._first_image_at=None
        if op==Operation.JOB_END:
            self._job_possible=False
            if self._outcome is None: self._outcome=Outcome.PROTOCOL_COMPLETE
            if self._phase==Phase.SCANNING: self._release()
        elif self._phase==Phase.SCANNING:
            self._idle_at=self._first_image_at or self._clock+self._limits.idle_ms
        return Delivery('image' if op==Operation.IMAGE else 'event',frame)
