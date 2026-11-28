"""Borrowed, already-exec'd SYNTHETIC worker proxy; no process/device launcher.
Only bounded byte copies cross IPC. Exclusive ownership of Popen/pipes/waitpid
is required. No kill, automatic restart, source mapping, finalizer or replay.
"""
from contextlib import contextmanager
import os
import io
import select
import struct
import subprocess
import threading
import time
from .scanner_usbmon import Identity,ABI,integer
from .scanner_usbmon_reader import FetchReply
from .scanner_process_worker import Message,WIRE,HELLO,FETCH,READ,FLUSH,RELEASE,encode,header

_LIVE={}

def now(): return time.monotonic_ns()//1000000

class ProcessFault(RuntimeError): pass


class ProcessSimulationProvider:
    def __init__(self,process,identity,abi,*,deadline_ms,call_ms):
        if type(process) is not subprocess.Popen or process.stdin is None or process.stdout is None or process.stderr is not None:
            raise ValueError('Exclusive prestarted unbuffered Popen pipes required; merge/no stderr pipe')
        if type(process.stdin) is not io.FileIO or type(process.stdout) is not io.FileIO:
            raise ValueError('Unbuffered raw pipes required; no hidden buffered bytes')
        if process.returncode is not None or type(process.pid) is not int or process.pid<=0: raise ValueError('Live owned child required')
        if type(identity) is not Identity or identity.serial!='SYNTHETIC-ONLY' or (identity.bus,identity.address)!=(1,7):
            raise ValueError('Only the synthetic fixture identity is supported')
        if type(abi) is not ABI or (abi.byteorder,abi.producer_bits)!=('little',32): raise ValueError('Synthetic little32 ABI required')
        integer(deadline_ms-now(),1,200000); integer(call_ms,1,5000)
        if len(_LIVE)>=32: raise ProcessFault('Retained process budget exhausted')
        self._p=process; self._pid=process.pid; self._deadline=deadline_ms; self._call_ms=call_ms
        self._thread=threading.current_thread(); self._controller_pid=os.getpid(); self._busy=False; self._failed=False; self._ready=False; self._closed=False
        self._sequence=0; self._pending=None; self._rx=bytearray(); self._reply=None; self._late=None; self._late_done=False; self._read_unknown=False
        self._sent=0; self._write_unknown=False; self._control_sent=0; self._control_unknown=False; self._stop=False; self._gate=False
        self._close_attempted=set(); self._close_unknown=False
        self._receipt=None; self._wait_unknown=False; self._reaped=False; self._recovery_deadline=None; self._reaps=0; self._collections=0
        _LIVE[id(self)]=self
        # Retention precedes fd operations. Setup failure does not close/kill.
        try:
            os.set_blocking(self._p.stdin.fileno(),False); os.set_blocking(self._p.stdout.fileno(),False)
        except BaseException:
            self._failed=True; raise

    @property
    def facts(self):
        return {'failed':self._failed,'ready':self._ready,'closed':self._closed,'pending':self._pending,
                'request_bytes_confirmed_lower_bound':self._sent,'write_outcome_unknown':self._write_unknown,
                'control_bytes_confirmed_lower_bound':self._control_sent,'control_write_unknown':self._control_unknown,
                'read_outcome_unknown':self._read_unknown,
                'stop_attempted':self._stop,'exit_receipt':self._receipt,'child_reaped':self._reaped,
                'wait_outcome_unknown':self._wait_unknown,'close_outcome_unknown':self._close_unknown,
                'capture_complete':False,'kernel_reader_release_proved':False}
    @property
    def last_reply(self): return self._reply
    @property
    def late_reply(self): return self._late
    @property
    def diagnostic_prefix(self): return bytes(self._rx)

    @contextmanager
    def _guard(self,recovery=False):
        if os.getpid()!=self._controller_pid or threading.current_thread() is not self._thread or self._busy: raise ProcessFault('Wrong/reentrant process controller')
        if self._closed or (self._failed or self._reaped) and not recovery: raise ProcessFault('Process stream stopped; no retry')
        self._busy=True
        try: yield
        except BaseException:
            self._failed=True; raise
        finally: self._busy=False

    def _until(self): return min(self._deadline,now()+self._call_ms)
    def _check(self,deadline):
        if now()>=deadline: raise ProcessFault('IPC deadline; child completion unknown')

    def _write(self,data,deadline,*,control=False):
        sent='_control_sent' if control else '_sent'
        unknown='_control_unknown' if control else '_write_unknown'
        offset=0
        for _ in range(1024):
            self._check(deadline)
            _,w,_=select.select([], [self._p.stdin.fileno()], [], max(0,(deadline-now())/1000))
            self._check(deadline)
            if not w: continue
            setattr(self,unknown,True)
            try: count=os.write(self._p.stdin.fileno(),data[offset:])
            except BlockingIOError:
                setattr(self,unknown,False); continue
            if type(count) is not int or not 0<count<=len(data)-offset: raise ProcessFault('Invalid IPC write count')
            offset+=count; setattr(self,sent,getattr(self,sent)+count); setattr(self,unknown,False)
            if offset==len(data): return
        raise ProcessFault('IPC write observation budget')

    def _receive(self,deadline):
        if self._read_unknown: raise ProcessFault('Destructive read outcome unknown; no continuation')
        total=WIRE.size
        for _ in range(2048):
            self._check(deadline)
            if len(self._rx)>=WIRE.size:
                seq,op,status,n=header(bytes(self._rx[:WIRE.size])); total=WIRE.size+n
                if len(self._rx)==total:
                    return Message(seq,op,status,bytes(self._rx[WIRE.size:]))
            r,_,_=select.select([self._p.stdout.fileno()],[],[],max(0,(deadline-now())/1000))
            self._check(deadline)
            if not r: continue
            self._read_unknown=True
            try: data=os.read(self._p.stdout.fileno(),total-len(self._rx))
            except BlockingIOError:
                self._read_unknown=False; continue
            if type(data) is not bytes or len(data)>total-len(self._rx): raise ProcessFault('Invalid pipe read result')
            self._rx.extend(data)
            self._read_unknown=False
            if not data: self._late_done=True; raise ProcessFault('Worker EOF; not operation completion')
        raise ProcessFault('IPC read observation budget')

    def ready(self):
        with self._guard():
            if self._ready or self._pending is not None: raise ProcessFault('Handshake single-attempt')
            deadline=self._until(); self._pending=(0,0); reply=self._receive(deadline); self._reply=reply
            if reply!=Message(0,0,0,HELLO): raise ProcessFault('Wrong synthetic worker handshake')
            self._check(deadline); self._ready=True; self._pending=None; self._rx.clear()

    def _rpc(self,op,data):
        if not self._ready or self._pending is not None or self._stop or self._sequence>=4096: raise ProcessFault('Worker unavailable/budget')
        deadline=self._until(); self._check(deadline)
        if select.select([self._p.stdout.fileno()],[],[],0)[0]: raise ProcessFault('Preexisting worker input/EOF before request')
        self._sequence+=1; self._pending=(self._sequence,op); self._sent=0; self._write_unknown=False; self._rx.clear(); self._late_done=False
        self._write(encode(Message(self._sequence,op,0,data)),deadline)
        reply=self._receive(deadline); self._reply=reply
        if (reply.sequence,reply.op)!=self._pending or reply.status: raise ProcessFault('Wrong/failed worker response')
        self._check(deadline); self._pending=None; self._rx.clear()
        return reply.data

    def fetch(self,maximum,*,nflush):
        with self._guard():
            integer(maximum,1,256)
            if type(nflush) is not int or nflush!=0: raise ProcessFault('Never combine fetch with flush')
            raw=self._rpc(FETCH,struct.pack('>I',maximum))
            if not raw or len(raw)%4 or len(raw)>4*maximum: raise ProcessFault('Invalid vector; empty is not EOF')
            return FetchReply(0,struct.unpack('>'+'I'*(len(raw)//4),raw))

    def read_span(self,offset,length):
        with self._guard():
            integer(offset,0,8192); integer(length,0,65536)
            if offset+length>8192: raise ProcessFault('Outside synthetic mapping')
            raw=self._rpc(READ,struct.pack('>II',offset,length))
            if len(raw)!=length: raise ProcessFault('Short source copy; no padding')
            return raw

    def flush(self,count):
        with self._guard():
            integer(count,1,256); raw=self._rpc(FLUSH,struct.pack('>I',count))
            if len(raw)!=4: raise ProcessFault('Malformed removed count')
            actual=struct.unpack('>I',raw)[0]
            if actual>count: raise ProcessFault('Invalid removed count')
            if actual!=count: self._failed=True
            return actual

    def _recovery(self,deadline):
        integer(deadline,1,2**63-1)
        deadline=min(deadline,now()+5000)
        if self._recovery_deadline is None: self._recovery_deadline=deadline
        else: self._recovery_deadline=min(self._recovery_deadline,deadline)
        self._check(self._recovery_deadline); return self._recovery_deadline

    def release_for_test(self,*,deadline_ms):
        with self._guard(True):
            if self._gate or self._pending is None or self._stop: raise ProcessFault('Explicit synthetic gate is single-attempt')
            self._gate=True; self._write(encode(Message(0,RELEASE,0,b'')),self._recovery(deadline_ms),control=True)

    def collect_late(self,*,deadline_ms):
        with self._guard(True):
            if self._read_unknown: raise ProcessFault('Destructive read outcome unknown; process-scope retention required')
            if self._pending is None or self._late_done: raise ProcessFault('No uncollected pending reply')
            if self._collections>=8: raise ProcessFault('Late observation budget exhausted')
            self._collections+=1; deadline=self._recovery(deadline_ms)
            try:
                reply=self._receive(deadline); self._late=reply; self._late_done=True
                if (reply.sequence,reply.op)!=self._pending: raise ProcessFault('Late reply identity mismatch')
                return reply # Evidence only. Never clear failure/pending or feed reader.
            except (ValueError,ProcessFault):
                if self._receipt is not None: self._late_done=True
                raise

    def _close(self,name):
        if self._close_unknown: raise ProcessFault('Close outcome unknown; never retry')
        if name in self._close_attempted: return
        # Unknown precedes even the attempt marker: interruption there must not
        # turn a never-issued close into a confirmed successful close.
        self._close_unknown=True
        self._close_attempted.add(name)
        getattr(self._p,name).close()
        self._close_unknown=False

    def request_stop(self):
        with self._guard(True):
            if self._stop: raise ProcessFault('Stop is single-attempt')
            self._stop=True; self._failed=True; self._close('stdin')
            # EOF is cooperative only; it cannot preempt arbitrary native I/O.

    def observe_exit(self):
        with self._guard(True):
            if self._receipt is not None:
                self._p.returncode=os.waitstatus_to_exitcode(self._receipt[1]); self._reaped=True; return True
            if self._wait_unknown or self._reaps>=128: raise ProcessFault('Unknown wait outcome/observation budget')
            self._reaps+=1; self._wait_unknown=True
            pid,status=os.waitpid(self._pid,os.WNOHANG)
            if pid==0: self._wait_unknown=False; return False
            if pid!=self._pid: raise ProcessFault('Wrong child receipt')
            self._receipt=(pid,status); self._wait_unknown=False
            self._p.returncode=os.waitstatus_to_exitcode(status); self._reaped=True; return True

    def dispose(self):
        if self._closed:
            if os.getpid()!=self._controller_pid or threading.current_thread() is not self._thread: raise ProcessFault('Wrong controller')
            _LIVE.pop(id(self),None); return
        with self._guard(True):
            if not self._reaped or self._pending is not None and not self._late_done: raise ProcessFault('Reap and preserve pending reply before closing')
            if self._read_unknown: raise ProcessFault('Unknown destructive read retained')
            if self._close_unknown: raise ProcessFault('Unknown close outcome retained')
            self._close('stdin'); self._close('stdout'); self._closed=True; _LIVE.pop(id(self),None)


def retained_processes(): return tuple(p for p in tuple(_LIVE.values()) if p._thread is threading.current_thread())
