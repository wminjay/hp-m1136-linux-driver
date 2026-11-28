"""Finite in-memory backend only. No USB, files, sockets, DLLs or threads."""
from collections import deque
from dataclasses import dataclass
from .scanner_transport import ClaimResult,ReadResult,WriteResult,CloseResult


@dataclass
class ManualClock:
    value: int=0
    def __call__(self): return self.value


@dataclass(frozen=True)
class Step:
    result: object
    elapsed_ms: int=0


class ScriptedBackend:
    """Finite scripted faults/durations and a byte stream, for tests only.

    Scripted read results can deliberately violate the backend contract. Normal
    stream reads respect the requested maximum. Empty source explicitly signals
    synthetic EOF; a zero read-size step instead produces a zero-length packet.
    """
    def __init__(self,clock,*,incoming=b'',read_sizes=(),claims=(),reads=(),writes=(),closes=()):
        self.clock=clock
        self.incoming=incoming
        self.offset=0
        self.read_sizes=deque(read_sizes)
        self.scripts={name:deque(values) for name,values in
                      (('claim',claims),('read',reads),('write',writes),('close',closes))}
        self.handle=object()
        self.events=[]

    def _record(self,event):
        if len(self.events)>=10000:
            raise RuntimeError('Synthetic trace budget exceeded')
        self.events.append(event)

    def _result(self,name,default):
        if not self.scripts[name]: return default
        step=self.scripts[name].popleft()
        if isinstance(step,Step):
            self.clock.value+=step.elapsed_ms
            step=step.result
        if isinstance(step,BaseException): raise step
        return step

    def claim(self,timeout_ms):
        self._record(('claim',timeout_ms))
        return self._result('claim',ClaimResult(self.handle,True))

    def read(self,handle,max_bytes,timeout_ms):
        self._record(('read',max_bytes,timeout_ms))
        if handle is not self.handle: raise ValueError('Wrong synthetic handle')
        if self.scripts['read']:
            return self._result('read',None)
        if self.read_sizes:
            size=min(max_bytes,self.read_sizes.popleft())
            if size==0: return ReadResult(b'')
        else:
            size=max_bytes
        if self.offset==len(self.incoming): return ReadResult(b'',eof=True)
        data=self.incoming[self.offset:self.offset+size]
        self.offset+=len(data)
        return ReadResult(data)

    def write(self,handle,data,timeout_ms):
        self._record(('write',data,timeout_ms))
        if handle is not self.handle: raise ValueError('Wrong synthetic handle')
        return self._result('write',WriteResult(len(data)))

    def close(self,handle,timeout_ms):
        self._record(('close',timeout_ms))
        if handle is not self.handle: raise ValueError('Wrong synthetic handle')
        return self._result('close',CloseResult(True))
