"""Device-free uevent continuity gate and immutable MFETCH64 batch adapter.

No netlink socket, sysfs, ioctl, mmap or live kernel descriptor is opened.
Immutable copied rings model an exclusively held batch, NOT volatile mmap memory.
"""
from dataclasses import dataclass
import struct
import threading
from .scanner_usbmon import ABI,Identity,SelectiveCapture,CaptureFault,integer


def canonical_devpath(path):
    return (type(path) is str and path.startswith('/devices/') and len(path)<=512
            and all(32<ord(c)<127 for c in path) and all(p not in ('','.', '..') for p in path.split('/')[1:]))


@dataclass(frozen=True,eq=False)
class Witness:
    identity: Identity
    sequence: int
    observed_ms: int
    gate: object


class IdentityGate:
    """Caller supplies full snapshots and kernel datagrams; no live watcher.

    Sequence continuity and origin metadata are checks on supplied evidence,
    not authentication or proof that a receiver observed every kernel event.
    Initial subscription/snapshot races and final drain require a live provider.
    """
    def __init__(self,identity,*,devpath,initial_sequence,max_age_ms):
        if type(identity) is not Identity: raise ValueError('Explicit identity required')
        if not canonical_devpath(devpath):
            raise ValueError('Explicit canonical uevent DEVPATH required')
        integer(initial_sequence,0,2**64-1); integer(max_age_ms,1,30000)
        self._identity=identity; self._devpath=devpath.rstrip('/'); self._max_age=max_age_ms
        self._sequence=initial_sequence; self._failed=False; self._reason=None
        self._thread=threading.current_thread(); self._witness=None; self._last_time=-1

    @property
    def identity(self): return self._identity
    @property
    def devpath(self): return self._devpath
    @property
    def max_age(self): return self._max_age
    @property
    def sequence(self): return self._sequence
    @property
    def failed(self): return self._failed
    @property
    def reason(self): return self._reason

    def _interrupted(self):
        self._failed=True; self._reason=self._reason or 'Interrupted/invalid identity observation'

    def _fail(self,reason):
        self._failed=True; self._reason=self._reason or reason; raise CaptureFault(reason)

    def _target_event(self,path):
        return path==self.devpath or path.startswith(self.devpath+'/') or self.devpath.startswith(path.rstrip('/')+'/')

    def _controller(self):
        if threading.current_thread() is not self._thread: raise CaptureFault('Wrong gate controller')
        if self.failed: raise CaptureFault('Identity gate permanently invalidated')

    def lost(self):
        self._controller(); self._fail('Monitor loss/overflow; identity cannot be confirmed')

    def datagram(self,data,*,sender_port,truncated,receive_error):
        self._controller()
        try:
            if type(sender_port) is not int or sender_port!=0 or type(truncated) is not bool or truncated:
                self._fail('Untrusted/truncated uevent origin')
            # Linux v6.1 netlink_recvmsg does not provide the generic UDP
            # SO_RXQ_OVFL ancillary counter. Do NOT invent such a counter.
            # Zero here means only this supplied receive returned no error.
            if type(receive_error) is not int or receive_error!=0: self._fail('Receiver error or unknown receive outcome')
            if type(data) is not bytes or not 1<=len(data)<=65536 or not data.endswith(b'\0'): self._fail('Malformed uevent envelope')
            parts=data.split(b'\0')
            if len(parts)>128: self._fail('Uevent field budget exceeded')
            lead=parts[0].decode('ascii'); fields={}
            for item in parts[1:]:
                if not item: continue
                key,sep,value=item.partition(b'=')
                if not sep or not key or key in fields: self._fail('Malformed/duplicate uevent field')
                fields[key]=value
            action=fields[b'ACTION'].decode('ascii'); path=fields[b'DEVPATH'].decode('ascii')
            sequence=fields[b'SEQNUM']
            if not sequence or not sequence.isdigit() or len(sequence)>20: self._fail('Invalid uevent sequence')
            seq=int(sequence); integer(seq,1,2**64-1)
            if action not in ('add','remove','change','move','online','offline','bind','unbind') or lead!=action+'@'+path or not canonical_devpath(path):
                self._fail('Inconsistent uevent route')
            if seq!=self.sequence+1: self._fail('Uevent sequence gap/reorder/reset')
            self._sequence=seq
            # Any event on the target, a child interface, or an ancestor topology
            # invalidates; never auto-rearm after remove/add at the same address.
            if self._target_event(path):
                self._fail('Target/topology event requires a new explicitly established epoch')
            # Do not retain another device's path, serial, environment or bytes.
        except (KeyError,UnicodeError,ValueError): self._fail('Malformed uevent fields')
        except BaseException:
            self._interrupted(); raise

    def confirm(self,identity,*,observed_ms,now_ms):
        self._controller()
        try:
            integer(observed_ms,0,2**63-1); integer(now_ms,0,2**63-1)
            if identity!=self.identity or type(identity) is not Identity: self._fail('Identity snapshot changed')
            if now_ms<self._last_time or observed_ms>now_ms or now_ms-observed_ms>self.max_age: self._fail('Stale/backwards identity observation')
            self._last_time=now_ms
            w=Witness(identity,self.sequence,observed_ms,self); self._witness=w; return w
        except BaseException:
            self._interrupted(); raise

    def check(self,witness,now_ms):
        self._controller()
        try:
            integer(now_ms,0,2**63-1)
            if witness is not self._witness or witness.gate is not self: self._fail('Current exact identity witness required')
            if now_ms<self._last_time or now_ms<witness.observed_ms or now_ms-witness.observed_ms>self.max_age:
                self._fail('Identity witness expired/backwards')
            self._last_time=now_ms
        except BaseException:
            self._interrupted(); raise


