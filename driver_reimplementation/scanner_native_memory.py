"""Explicit ctypes adapter to OUR device-free C library, never a USB backend.

No compile/load on import, no Python callbacks from native threads, no destructor
cleanup. Native registry + process-lifetime library pin protect orphaned native
work. Use recovery=True in BoundedChannel/ScanBridge. Single controlling thread.
"""
from collections import deque
from contextlib import contextmanager
import ctypes as C
from dataclasses import dataclass
import hashlib
from pathlib import Path
import threading
import time
from .scanner_completion import CallTicket,Completion,CancelReply
from .scanner_transport import ClaimResult,ReadResult,WriteResult,CloseResult

ABI=0x4e420001
MAX_BUFFER=65536
MAX_STORAGE=1024*1024
_LIBRARIES={}
_LIVE={}


def monotonic_ms(): return time.monotonic_ns()//1_000_000


def integer(value,low,high,name):
    if type(value) is not int or not low<=value<=high: raise ValueError(f'{name}: integer {low}..{high} required')
    return value


def timeout(value): return min(integer(value,1,3_600_000,'timeout'),30_000)


class NativeError(RuntimeError):
    def __init__(self,operation,code):
        self.operation=operation; self.code=code
        super().__init__(f'{operation}: native code {code}')


class MemoryLibrary:
    """Load only a trusted locally built library. ABI magic is NOT a trust check."""
    def __init__(self,path):
        self.path=Path(path).resolve(strict=True)
        self.sha256=hashlib.sha256(self.path.read_bytes()).hexdigest()
        self.lib=C.CDLL(str(self.path))
        u32,u64,ptr=C.c_uint32,C.c_uint64,C.c_void_p
        signatures={
            'nb_abi':([],u32),'nb_create':([C.POINTER(u64)],C.c_int),
            'nb_claim':([u64,u32],C.c_int),'nb_lease':([u64],C.c_int),
            'nb_bind':([u64,u64,u32,u32],C.c_int),
            'nb_start':([u64,u64,ptr,u32,u32,u64,u32,u32,u32],C.c_int),
            'nb_observe':([u64,u64,u32,C.POINTER(u64),u32],C.c_int),
            'nb_copy':([u64,u64,ptr,u32,C.POINTER(u64)],C.c_int),
            'nb_cancel':([u64,u64],C.c_int),'nb_unblock':([u64,u64],C.c_int),
            'nb_finish':([u64,u64],C.c_int),'nb_stats':([u64,C.POINTER(u64),u32],C.c_int),
            'nb_close':([u64,u32],C.c_int),'nb_forget':([u64],C.c_int),
            'nb_registry_count':([],u64),'nb_wait_empty':([u32],C.c_int)}
        for name,(args,result) in signatures.items():
            f=getattr(self.lib,name); f.argtypes=args; f.restype=result
        if self.lib.nb_abi()!=ABI: raise ValueError('Wrong device-free memory ABI version')

    def wait_empty(self,timeout_ms=5000):
        code=self.lib.nb_wait_empty(timeout(timeout_ms))
        if code: raise NativeError('nb_wait_empty',code)

    @property
    def registered_owners(self): return self.lib.nb_registry_count()


def load_memory_library(path):
    path=Path(path).resolve(strict=True); key=str(path)
    if key not in _LIBRARIES: _LIBRARIES[key]=MemoryLibrary(path)
    lib=_LIBRARIES[key]
    if hashlib.sha256(path.read_bytes()).hexdigest()!=lib.sha256:
        raise ValueError('Library changed since load; start a fresh process, do not hot-replace native code')
    return lib


@dataclass(frozen=True)
class NativeStep:
    data: bytes | None=None       # READ override; feed() is the normal byte stream.
    count: int | str | None='full' # None means unknown, never inferred as zero.
    status: int=0
    hold: bool=False              # Controlled native condition-variable gate.
    honor_cancel: bool=True
    eof: bool=False               # Explicit synthetic EOF, not inferred from zero progress.

    def __post_init__(self):
        if self.data is not None and (type(self.data) is not bytes or len(self.data)>MAX_BUFFER):
            raise ValueError('Bounded immutable synthetic read bytes required')
        if self.count is not None and self.count!='full': integer(self.count,0,MAX_BUFFER+1,'count')
        integer(self.status,0,2**31-1,'status')
        for name in ('hold','honor_cancel','eof'):
            if type(getattr(self,name)) is not bool: raise ValueError(f'{name}: bool required')


