"""Identity-bound channel backend for OUR native async USB *simulation*.

No live libusb, device open, service arbitration or scanner defaults. A claim
owns a local Python lease only. Uses public NativeTransfer/PacketReservoir APIs;
no private channel/session flags are cleared and failed streams are not reused.
"""
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass,replace
import threading
from .scanner_usb_sim import Library,NativeTransfer,Script,now,integer
from .scanner_usb_packets import PacketReservoir,BulkRead,PacketFault
from .scanner_completion import CallTicket,Completion,CancelReply
from .scanner_transport import ClaimResult,ReadResult,WriteResult,CloseResult

_LIVE={}
MAX_CALLS=4096
MAX_EVIDENCE=4*1024*1024


def budget(value): return min(integer(value,1,3600000,'positive timeout'),30000)


@dataclass(frozen=True)
class CallEvidence:
    ticket: CallTicket
    source: str
    native: object
    packet: object
    data: bytes
    local_fact: str | None
    origin: object=None  # Physical native evidence from which buffered bytes came.


@dataclass
class Binding:
    ticket: CallTicket
    attempted: bool=False
    source: str='not-admitted'
    transfer: object=None
    plan: object=None
    packet: object=None
    native: object=None
    prefix: bytes=b''
    origin: object=None
    consumed: bool=False
    final: object=None
    evidence: object=None
    retired: bool=False
    error: str | None=None
    refusal: bool=False
    cancel_attempted: bool=False
    recovery_deadline: int | None=None
    reaps: int=0
    last_words: tuple | None=None


