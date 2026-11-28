"""Explicit ctypes connection to our device-free C async simulator.

NO libusb library, USB open, native-Python callback, automatic compilation or
hardware backend. Native status words and diagnostic buffers remain evidence.
"""
import ctypes as C
from contextlib import contextmanager
from dataclasses import dataclass,replace
from pathlib import Path
import hashlib
import threading
import time
from .scanner_usb_packets import PacketReservoir,BulkRead

ABI=0x53420001
WORDS=24
_LIBRARIES={}
_LOAD_LOCK=threading.Lock()
_LIVE={}
_LINKS={}


def integer(value,lo,hi,name):
    if type(value) is not int or not lo<=value<=hi: raise ValueError(name)
    return value


def timeout(ms): return integer(ms,1,30000,'timeout must be 1..30000 ms')
def now(): return time.monotonic_ns()//1_000_000


class NativeError(RuntimeError):
    def __init__(self,operation,code):
        self.operation=operation; self.code=code
        super().__init__(f'{operation}: native code {code}')


class Library:
    def __init__(self,path):
        self.path=path; self.hash=hashlib.sha256(path.read_bytes()).hexdigest(); self.dll=C.CDLL(str(path))
        u=C.c_uint32; i=C.c_int32; q=C.c_uint64; p=C.c_void_p
        signatures={
            'sb_abi':(u,[]),'sb_registry_count':(u,[]),
            'sb_create':(i,[C.POINTER(q),u,u,u,p,u,i,i,i,i,i,u,u]),
            'sb_submit':(i,[q,u]),'sb_pump':(i,[q,u]),'sb_cancel':(i,[q,u]),
            'sb_ready_for_test':(i,[q]),'sb_snapshot':(i,[q,C.POINTER(C.c_int64),u]),
            'sb_copy':(i,[q,p,u,C.POINTER(u)]),'sb_close':(i,[q]),'sb_forget':(i,[q]),
        }
        self.functions={}
        for name,(result,args) in signatures.items():
            f=getattr(self.dll,name); f.argtypes=args; f.restype=result; self.functions[name]=f
        if self.call('sb_abi')!=ABI: raise ValueError('Wrong device-free async ABI')
    def call(self,name,*args): return self.functions[name](*args)
    def check(self,name,*args):
        rc=self.call(name,*args)
        if rc: raise NativeError(name,rc)


def load_library(path):
    """Trusted self-built path only. Hash/magic are not authentication."""
    path=Path(path).resolve(strict=True)
    with _LOAD_LOCK:
        if path in _LIBRARIES:
            lib=_LIBRARIES[path]
            if hashlib.sha256(path.read_bytes()).hexdigest()!=lib.hash: raise ValueError('Loaded library changed; use a fresh process')
            return lib
        lib=Library(path); _LIBRARIES[path]=lib; return lib


@dataclass(frozen=True)
class Script:
    data: bytes=b''
    status: int=0
    actual: int | None=None
    submit_rc: int=0
    cancel_rc: int=0
    event_rc: int=0
    hold: bool=False
    wait_ms: int=0
    def __post_init__(self):
        if type(self.data) is not bytes or len(self.data)>65536: raise ValueError('Explicit bounded immutable source required')
        for value in (self.status,self.submit_rc,self.cancel_rc,self.event_rc): integer(value,-2**31,2**31-1,'native int32')
        if self.actual is not None: integer(self.actual,-2**31,2**31-1,'native count')
        if type(self.hold) is not bool: raise ValueError('hold must be bool')
        integer(self.wait_ms,0,100,'synthetic event wait')


@dataclass(frozen=True)
class Evidence:
    words: tuple | None
    diagnostic: bytes
    local_fact: str | None=None