@dataclass(frozen=True)
class NativeEvidence:
    ticket: CallTicket
    words: tuple[int,...]
    data: bytes
    # Host completion evidence, NOT an acknowledged scanner-resource release.


@dataclass
class _Binding:
    ticket: CallTicket
    seq: int
    attempted: bool=False
    step: NativeStep | None=None
    final: object | None=None
    evidence: NativeEvidence | None=None
    retired: bool=False


class NativeMemoryBackend:
    """Synthetic bytes processed by native C workers. No device operations.

    Explicit close/dispose only. _LIVE retains objects for interrupted/orphaned
    calls; the C registry independently owns all native pointers. An abandoned
    object is not silently freed/reused. This is not a production USB adapter.
    """
    def __init__(self,library,*,incoming=b''):
        if not isinstance(library,MemoryLibrary): raise TypeError('Explicit trusted MemoryLibrary required')
        if type(incoming) is not bytes or len(incoming)>MAX_STORAGE: raise ValueError('Bounded incoming bytes required')
        self.library=library; self._thread=threading.current_thread(); self._busy=False
        self._id=0; self._handle=object(); self._claimed=False; self._closed=False; self._forgotten=False
        self._faulted=False; self._pending=None; self._seq=0; self._incoming=incoming
        self._scripts={'read':deque(),'write':deque()}; self._history=[]; self._reserved=0; self._stats=(0,0,0,0)
        holder=C.c_uint64()
        try:
            code=self._invoke('nb_create',C.byref(holder))
            if code: raise NativeError('nb_create',code)
        finally:
            # A signal may be delivered after C returns, before Python assigns
            # the return value. Native wrote this holder before returning.
            self._id=holder.value
            if self._id: _LIVE[(id(library),self._id)]=self

    def _invoke(self,name,*args): return getattr(self.library.lib,name)(*args)

    def _check(self,name,*args):
        code=self._invoke(name,*args)
        if code: raise NativeError(name,code)

    @contextmanager
    def _guard(self):
        if threading.current_thread() is not self._thread: raise RuntimeError('Wrong native backend controlling thread')
        if self._busy: raise RuntimeError('Reentrant native backend call')
        self._busy=True
        try: yield
        except (KeyboardInterrupt,SystemExit):
            self._faulted=True
            raise
        finally: self._busy=False

    @property
    def history(self): return tuple(self._history)
    @property
    def pending_ticket(self): return self._pending.ticket if self._pending else None
    @property
    def closed(self): return self._closed

    @property
    def stats(self):
        with self._guard():
            if not self._forgotten:
                values=(C.c_uint64*4)(); self._check('nb_stats',self._id,values,4)
                self._stats=tuple(values)
            return dict(zip(('submissions','reads','writes','cancel_requests'),self._stats))

    def feed(self,data):
        with self._guard():
            if type(data) is not bytes or len(self._incoming)+len(data)>MAX_STORAGE: raise ValueError('Incoming byte budget')
            if self._closed or self._faulted: raise RuntimeError('Backend cannot accept more input')
            self._incoming+=data

    def queue_step(self,kind,step):
        with self._guard():
            if kind not in self._scripts or not isinstance(step,NativeStep): raise ValueError('Read/write NativeStep required')
            if kind=='write' and (step.data is not None or step.eof): raise ValueError('Write step cannot contain read data/EOF')
            queued=[s for q in self._scripts.values() for s in q]
            if len(queued)>=1024 or sum(len(s.data or b'') for s in queued)+len(step.data or b'')>MAX_STORAGE:
                raise ValueError('Finite script budget exceeded')
            if self._closed or self._faulted: raise RuntimeError('Backend cannot accept more steps')
            self._scripts[kind].append(step)

    def claim(self,timeout_ms):
        ms=timeout(timeout_ms)
        with self._guard():
            if self._claimed or self._closed: raise RuntimeError('Single claim only')
            self._claimed=True
            code=self._invoke('nb_claim',self._id,ms)
            lease=self._invoke('nb_lease',self._id)
            if code or lease!=1: self._faulted=True
            return ClaimResult(self._handle if lease else None,True if lease==1 else False if lease==0 else None,
                               settled=True,error=f'native-claim:{code}' if code else None)

    def bind_call(self,ticket):
        with self._guard():
            if not isinstance(ticket,CallTicket) or ticket.handle is not self._handle: raise ValueError('Foreign call ticket')
            if ticket.kind not in self._scripts: raise ValueError('Read/write ticket required')
            integer(ticket.limit,1,MAX_BUFFER,'ticket limit')
            if ticket.kind=='write' and (type(ticket.outgoing) is not bytes or len(ticket.outgoing)!=ticket.limit):
                raise ValueError('Write ticket bytes must exactly match limit')
            if ticket.kind=='read' and ticket.outgoing is not None: raise ValueError('Read ticket has outgoing data')
            if not self._claimed or self._closed or self._faulted: raise RuntimeError('Backend unusable')
            if self._pending and not self._pending.retired: raise RuntimeError('Previous call not retired')
            if len(self._history)>=1024 or self._reserved+ticket.limit>4*MAX_STORAGE:
                raise RuntimeError('Evidence budget exhausted; no silent eviction')
            self._reserved+=ticket.limit
            if self._seq==2**64-1: raise RuntimeError('Native sequence exhausted')
            self._seq+=1
            self._pending=_Binding(ticket,self._seq) # BEFORE crossing C; preserve interrupted binding.
            self._check('nb_bind',self._id,self._seq,0 if ticket.kind=='read' else 1,ticket.limit)

    def _binding(self,ticket):
        if self._closed or self._pending is None or ticket is not self._pending.ticket:
            raise ValueError('Current exact native call ticket required')
        return self._pending

    def _collect(self,p,ms):
        if p.final is None:
            out=(C.c_uint64*10)(); self._check('nb_observe',self._id,p.seq,ms,out,10)
            words=tuple(out)
            if any(words[i] not in (0,1) for i in (0,1,2,4,5,6,8)) or (words[1] and words[3]):
                raise RuntimeError('Malformed native completion flags; keep quarantined')
            if not words[1]: return None
            data=b''; known=words[6]==1 and words[8]==1
            status=words[9] if words[9]<2**63 else words[9]-2**64
            error=('not-submitted' if not words[0] else f'native-status:{status}' if status else None)
            if not known:
                label=f'native-invalid-or-unknown-count:{words[6]}:{words[7]}'
                error=f'{error};{label}' if error else label
            if words[4] and error is None: error='native-observation-deadline'
            if p.ticket.kind=='read' and known and words[0]:
                count=words[7]
                if count>p.ticket.limit: raise RuntimeError('Native read count exceeded bound')
                buf=C.create_string_buffer(max(1,count)); copied=C.c_uint64()
                self._check('nb_copy',self._id,p.seq,buf,count,C.byref(copied))
                if copied.value!=count: raise RuntimeError('Native copy count mismatch')
                data=buf.raw[:count]
            evidence=NativeEvidence(p.ticket,words,data)
            result=(ReadResult(data,eof=bool(words[0] and known and p.step and p.step.eof),settled=True,error=error) if p.ticket.kind=='read'
                    else WriteResult(words[7] if known else None,settled=True,error=error))
            p.evidence=evidence
            p.final=result # Keep immutable Python result BEFORE retiring native data.
        if not self._history or self._history[-1] is not p.evidence:
            self._history.append(p.evidence) # Idempotent after an interrupted append.
        if not p.retired:
            self._check('nb_finish',self._id,p.seq) # Idempotent if interrupted after C already finished.
            p.retired=True
        if p.final.error or (p.ticket.kind=='write' and p.final.count!=p.ticket.limit): self._faulted=True
        return p.final

    def _transfer(self,kind,handle,value,timeout_ms):
        ms=timeout(timeout_ms); end=monotonic_ms()+ms
        with self._guard():
            if self._pending is None: raise RuntimeError('Native backend requires recovery=True and bind_call')
            p=self._binding(self._pending.ticket)
            if handle is not self._handle or kind!=p.ticket.kind or p.attempted: raise ValueError('Wrong/repeated native call')
            if kind=='read':
                if type(value) is not int or value!=p.ticket.limit: raise ValueError('Read limit differs from ticket')
            elif type(value) is not bytes or value!=p.ticket.outgoing: raise ValueError('Write differs from bound bytes')
            p.attempted=True
            step=self._scripts[kind].popleft() if self._scripts[kind] else NativeStep()
            p.step=step
            if kind=='write': data=value
            elif step.data is not None: data=step.data
            else:
                data=self._incoming[:value]; self._incoming=self._incoming[len(data):]
                # Empty finite synthetic stream is explicitly EOF. A scripted
                # empty data=b'' step instead represents zero progress.
                if not data: p.step=NativeStep(count=step.count,status=step.status,hold=step.hold,
                                               honor_cancel=step.honor_cancel,eof=True)
            if len(data)>p.ticket.limit: raise ValueError('Synthetic per-call data exceeds requested limit')
            count=len(data) if step.count=='full' else step.count
            pointer=C.c_char_p(data) if data else None
            self._check('nb_start',self._id,p.seq,pointer,len(data),int(count is not None),count or 0,
                        step.status,int(step.hold),int(step.honor_cancel))
            remaining=end-monotonic_ms()
            final=self._collect(p,min(remaining,30_000)) if remaining>0 else None
            if final is not None: return final
            self._faulted=True
            return ReadResult(b'',settled=False) if kind=='read' else WriteResult(None,settled=False)

    def read(self,handle,max_bytes,timeout_ms): return self._transfer('read',handle,max_bytes,timeout_ms)
    def write(self,handle,data,timeout_ms): return self._transfer('write',handle,data,timeout_ms)

    def reap_call(self,ticket,timeout_ms):
        ms=timeout(timeout_ms)
        with self._guard():
            p=self._binding(ticket); self._faulted=True
            return Completion(ticket,self._collect(p,ms))

    def cancel_call(self,ticket,timeout_ms):
        timeout(timeout_ms)
        with self._guard():
            p=self._binding(ticket); self._faulted=True
            if p.retired: return CancelReply(ticket,False,'already-completed')
            code=self._invoke('nb_cancel',self._id,p.seq)
            return CancelReply(ticket,code==0,None if code==0 else f'native-cancel:{code}')

    def unblock_for_test(self,ticket):
        """Controlled native gate only. Never used automatically as recovery."""
        with self._guard():
            p=self._binding(ticket)
            self._check('nb_unblock',self._id,p.seq)

    def _close(self,ms):
        if self._forgotten: return CloseResult(True)
        if self._pending and not self._pending.retired: raise RuntimeError('Native call requires completion/retirement before close')
        if not self._closed:
            out=(C.c_uint64*4)(); self._check('nb_stats',self._id,out,4); self._stats=tuple(out)
            code=self._invoke('nb_close',self._id,ms)
            lease=self._invoke('nb_lease',self._id)
            if code or lease!=0:
                self._faulted=True
                return CloseResult(False if lease==1 else None,settled=True,error=f'native-close:{code}')
            self._closed=True # Record known closure BEFORE deleting C metadata.
        self._check('nb_forget',self._id); self._forgotten=True
        _LIVE.pop((id(self.library),self._id),None)
        return CloseResult(True)

    def close(self,handle,timeout_ms):
        ms=timeout(timeout_ms)
        with self._guard():
            if handle is not self._handle: raise ValueError('Foreign local handle')
            return self._close(ms)

    def dispose(self,timeout_ms=5000):
        """Explicit local cleanup, also for interrupted/failed claim. Does NOT
        update a quarantined channel's ownership or revive a failed session."""
        ms=timeout(timeout_ms)
        with self._guard(): return self._close(ms)


def retained_backends():
    """Explicit recovery access to pinned Python owners on this controller thread."""
    return tuple(b for b in tuple(_LIVE.values()) if b._thread is threading.current_thread())