class AsyncSimulationBackend:
    """Requires BoundedChannel/ScanBridge(recovery=True).

    Limits: 64 retained backends, 4096 admitted logical calls + one refusal,
    4 MiB conservative evidence reservation; 1024 queued scripts / 1 MiB input.
    No EOF inferred from zero packets or script exhaustion. Explicit disposal
    may finish LOCAL cleanup, never reconciles a quarantined channel lease.
    """
    def __init__(self,library,*,packet_size):
        if not isinstance(library,Library): raise TypeError('Explicit trusted simulation Library required')
        self.library=library; self._packets=PacketReservoir(packet_size)
        self._thread=threading.current_thread(); self._busy=False; self._handle=object()
        self._claimed=False; self._closed=False; self._failed=False; self._pending=None
        self._scripts={'read':deque(),'write':deque()}; self._history=[]; self._reserved=0
        self._spill_origin=None
        if len(_LIVE)>=64: raise RuntimeError('Retained backend budget exhausted')
        _LIVE[id(self)]=self

    def _stop(self):
        self._failed=True; self._packets.content_failed()

    @contextmanager
    def _guard(self):
        if threading.current_thread() is not self._thread: raise RuntimeError('Wrong controlling Thread object')
        if self._busy: raise RuntimeError('Reentrant async backend call')
        self._busy=True
        try: yield
        except BaseException:
            self._stop(); raise
        finally: self._busy=False

    @property
    def history(self): return tuple(self._history)
    @property
    def last_evidence(self): return self._pending.evidence if self._pending else None
    @property
    def last_result(self): return self._pending.final if self._pending else None
    @property
    def pending_ticket(self): return self._pending.ticket if self._pending else None
    @property
    def pending_words(self): return self._pending.last_words if self._pending else None
    @property
    def retained_spill(self): return self._packets.retained_spill
    @property
    def closed(self): return self._closed

    def queue_step(self,kind,script):
        with self._guard():
            if kind not in self._scripts or type(script) is not Script: raise ValueError('Read/write Script required')
            if kind=='write' and script.data: raise ValueError('Write bytes come from the bound ticket')
            if self._closed or self._failed: raise RuntimeError('Backend stopped')
            steps=[s for q in self._scripts.values() for s in q]
            if len(steps)>=1024 or sum(len(s.data) for s in steps)+len(script.data)>1048576: raise RuntimeError('Script budget exhausted')
            self._scripts[kind].append(script)

    def claim(self,timeout_ms):
        budget(timeout_ms)
        with self._guard():
            if self._claimed or self._closed or self._failed: raise RuntimeError('Single local claim only')
            self._claimed=True
            return ClaimResult(self._handle,True) # Pure local lease, NOT a USB resource tree.

    def bind_call(self,ticket):
        with self._guard():
            if type(ticket) is not CallTicket or ticket.handle is not self._handle or ticket.kind not in self._scripts:
                raise ValueError('Foreign or malformed call ticket')
            integer(ticket.limit,1,65536,'ticket limit')
            if ticket.kind=='write':
                if type(ticket.outgoing) is not bytes or len(ticket.outgoing)!=ticket.limit: raise ValueError('Exact bound write required')
            elif ticket.outgoing is not None: raise ValueError('Read ticket has outgoing bytes')
            if not self._claimed or self._closed or self._failed: raise RuntimeError('Backend unusable')
            if self._pending and not self._pending.retired: raise RuntimeError('Previous call has not retired')
            p=Binding(ticket); self._pending=p # BEFORE any native operation or destructive FIFO take.
            packet=self._packets.packet_size
            capacity=((ticket.limit+packet-1)//packet)*packet if ticket.kind=='read' else ticket.limit
            reserve=capacity+ticket.limit
            if len(self._history)>=MAX_CALLS or self._reserved+reserve>MAX_EVIDENCE:
                p.refusal=True; p.error='evidence-budget-no-native-submission'; self._stop()
            else: self._reserved+=reserve

    def _binding(self,ticket):
        if self._closed or self._pending is None or ticket is not self._pending.ticket:
            raise ValueError('Current exact bound ticket required')
        return self._pending

    @staticmethod
    def _remaining(deadline):
        return max(0,min(30000,deadline-now()))

    def _error(self,p,words=None,recovery=False):
        labels=[]
        if p.error: labels.append(p.error)
        if words is not None:
            if words[12]: labels.append(f'backend:{words[12]}')
            if words[21]: labels.append(f'api:{words[21]}')
            if words[3] and words[7]: labels.append(f'status:{words[7]}')
            if words[3] and not words[5]: labels.append(f'unknown-count:{words[8]}')
            if words[6] and not labels: labels.append('native-stopped')
        if recovery and not labels: labels.append('teardown-only')
        return ';'.join(labels) or None

    def _retire(self,p):
        # p.final and immutable evidence are stored BEFORE destroying native bytes.
        if p.evidence is None:
            p.evidence=CallEvidence(p.ticket,p.source,p.native,p.packet,
                                    p.final.data if p.ticket.kind=='read' else b'',p.error,p.origin)
        if not p.refusal and (not self._history or self._history[-1] is not p.evidence): self._history.append(p.evidence)
        if not p.retired:
            if p.transfer is not None: p.transfer.close()
            p.retired=True
        return p.final

    def _collect(self,p,ms,*,pump,recovery,deadline=None):
        if p.final is not None: return self._retire(p)
        is_read=p.ticket.kind=='read'
        if p.transfer is None:
            if p.source=='buffer':
                error=self._error(p,recovery=recovery or not p.consumed)
                p.final=ReadResult(p.prefix,error=error)
            else:
                p.error=p.error or 'not-submitted'
                p.final=ReadResult(b'',error=p.error) if is_read else WriteResult(0,error=p.error)
            return self._retire(p)
        call=p.transfer
        ev=call.collect()
        if ev is None and pump and ms>0:
            left=ms if deadline is None else min(ms,self._remaining(deadline))
            if left:
                call.pump(left); ev=call.collect()
            else:
                p.error=p.error or 'backend-call-deadline'; self._stop()
        if ev is None:
            p.last_words=call.snapshot()
            return None
        p.native=ev; words=ev.words; p.last_words=words
        not_submitted=(words is None or not words[0] or words[2])
        if not_submitted:
            p.error=p.error or 'not-submitted'
            error=self._error(p,words,recovery)
            p.final=ReadResult(b'',error=error) if is_read else WriteResult(0,error=error)
            self._stop()
        else:
            error=self._error(p,words,recovery)
            if call.failed or error: self._stop()
            if is_read:
                if p.packet is None:
                    previous=self._packets.last_receipt
                    if previous is not None and previous.plan is p.plan: p.packet=previous
                    else:
                        actual=words[8] if words[5] else -1
                        dispatch_error=words[12] or words[21] or (-1 if words[6] else 0)
                        p.packet=self._packets.accept(p.plan,BulkRead(words[7],actual,ev.diagnostic,True,dispatch_error))
                self._spill_origin=ev
                if not p.packet.ok:
                    self._stop(); error=error or 'packet-stream-failed'
                p.final=ReadResult(p.packet.data,error=error)
            else:
                count=words[16] if words[5] else None
                if count!=p.ticket.limit:
                    self._stop(); error=error or 'short-or-unknown-write'
                p.final=WriteResult(count,error=error)
        return self._retire(p)

    def _completed_return(self,p,result,deadline):
        # Retirement/copy time is part of this callback's budget too. Preserve
        # native completion and raw evidence; a late logical return is not success.
        if result is not None and now()>=deadline:
            self._stop(); p.error=p.error or 'backend-call-deadline'
            label='backend-call-deadline'
            error=result.error
            if not error: error=label
            elif label not in error: error+=';'+label
            p.final=replace(result,error=error)
            return p.final
        return result

    def _transfer(self,kind,handle,value,timeout_ms):
        ms=budget(timeout_ms); deadline=now()+ms
        with self._guard():
            if self._pending is None: raise RuntimeError('Requires recovery=True and bind_call')
            p=self._binding(self._pending.ticket)
            if handle is not self._handle or p.ticket.kind!=kind or p.attempted: raise ValueError('Wrong/repeated bound operation')
            if kind=='read':
                if type(value) is not int or value!=p.ticket.limit: raise ValueError('Read limit differs from ticket')
            elif type(value) is not bytes or value!=p.ticket.outgoing: raise ValueError('Write differs from ticket')
            p.attempted=True
            if p.refusal: return self._completed_return(p,self._collect(p,0,pump=False,recovery=False),deadline)
            if kind=='read' and self._packets.pending_bytes:
                p.source='buffer'; p.origin=self._spill_origin
                p.prefix=self._packets.retained_spill[:value] # Save BEFORE a destructive take can be interrupted.
                data=self._packets.take(value)
                if data!=p.prefix: raise RuntimeError('FIFO prefix contradiction')
                p.consumed=True
                return self._completed_return(p,self._collect(p,0,pump=False,recovery=False),deadline)
            if kind=='write':
                try: self._packets.before_write()
                except PacketFault:
                    p.error='preexisting-input-no-native-submission'; self._stop()
                    return self._completed_return(p,self._collect(p,0,pump=False,recovery=False),deadline)
            if kind=='read' and not self._scripts['read']:
                p.error='script-exhausted-not-EOF'; self._stop()
                return self._completed_return(p,self._collect(p,0,pump=False,recovery=False),deadline)
            script=self._scripts[kind].popleft() if self._scripts[kind] else Script()
            p.source='native'
            if kind=='read': p.plan=self._packets.plan(value)
            p.transfer=NativeTransfer(self.library,kind=='read',p.ticket.limit,self._packets.packet_size,script,
                                      value if kind=='write' else None)
            p.transfer.allocate()
            left=self._remaining(deadline)
            if left: p.transfer.submit(left)
            else: p.error='prepare-deadline-no-submission'; self._stop()
            left=self._remaining(deadline)
            if not left: p.error=p.error or 'backend-call-deadline'; self._stop()
            result=self._collect(p,left,pump=True,recovery=False,deadline=deadline)
            if result is not None: return self._completed_return(p,result,deadline)
            self._stop()
            error=self._error(p,p.last_words) or 'pending-native-completion'
            return ReadResult(b'',settled=False,error=error) if kind=='read' else WriteResult(None,settled=False,error=error)

    def read(self,handle,max_bytes,timeout_ms): return self._transfer('read',handle,max_bytes,timeout_ms)
    def write(self,handle,data,timeout_ms): return self._transfer('write',handle,data,timeout_ms)

    def _recovery(self,p,ms):
        end=now()+ms
        p.recovery_deadline=end if p.recovery_deadline is None else min(p.recovery_deadline,end)
        left=self._remaining(p.recovery_deadline)
        if not left: raise TimeoutError('Recovery deadline expired; no native call')
        self._stop(); return left

    def reap_call(self,ticket,timeout_ms):
        ms=budget(timeout_ms)
        with self._guard():
            p=self._binding(ticket); left=self._recovery(p,ms)
            if p.reaps>=8: raise RuntimeError('Backend reap observation budget exhausted')
            p.reaps+=1
            result=self._collect(p,left,pump=True,recovery=True,deadline=p.recovery_deadline)
            return Completion(ticket,self._completed_return(p,result,p.recovery_deadline))

    def cancel_call(self,ticket,timeout_ms):
        ms=budget(timeout_ms)
        with self._guard():
            p=self._binding(ticket); left=self._recovery(p,ms)
            if p.cancel_attempted: raise RuntimeError('Backend cancel is single-attempt')
            p.cancel_attempted=True
            if p.transfer is None or not p.transfer.id: return CancelReply(ticket,False,'not-submitted')
            if p.retired or p.transfer.closed: return CancelReply(ticket,False,'already-completed')
            words=p.transfer.snapshot()
            if words[4]: return CancelReply(ticket,False,'already-quiescent')
            rc=p.transfer.cancel(left); words=p.transfer.snapshot(); p.last_words=words
            accepted=bool(words[19] and words[10]==0)
            return CancelReply(ticket,accepted,None if not rc else f'cancel-api:{rc};backend:{words[10]}')

    def ready_for_test(self,ticket):
        """Explicit synthetic gate only, never invoked by automatic recovery."""
        with self._guard():
            p=self._binding(ticket)
            if p.transfer is None or not p.transfer.id or p.transfer.closed: raise RuntimeError('No held native test transfer')
            p.transfer.ready_for_test()

    def _close(self):
        if self._closed:
            _LIVE.pop(id(self),None) # Also finish removal interrupted after closed=True.
            return CloseResult(True)
        if self._pending and not self._pending.retired: raise RuntimeError('Bound call must be explicitly reaped before local close')
        self._closed=True; _LIVE.pop(id(self),None)
        return CloseResult(True)

    def close(self,handle,timeout_ms):
        budget(timeout_ms)
        with self._guard():
            if handle is not self._handle: raise ValueError('Foreign local lease')
            return self._close()

    def dispose(self):
        """Explicit local-only cleanup; never changes channel UNKNOWN/inflight.
        May preserve an already-quiescent result, but NEVER pumps/cancels I/O.
        """
        with self._guard():
            if self._pending and not self._pending.retired:
                self._stop()
                if self._collect(self._pending,0,pump=False,recovery=True) is None:
                    raise RuntimeError('Native completion still unconfirmed; local disposal refused')
            return self._close()


def retained_backends():
    thread=threading.current_thread()
    return tuple(b for b in tuple(_LIVE.values()) if b._thread is thread)
