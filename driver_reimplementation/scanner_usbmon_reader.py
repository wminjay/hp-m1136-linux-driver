"""Injected MFETCH/read-span/MFLUSH coordinator, NOT a Linux device provider.

The provider owns its mapping/fd/lifetime and must remain exclusive and pinned.
No source is opened, mapped, closed or finalized here. Header equality detects
observed mutation only, not malicious/concurrent providers or all payload races.
"""
from contextlib import contextmanager
from dataclasses import dataclass
import struct
import threading
from .scanner_usbmon import SelectiveCapture,CaptureFault,integer
from .scanner_capture_boundary import IdentityGate
from .scanner_capture_store import PrivateJournal


@dataclass(frozen=True)
class FetchReply:
    rc: int
    offsets: tuple


@dataclass(frozen=True,eq=False)
class BatchTicket:
    number: int


class InjectedReader:
    """Separate fetch, copy/persist, explicit flush; any uncertainty is terminal.

    Provider.fetch(maximum, nflush=0) -> FetchReply
    Provider.read_span(offset,length) -> exact immutable bytes
    Provider.flush(count) -> integer REMOVED COUNT (not Boolean/zero-success).
    These synchronous injected calls cannot be preempted by Python deadlines.
    This class never claims a provider owns real kernel resources safely.
    """
    def __init__(self,provider,capture,gate,journal,*,ring_size,clock,deadline_ms,max_batches):
        if type(capture) is not SelectiveCapture or type(gate) is not IdentityGate or type(journal) is not PrivateJournal:
            raise ValueError('Explicit capture/gate/journal required')
        if capture.identity!=gate.identity or capture.identity!=journal.identity or capture.abi!=journal.abi:
            raise ValueError('Metadata mismatch')
        integer(ring_size,8192,16*1024*1024)
        if ring_size%64: raise ValueError('Aligned explicit mapping size required')
        integer(deadline_ms,1,2**63-1); integer(max_batches,1,10000)
        if not callable(clock) or any(not callable(getattr(provider,k,None)) for k in ('fetch','read_span','flush')):
            raise ValueError('Explicit injected synchronous provider required')
        self._provider=provider; self._capture=capture; self._gate=gate; self._journal=journal
        self._ring_size=ring_size; self._clock=clock; self._deadline=deadline_ms; self._max_batches=max_batches
        self._thread=threading.current_thread(); self._busy=False; self._failed=False; self._finished=False
        self._pending=None; self._reply=None; self._headers=(); self._ready=False; self._flush_attempted=False
        self._flush_count=None; self._flush_returned=False; self._flushed=False; self._unknown=False
        self._number=0; self._index=0; self._next_offset=None; self._last_time=-1; self._phase='new'; self._seal_returned=False

    @property
    def pending(self): return self._pending
    @property
    def facts(self):
        # No foreign headers, payload, provider repr, or mutable internal dict.
        return {'failed':self._failed,'finished':self._finished,'phase':self._phase,
                'batch_number':self._number,'pending':self._pending is not None,'checkpoint_ready':self._ready,
                'flush_attempted':self._flush_attempted,'flush_returned':self._flush_returned,
                'confirmed_removed_count':self._flush_count,'batch_removal_confirmed':self._flushed,
                'provider_boundary_unknown':self._unknown,'file_seal_returned':self._seal_returned,
                'copied_header_count':len(self._headers),'capture_complete':False}

    @contextmanager
    def _guard(self):
        if threading.current_thread() is not self._thread or self._busy: raise CaptureFault('Wrong/reentrant reader controller')
        if self._failed or self._finished: raise CaptureFault('Reader stopped; no retry/replay')
        self._busy=True
        try: yield
        except BaseException:
            self._failed=True; raise
        finally: self._busy=False

    def _check(self,witness):
        t=self._clock(); integer(t,0,2**63-1)
        if t<self._last_time or t>=self._deadline: raise CaptureFault('Reader absolute deadline/backwards clock')
        self._last_time=t; self._gate.check(witness,t); return t

    def _call(self,name,*args,**kwargs):
        self._phase=name; self._unknown=True
        result=getattr(self._provider,name)(*args,**kwargs)
        # An exception (including lost native return) leaves UNKNOWN and stops.
        self._unknown=False
        return result

    def _ticket(self,ticket):
        if ticket is not self._pending or ticket is None: raise CaptureFault('Current exact batch ticket required')

    def fetch(self,*,witness,maximum):
        with self._guard():
            integer(maximum,1,256); self._check(witness)
            if self._pending is not None or self._number>=self._max_batches: raise CaptureFault('Held batch/batch budget; no fetch')
            self._number+=1; self._pending=BatchTicket(self._number)
            self._ready=False; self._flush_attempted=False; self._flush_count=None; self._flush_returned=False; self._flushed=False
            self._reply=self._call('fetch',maximum,nflush=0)
            self._check(witness)
            r=self._reply
            if type(r) is not FetchReply or type(r.rc) is not int or r.rc!=0 or type(r.offsets) is not tuple or not 1<=len(r.offsets)<=maximum:
                raise CaptureFault('Failed/malformed fetch; partial vector not usable, zero is not EOF')
            headers=[]; spans=[]; expected=self._next_offset
            for offset in r.offsets:
                integer(offset,0,self._ring_size-64)
                if offset%64 or expected is not None and offset!=expected: raise CaptureFault('Noncontiguous/unaligned/stale offset vector')
                self._check(witness)
                raw=self._call('read_span',offset,64)
                if type(raw) is not bytes or len(raw)!=64: raise CaptureFault('Incomplete header copy')
                cap=struct.unpack_from('<I' if self._capture.abi.byteorder=='little' else '>I',raw,36)[0]
                headers.append((offset,raw,cap)); self._headers=tuple(headers)
                end=offset+((64+cap+63)//64)*64
                if end>self._ring_size: raise CaptureFault('Cross-ring record; pre-mmap/wrong mapping unsupported')
                spans.append((offset,end)); expected=end%self._ring_size
            spans.sort()
            if any(a[1]>b[0] for a,b in zip(spans,spans[1:])): raise CaptureFault('Overlapping fetched records')
            self._headers=tuple(headers); self._check(witness); self._phase='held'
            return self._pending

    def persist(self,ticket,*,witness):
        with self._guard():
            self._ticket(ticket); self._check(witness)
            if self._ready or not self._headers: raise CaptureFault('Batch not available for first persistence')
            records=[]
            for offset,raw,cap in self._headers:
                at=self._check(witness); self._index+=1
                selection=self._capture.select(raw,index=self._index,identity=self._capture.identity,at_ms=at)
                if selection is None: continue
                n=min(cap,self._capture.limits.record_payload)
                payload=self._call('read_span',offset+64,n) if n else b''
                at=self._check(witness)
                if type(payload) is not bytes or len(payload)!=n: raise CaptureFault('Short/invalid selected payload')
                records.append(self._capture.commit(selection,payload,identity=self._capture.identity,at_ms=at))
            # Reread headers BEFORE persistence. Equality is not an exclusivity
            # proof; a real provider must also exclude other readers/flushers.
            for offset,raw,_ in self._headers:
                self._check(witness)
                again=self._call('read_span',offset,64)
                if type(again) is not bytes or again!=raw: raise CaptureFault('Invalid or changed mapped-header copy')
            self._check(witness)
            for record in records: self._journal.append(record)
            self._journal.checkpoint(); self._check(witness)
            self._ready=True; self._phase='persisted-not-flushed'
            return len(records)

    def flush(self,ticket,*,witness):
        with self._guard():
            self._ticket(ticket); self._check(witness)
            if not self._ready or self._flush_attempted: raise CaptureFault('Checkpoint required; flush is single-attempt')
            self._flush_attempted=True
            result=self._call('flush',len(self._headers))
            self._flush_returned=True
            if type(result) is not int or not 0<=result<=len(self._headers): raise CaptureFault('Invalid flush return; removed count unknown')
            self._flush_count=result
            if result!=len(self._headers): raise CaptureFault('Short flush; do not retry or consume another batch')
            self._flushed=True
            # Store the observed removal before deadline/identity checks: late
            # success is a fact, not permission to resume a failed stream.
            self._check(witness)
            offset,_,cap=self._headers[-1]; self._next_offset=(offset+((64+cap+63)//64)*64)%self._ring_size
            self._pending=None; self._headers=(); self._ready=False; self._phase='flushed'
            return result

    def finish(self,*,witness,final_stats):
        with self._guard():
            at=self._check(witness)
            if self._pending is not None: raise CaptureFault('Held/unconfirmed batch; no normal finish')
            summary=self._capture.finish(identity=self._capture.identity,at_ms=at,final_stats=final_stats)
            result=self._journal.seal(summary); self._seal_returned=True
            self._check(witness)
            self._finished=True; self._phase='sealed'; return result