class NativeTransfer:
    """One explicit native slot. No finalizer; allocate/submit are single-attempt.
    Native registry and Python retention survive lost return values. collect
    caches immutable bytes before close; close/forget are metadata-idempotent.
    """
    def __init__(self,library,read,logical,packet,script,outgoing=None):
        if type(read) is not bool or type(script) is not Script: raise ValueError('Explicit direction/script required')
        integer(logical,1,65536,'logical length'); PacketReservoir(packet)
        source=script.data if read else outgoing
        if type(source) is not bytes or (not read and (len(source)!=logical or script.data)): raise ValueError('Exact outgoing bytes; no read source on write')
        self.capacity=((logical+packet-1)//packet)*packet if read else logical
        if len(source)>self.capacity: raise ValueError('Source exceeds physical capacity')
        actual=len(source) if script.actual is None else script.actual
        if read and script.status in (0,2,3) and 0<=actual<=self.capacity and actual>len(source): raise ValueError('Cannot attest unprovided read bytes')
        self.library=library; self.read=read; self.logical=logical; self.packet=packet; self.script=script
        self.source=source; self.actual=actual; self.controller=threading.current_thread()
        self.id=0; self._allocate_attempt=False; self._submit_attempt=False; self._busy=False
        self.failed=False; self.closed=False; self.forgotten=False; self.evidence=None

    @contextmanager
    def guard(self):
        if threading.current_thread() is not self.controller: raise RuntimeError('Wrong controlling Thread object')
        if self._busy: raise RuntimeError('Reentrant native transfer operation')
        self._busy=True
        try: yield
        except BaseException:
            self.failed=True; raise
        finally: self._busy=False

    def allocate(self):
        with self.guard():
            if self._allocate_attempt or self.closed or self.evidence is not None: raise RuntimeError('Allocation is single-attempt')
            if len(_LIVE)>=64: raise RuntimeError('Retained transfer budget exhausted')
            self._allocate_attempt=True; _LIVE[id(self)]=self
            out=C.c_uint64(); source=C.create_string_buffer(self.source); s=self.script
            try:
                self.library.check('sb_create',C.byref(out),int(self.read),self.logical,self.packet,source,len(self.source),
                                   s.status,self.actual,s.submit_rc,s.cancel_rc,s.event_rc,int(s.hold),s.wait_ms)
            finally:
                self.id=out.value # C commits this before returning, even if Python receives SIGINT.

    def submit(self,ms):
        timeout(ms)
        with self.guard():
            if not self.id or self._submit_attempt or self.closed or self.evidence is not None: raise RuntimeError('Submission is single-attempt')
            self._submit_attempt=True
            rc=self.library.call('sb_submit',self.id,ms)
            if rc: self.failed=True
            return rc

    def _snapshot(self):
        if not self.id or self.forgotten: raise RuntimeError('No live native metadata')
        words=(C.c_int64*WORDS)(); self.library.check('sb_snapshot',self.id,words,WORDS); w=tuple(words)
        if any(w[i] not in (0,1) for i in (*range(7),19,20,22,23)) or w[14]!=self.logical or w[15]!=self.capacity or w[22]!=int(self.read):
            raise RuntimeError('Malformed native snapshot; retain slot')
        if w[5] and not 0<=w[16]<=self.capacity: raise RuntimeError('Invalid authoritative count')
        return w

    def snapshot(self):
        with self.guard(): return self._snapshot()

    def _collect(self):
        if self.evidence is not None: return self.evidence
        if not self.id:
            fact='no native ID committed; no submission' if self._allocate_attempt else 'allocation not entered; no submission'
            self.evidence=Evidence(None,b'',fact)
            return self.evidence
        w=self._snapshot()
        if not w[4]: return None
        if w[20]: raise RuntimeError('Native closed before diagnostic preservation')
        buf=C.create_string_buffer(self.capacity); n=C.c_uint32()
        self.library.check('sb_copy',self.id,buf,self.capacity,C.byref(n))
        if n.value!=self.capacity: raise RuntimeError('Diagnostic copy size mismatch')
        self.evidence=Evidence(w,bytes(buf.raw[:n.value]))
        if w[6] or w[21]: self.failed=True
        return self.evidence

    def collect(self):
        with self.guard(): return self._collect()

    def pump(self,ms):
        timeout(ms)
        with self.guard():
            if not self.id or self.closed: raise RuntimeError('No active native metadata')
            rc=self.library.call('sb_pump',self.id,ms)
            if rc: self.failed=True
            return rc

    def cancel(self,ms):
        timeout(ms)
        with self.guard():
            if not self.id or self.closed: raise RuntimeError('No active native metadata')
            self.failed=True
            return self.library.call('sb_cancel',self.id,ms)

    def ready_for_test(self):
        with self.guard(): self.library.check('sb_ready_for_test',self.id)

    def close(self):
        with self.guard():
            if self.forgotten:
                _LIVE.pop(id(self),None) # Finish a previously interrupted metadata removal.
                return
            if self._collect() is None: raise RuntimeError('Native I/O not quiescent; keep retained')
            if self.id:
                if not self.closed: self.library.check('sb_close',self.id)
                self.closed=True
                self.library.check('sb_forget',self.id)
            self.closed=True; self.forgotten=True; _LIVE.pop(id(self),None)


def retained_transfers():
    thread=threading.current_thread()
    return tuple(x for x in tuple(_LIVE.values()) if x.controller is thread)


@dataclass(frozen=True)
class Result:
    evidence: Evidence
    packet: object
    data: bytes
    count: int | None
    ok: bool


@dataclass
class Pending:
    transfer: NativeTransfer
    plan: object
    deadline: int
    polls: int=0
    reaps: int=0
    recovery_deadline: int | None=None
    cancel_attempted: bool=False
    receipt: object=None


class PacketLink:
    """One caller-driven synthetic stream. Not a claim/close USB backend.
    16 retained physical records / 1 MiB diagnostic reservation; no eviction.
    Each exchange has <=8 normal observations and <=8 explicit recovery ones.
    No automatic submission, cancel, test-gate release or protocol cleanup.
    """
    def __init__(self,library,packet_size):
        self.reservoir=PacketReservoir(packet_size); self.library=library
        self.controller=threading.current_thread(); self.pending=None; self.failed=False; self.closed=False
        self._busy=False; self._history={}; self._reserved=0; self._last=None
        if len(_LINKS)>=16: raise RuntimeError('Retained stream budget exhausted')
        _LINKS[id(self)]=self

    def stop(self):
        if threading.current_thread() is not self.controller: raise RuntimeError('Wrong controlling Thread object')
        self.failed=True; self.reservoir.content_failed()

    @contextmanager
    def guard(self):
        if threading.current_thread() is not self.controller: raise RuntimeError('Wrong controlling Thread object')
        if self._busy: raise RuntimeError('Reentrant packet link operation')
        self._busy=True
        try: yield
        except BaseException: self.stop(); raise
        finally: self._busy=False

    @property
    def last_result(self):
        return replace(self._last,ok=False) if self.failed and self._last is not None else self._last
    @property
    def history(self): return tuple(self._history.values())

    def _begin(self,read,n,script,ms,outgoing=None):
        timeout(ms)
        if self.closed or self.failed or self.pending is not None: raise RuntimeError('Stream not usable')
        call=NativeTransfer(self.library,read,n,self.reservoir.packet_size,script,outgoing)
        if len(self._history)>=16 or self._reserved+call.capacity>1048576: raise RuntimeError('Evidence budget exhausted; no eviction')
        if read: plan=self.reservoir.plan(n)
        else: self.reservoir.before_write(); plan=None
        self._reserved+=call.capacity; self.pending=Pending(call,plan,now()+ms)
        call.allocate(); rc=call.submit(self._remaining(self.pending.deadline))
        if rc: self.stop()
        return call

    def begin_read(self,n,script,ms):
        with self.guard(): return self._begin(True,n,script,ms)
    def begin_write(self,data,script,ms):
        if type(data) is not bytes: raise ValueError('Immutable outgoing bytes required')
        with self.guard(): return self._begin(False,len(data),script,ms,data)
    def take(self,n):
        with self.guard():
            if self.closed or self.failed: raise RuntimeError('Stream not usable')
            return self.reservoir.take(n)

    @staticmethod
    def _remaining(deadline):
        left=deadline-now()
        if left<=0: raise TimeoutError('Absolute deadline expired; no native call')
        return min(left,30000)

    def _finish(self):
        p=self.pending; call=p.transfer
        if call.failed or now()>=p.deadline: self.stop()
        ev=call.collect()
        if ev is None: return None
        if call.failed or ev.words is None: self.stop()
        if p.plan is not None and ev.words is not None:
            w=ev.words
            if p.receipt is None:
                prior=self.reservoir.last_receipt
                if prior is not None and prior.plan is p.plan: p.receipt=prior
                else:
                    # Preserve raw native count in Evidence; map unavailable count to
                    # -1 (NOT confirmed zero), never infer trust from status alone.
                    actual=w[8] if w[5] else -1
                    error=w[12] or w[21] or (-1 if w[6] else 0)
                    p.receipt=self.reservoir.accept(p.plan,BulkRead(w[7],actual,ev.diagnostic,True,error))
            if not p.receipt.ok: self.stop()
        call.close() # Immutable evidence/packet receipt already saved before any free.
        if now()>=p.deadline: self.stop()
        w=ev.words; data=p.receipt.data if p.receipt is not None else b''
        count=w[16] if w is not None and w[5] else None
        ok=not self.failed and w is not None and not w[6] and not w[21]
        result=Result(ev,p.receipt,data,count,ok)
        self._history[call]=result; self._last=result; self.pending=None
        return result

    def poll(self):
        with self.guard():
            if self.pending is None or self.failed or self.closed: raise RuntimeError('No usable pending exchange')
            p=self.pending
            if p.polls>=8: raise RuntimeError('Observation budget exhausted')
            p.polls+=1
            w=p.transfer.snapshot()
            if not w[4]: p.transfer.pump(self._remaining(p.deadline))
            return self._finish()

    def _recovery_ms(self,ms):
        timeout(ms); p=self.pending
        if p is None or self.closed: raise RuntimeError('No pending native exchange')
        if p.recovery_deadline is None: p.recovery_deadline=now()+ms
        return self._remaining(p.recovery_deadline)

    def reap(self,ms):
        with self.guard():
            self.stop(); left=self._recovery_ms(ms); p=self.pending
            if p.reaps>=8: raise RuntimeError('Recovery observation budget exhausted')
            p.reaps+=1
            if p.transfer.id and not p.transfer.closed and not p.transfer.snapshot()[4]: p.transfer.pump(left)
            return self._finish()

    def cancel(self,ms):
        with self.guard():
            self.stop(); left=self._recovery_ms(ms); p=self.pending
            if p.cancel_attempted: raise RuntimeError('Cancel is single-attempt')
            p.cancel_attempted=True; return p.transfer.cancel(left)

    def close(self):
        with self.guard():
            if self.closed:
                _LINKS.pop(id(self),None) # Already quiescent; no new native operation.
                return
            if self.pending is not None and self._finish() is None: raise RuntimeError('Pending native I/O; close refused')
            self.closed=True; _LINKS.pop(id(self),None)


def retained_links():
    thread=threading.current_thread()
    return tuple(x for x in tuple(_LINKS.values()) if x.controller is thread)