@dataclass(frozen=True,eq=False)
class CopiedBatch:
    """Synthetic/previously copied immutable ring bytes; never a mmap owner."""
    ring: bytes
    offsets: tuple
    def __post_init__(self):
        if type(self.ring) is not bytes or not 64<=len(self.ring)<=16*1024*1024 or len(self.ring)%64:
            raise ValueError('Bounded immutable aligned ring snapshot required')
        if type(self.offsets) is not tuple or not 1<=len(self.offsets)<=256: raise ValueError('Bounded immutable offset vector required')


class BatchAdapter:
    """One explicit batch, two-pass range validation, no implicit retry/flush.

    A held batch is released only by an explicit exact-token acknowledgement.
    This acknowledgement is LOCAL; it never claims a kernel MFLUSH happened.
    """
    def __init__(self,capture,gate,*,clock):
        if type(capture) is not SelectiveCapture or type(gate) is not IdentityGate or capture.identity!=gate.identity:
            raise ValueError('Matching collector and identity gate required')
        if not callable(clock): raise ValueError('Explicit monotonic clock required')
        self.capture=capture; self.gate=gate; self._clock=clock; self._thread=threading.current_thread()
        self._pending=None; self._failed=False; self._index=0; self._finished_batch=False; self._busy=False

    @property
    def pending(self): return self._pending

    def accept(self,batch,*,witness,copy_payload=None):
        """Optional copier is an offline fault-injection seam, not a native API."""
        if threading.current_thread() is not self._thread or self._busy: raise CaptureFault('Wrong/reentrant batch controller')
        if self._failed or self._pending is not None: raise CaptureFault('Batch adapter stopped or still holding a batch')
        if type(batch) is not CopiedBatch: raise ValueError('Explicit immutable batch required')
        self._busy=True; self._pending=batch; self._finished_batch=False
        try:
            self.gate.check(witness,self._clock())
            order='<' if self.capture.abi.byteorder=='little' else '>'
            headers=[]; spans=[]
            # Validate ALL headers/ranges before any selected payload can be read.
            for offset in batch.offsets:
                integer(offset,0,len(batch.ring)-64)
                if offset%64: raise CaptureFault('Unaligned ring offset')
                raw=batch.ring[offset:offset+64]
                cap=struct.unpack_from(order+'I',raw,36)[0]
                end=offset+((64+cap+63)//64)*64
                if end>len(batch.ring): raise CaptureFault('Record crosses ring end')
                spans.append((offset,end)); headers.append((offset,raw,cap))
            ordered=sorted(spans)
            if any(left[1]>right[0] for left,right in zip(ordered,ordered[1:])): raise CaptureFault('Duplicate/overlapping ring records')
            records=[]
            for offset,raw,cap in headers:
                at_ms=self._clock(); self.gate.check(witness,at_ms)
                self._index+=1
                selected=self.capture.select(raw,index=self._index,identity=witness.identity,at_ms=at_ms)
                if selected is None: continue
                count=min(cap,self.capture.limits.record_payload)
                payload=batch.ring[offset+64:offset+64+count] if copy_payload is None else copy_payload(offset+64,count)
                # Revalidate after copying: invalidation means these bytes must
                # NOT enter the collector or an evidence file.
                at_ms=self._clock(); self.gate.check(witness,at_ms)
                if type(payload) is not bytes or len(payload)!=count: raise CaptureFault('Incomplete/invalid selected payload copy')
                records.append(self.capture.commit(selected,payload,identity=witness.identity,at_ms=at_ms))
            self._finished_batch=True
            return tuple(records)
        except BaseException:
            self._failed=True; raise
        finally: self._busy=False

    def check_current(self,witness):
        if threading.current_thread() is not self._thread or self._busy: raise CaptureFault('Wrong/reentrant batch controller')
        try: self.gate.check(witness,self._clock())
        except BaseException:
            self._failed=True; raise

    def acknowledge_local(self,batch):
        if threading.current_thread() is not self._thread or self._busy: raise CaptureFault('Wrong/reentrant batch controller')
        if batch is not self._pending or not self._finished_batch or self._failed:
            raise CaptureFault('Only an exact completely processed batch can be acknowledged locally')
        self._pending=None; self._finished_batch=False
