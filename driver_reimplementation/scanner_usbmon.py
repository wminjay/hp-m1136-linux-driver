"""Offline Linux v6.1 usbmon 64-byte record selection and conservative pairing.

NO device/sysfs access, ioctl, mmap, capture, file writes or protocol execution.
Caller must supply copied headers, explicit producer ABI and identity observations.
A zero dropped counter does NOT establish capture completeness (mon_bin_error).
"""
import base64
from contextlib import contextmanager
from dataclasses import asdict,dataclass
import json
import struct
import threading

HEADER_SIZE=64
REFERENCE_COMMIT='830b3c68c1fb1e9176028d02ef86f3cf76aa2476a'


def integer(value,lo,hi):
    if type(value) is not int or not lo<=value<=hi: raise ValueError('Integer outside explicit bounds')
    return value


def text(value,limit):
    if type(value) is not str or not 1<=len(value)<=limit or any(ord(c)<32 for c in value):
        raise ValueError('Invalid bounded metadata text')
    return value


def line(value): return (json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True)+'\n').encode('ascii')


@dataclass(frozen=True)
class ABI:
    byteorder: str
    producer_bits: int
    kernel_release: str
    def __post_init__(self):
        if type(self.byteorder) is not str or self.byteorder not in ('little','big') or type(self.producer_bits) is not int or self.producer_bits not in (32,64):
            raise ValueError('Explicit producer ABI required')
        text(self.kernel_release,128)
    @property
    def layout(self): return struct.Struct(('<' if self.byteorder=='little' else '>')+'QBBBBHBBqiiII8siiII')


@dataclass(frozen=True)
class Identity:
    epoch: str
    generation: str
    bus: int
    address: int
    vid: int
    pid: int
    serial: str
    physical_path: str
    configuration: int
    scan_interface: int
    scan_alternate: int
    scan_in: int
    scan_out: int
    packet_size: int
    descriptor_sha256: str
    def __post_init__(self):
        for s in (self.epoch,self.generation,self.serial,self.physical_path): text(s,256)
        integer(self.bus,1,65535); integer(self.address,1,127)
        integer(self.vid,0,65535); integer(self.pid,0,65535)
        integer(self.configuration,1,255); integer(self.scan_interface,0,255); integer(self.scan_alternate,0,255)
        integer(self.scan_in,0x81,0x8f); integer(self.scan_out,1,15)
        integer(self.packet_size,1,1024)
        if self.packet_size&(self.packet_size-1): raise ValueError('Explicit power-of-two packet size required')
        if type(self.descriptor_sha256) is not str or len(self.descriptor_sha256)!=64 or any(c not in '0123456789abcdef' for c in self.descriptor_sha256):
            raise ValueError('Explicit descriptor snapshot hash required; not authentication')


@dataclass(frozen=True)
class Limits:
    records: int
    encoded_bytes: int
    record_payload: int
    active_urbs: int
    input_headers: int
    duration_ms: int
    def __post_init__(self):
        integer(self.records,1,100000); integer(self.encoded_bytes,16384,64*1024*1024)
        integer(self.record_payload,1,1048576); integer(self.active_urbs,1,4096)
        integer(self.input_headers,1,10000000); integer(self.duration_ms,1,200000)


@dataclass(frozen=True)
class Stats:
    queued: int | None
    dropped: int | None  # DELTA since last successful kernel stats call, not cumulative.
    def __post_init__(self):
        for v in (self.queued,self.dropped):
            if v is not None: integer(v,0,2**32-1)


@dataclass(frozen=True)
class Header:
    urb: int
    event: int
    transfer: int
    endpoint: int
    address: int
    bus: int
    setup_flag: int
    data_flag: int
    seconds: int
    microseconds: int
    status: int
    length: int
    captured: int
    setup_union: bytes
    interval: int
    start_frame: int
    transfer_flags: int
    descriptors: int
    @property
    def incoming(self): return bool(self.endpoint&128)


def decode_header(raw,abi):
    if type(abi) is not ABI or type(raw) is not bytes or len(raw)!=HEADER_SIZE:
        raise ValueError('Exact 64-byte header and explicit ABI required; 48-byte API unsupported')
    return Header(*abi.layout.unpack(raw))


@dataclass(frozen=True,eq=False)
class Selection:
    index: int
    raw_header: bytes
    header: Header


@dataclass(frozen=True)
class Record:
    selection: Selection
    payload: bytes
    supplied_length: int
    issues: tuple
    @property
    def header(self): return self.selection.header
    @property
    def index(self): return self.selection.index


@dataclass(frozen=True)
class Pair:
    occurrence: int
    submission: Record
    terminal: Record
    @property
    def observed_actual(self):
        return self.terminal.header.length if self.terminal.header.event==ord('C') else None


@dataclass(frozen=True)
class Chunk:
    endpoint: int
    submit_index: int
    terminal_index: int
    data: bytes


class CaptureFault(RuntimeError): pass


def inspect_record(selection,payload,abi,maximum):
    """Never preserve bytes outside len_cap; they can be ring padding/other data."""
    if type(payload) is not bytes: raise ValueError('Owned immutable payload bytes required')
    h=selection.header; issues=[]
    if h.event not in (ord('S'),ord('C'),ord('E')): issues.append('unknown-event')
    if h.transfer not in (0,1,2,3): issues.append('unknown-transfer-type')
    if h.endpoint&0x70: issues.append('reserved-endpoint-bits')
    if abi.producer_bits==32 and h.urb>0xffffffff: issues.append('urb-id-exceeds-producer-word')
    if not 0<=h.microseconds<1000000: issues.append('invalid-wallclock-fraction')
    if h.captured>maximum: issues.append('record-payload-limit')
    if len(payload)<h.captured: issues.append('userspace-truncated')
    if len(payload)>h.captured: issues.append('outside-record-bytes-discarded')
    kept=payload[:min(h.captured,maximum)]
    if h.transfer==0:
        # len_cap includes 16-byte descriptors and possibly a sparse buffer;
        # it must NOT be compared directly to actual_length as bulk data.
        issues.append('iso-raw-only')
    elif h.descriptors: issues.append('unexpected-iso-descriptors')
    if h.transfer==2 and h.event==ord('S'):
        if h.setup_flag: issues.append('setup-not-captured')
        elif bool(h.setup_union[0]&128)!=h.incoming: issues.append('control-direction-mismatch')
    elif h.setup_flag!=ord('-'): issues.append('unexpected-setup-flag')
    if h.event==ord('E'):
        if h.captured or h.length or h.data_flag!=ord('E'): issues.append('malformed-error-event')
    elif h.transfer in (1,2,3) and h.event in (ord('S'),ord('C')):
        relevant=(h.event==ord('S') and not h.incoming) or (h.event==ord('C') and h.incoming)
        if relevant:
            if h.data_flag!=0: issues.append('data-not-captured')
            if h.captured!=h.length: issues.append('kernel-truncation-or-length-conflict')
        elif h.captured or h.data_flag!=(ord('<') if h.incoming else ord('>')):
            issues.append('unexpected-data-phase')
    return Record(selection,kept,len(payload),tuple(issues))


class SelectiveCapture:
    """Two-step selection: foreign/filler payload need never be copied.

    Records stay in memory; export returns only filtered target records. This is
    NOT a live recorder. Identity assertions are caller-supplied, not monitoring,
    authentication, or proof against an unobserved same-address re-enumeration.
    """
    def __init__(self,identity,abi,limits,*,started_ms,initial_stats):
        if type(identity) is not Identity or type(abi) is not ABI or type(limits) is not Limits or type(initial_stats) is not Stats:
            raise ValueError('Explicit identity, ABI, limits and initial stats required')
        integer(started_ms,0,2**63-1-limits.duration_ms)
        self._identity=identity; self._abi=abi; self._limits=limits
        self._thread=threading.current_thread(); self._busy=False
        self._last_ms=started_ms; self._deadline=started_ms+limits.duration_ms
        self._index=0; self._pending=None; self._entries=[]; self._pairs=[]
        self._active={}; self._counts={}; self._tainted=set(); self._issues=set()
        self._bytes=0; self._stats=[]; self._closed=False; self._stopped=False
        self._foreign=0; self._filler=0
        self._meta=line({'schema':'m1136-usbmon-selected-v1','reference_commit':REFERENCE_COMMIT,
            'identity':asdict(identity),'producer_abi':asdict(abi),'limits':asdict(limits),
            'source':'caller-supplied offline records; no live capture',
            'capture_completeness':'NOT ESTABLISHED; Linux v6.1 error-loss counter has a blind path'})
        self._bytes=len(self._meta)
        self._add_stats(initial_stats,'initial')
        if initial_stats.queued!=0: self._issues.add('initial-queue-not-known-empty')

    @contextmanager
    def _guard(self):
        if threading.current_thread() is not self._thread: raise CaptureFault('Wrong controlling Thread object')
        if self._busy: raise CaptureFault('Reentrant capture mutation')
        self._busy=True
        try: yield
        except BaseException:
            self._stopped=True; self._issues.add('interrupted-or-invalid-call'); raise
        finally: self._busy=False

    def _check(self,identity,at_ms):
        if self._closed or self._stopped: raise CaptureFault('Collector stopped; no continuation')
        if type(identity) is not Identity or identity!=self.identity:
            self._issues.add('identity-changed-or-unconfirmed'); raise CaptureFault('Identity changed or unconfirmed')
        integer(at_ms,0,2**63-1)
        if at_ms<self._last_ms: self._issues.add('monotonic-clock-backwards'); raise CaptureFault('Invalid monotonic observation')
        self._last_ms=at_ms
        if at_ms>=self._deadline: self._issues.add('capture-deadline'); raise CaptureFault('Capture deadline expired')

    @property
    def identity(self): return self._identity
    @property
    def abi(self): return self._abi
    @property
    def limits(self): return self._limits
    @property
    def records(self): return tuple(record for record,_ in self._entries)
    @property
    def pairs(self): return tuple(self._pairs)
    @property
    def pending(self): return self._pending
    @property
    def issues(self): return tuple(sorted(self._issues))

    def select(self,raw_header,*,index,identity,at_ms):
        with self._guard():
            self._check(identity,at_ms)
            if self._pending is not None: raise CaptureFault('Commit the current selected header first')
            integer(index,1,self.limits.input_headers)
            if index!=self._index+1: self._issues.add('input-index-gap-or-reorder'); raise CaptureFault('Input index gap or reorder')
            if type(raw_header) is not bytes or len(raw_header)!=64: raise CaptureFault('Exact copied 64-byte header required')
            self._index=index
            if raw_header[8]==ord('@'):
                self._filler+=1; return None # Filler body can contain stale non-target bytes.
            # Routing only: no foreign payload decoding, hash, repr or persistence.
            bus=struct.unpack_from('<H' if self.abi.byteorder=='little' else '>H',raw_header,12)[0]
            if (bus,raw_header[11])!=(self.identity.bus,self.identity.address):
                self._foreign+=1; return None
            selected=Selection(index,raw_header,decode_header(raw_header,self.abi)); self._pending=selected
            if len(self._entries)>=self.limits.records: self._issues.add('record-budget'); raise CaptureFault('Record budget exhausted')
            return selected

    def commit(self,selection,payload,*,identity,at_ms):
        with self._guard():
            self._check(identity,at_ms)
            if selection is not self._pending or selection is None: raise CaptureFault('Current exact selection required')
            record=inspect_record(selection,payload,self.abi,self.limits.record_payload)
            encoded=line({'index':record.index,'header_base64':base64.b64encode(selection.raw_header).decode('ascii'),
                          'payload_base64':base64.b64encode(record.payload).decode('ascii'),
                          'supplied_length':record.supplied_length,'issues':record.issues})
            # Reserve a bounded footer. No hidden record eviction or retry.
            if self._bytes+len(encoded)+8192>self.limits.encoded_bytes:
                self._issues.add('encoded-byte-budget'); raise CaptureFault('Encoded evidence budget exhausted')
            self._entries.append((record,encoded)); self._bytes+=len(encoded)
            self._pending=None; self._issues.update(record.issues)
            self._pair(record)
            if 'record-payload-limit' in record.issues: self._stopped=True
            return record

    def feed(self,raw_header,payload,*,index,identity,at_ms):
        selection=self.select(raw_header,index=index,identity=identity,at_ms=at_ms)
        return None if selection is None else self.commit(selection,payload,identity=identity,at_ms=at_ms)

    @staticmethod
    def _pipe(h): return (h.transfer,h.endpoint&15 if h.transfer==2 else h.endpoint)

    def _pair(self,record):
        h=record.header; key=h.urb
        if h.event==ord('S'):
            if key in self._active:
                self._tainted.add(key); self._issues.add('duplicate-live-urb-id'); return
            if len(self._active)>=self.limits.active_urbs:
                self._issues.add('active-urb-budget'); self._stopped=True; return
            if any(self._pipe(r.header)==self._pipe(h) for _,r in self._active.values()):
                self._issues.add('endpoint-concurrency-no-order-proof')
            occurrence=self._counts.get(key,0)+1; self._counts[key]=occurrence
            self._active[key]=(occurrence,record)
        elif h.event in (ord('C'),ord('E')):
            if key not in self._active: self._issues.add('unmatched-terminal'); return
            if key in self._tainted: self._issues.add('ambiguous-terminal'); return
            occurrence,submit=self._active[key]; s=submit.header
            if (h.transfer,h.endpoint)!=(s.transfer,s.endpoint): self._issues.add('terminal-pipe-mismatch'); return
            del self._active[key]; self._pairs.append(Pair(occurrence,submit,record))
            if h.event==ord('E'): self._issues.add('submission-error-no-actual-count')
            elif h.status!=0: self._issues.add('terminal-error-raw-bytes-only')
            elif h.length>s.length: self._issues.add('actual-exceeds-request')
            elif not h.incoming and h.length!=s.length: self._issues.add('short-out-no-concatenation')

    def _add_stats(self,stats,where):
        if type(stats) is not Stats: raise ValueError('Explicit stats observation required')
        if len(self._stats)>=(64 if where=='final' else 63):
            self._issues.add('stats-budget'); raise CaptureFault('Stats observation budget exhausted')
        self._stats.append({'where':where,'index':self._index,**asdict(stats)})
        if stats.dropped is None: self._issues.add('drop-counter-unknown')
        elif stats.dropped: self._issues.add('observed-kernel-drops')
        if stats.queued is None: self._issues.add('queue-count-unknown')

    def stats(self,stats,*,identity,at_ms):
        with self._guard():
            self._check(identity,at_ms); self._add_stats(stats,'interval')

    def finish(self,*,identity,at_ms,final_stats):
        """Explicit sealing, including a failed capture. Never resumes acquisition."""
        with self._guard():
            if self._closed: raise CaptureFault('Already sealed')
            integer(at_ms,0,2**63-1)
            if type(identity) is not Identity or identity!=self.identity: self._issues.add('identity-changed-or-unconfirmed')
            if at_ms<self._last_ms: self._issues.add('monotonic-clock-backwards')
            if at_ms>=self._deadline: self._issues.add('capture-deadline')
            self._add_stats(final_stats,'final')
            if final_stats.queued!=0: self._issues.add('final-queue-not-known-empty')
            if self._pending is not None:
                stored=any(r.selection is self._pending for r,_ in self._entries)
                self._issues.add('selected-record-not-retired' if stored else 'selected-record-not-committed')
            if self._active: self._issues.add('unmatched-submissions')
            self._closed=True
            return self.summary()

    def summary(self):
        observed=self._closed and not self._issues
        return {'sealed':self._closed,'observed_records_consistent':observed,
                'capture_complete':False,'reference_error_loss_counter_blind_path':True,
                'issues':self.issues,'target_records':len(self._entries),'pairs':len(self._pairs),
                'unmatched_submission_ids':len(self._active),'foreign_headers_filtered':self._foreign,'filler_headers_filtered':self._filler,
                'stats':tuple(dict(s) for s in self._stats),
                'dropped_delta_sum':None if any(s['dropped'] is None for s in self._stats) else sum(s['dropped'] for s in self._stats)}

    def export(self):
        if threading.current_thread() is not self._thread or self._busy: raise CaptureFault('Controller-only evidence export')
        if not self._closed: raise CaptureFault('Seal explicitly before exporting evidence')
        # An interrupted/uncommitted target header is evidence, but never includes
        # a foreign header or an invented payload. No automatic commit/replay.
        pending=None if self._pending is None else {'index':self._pending.index,
            'header_base64':base64.b64encode(self._pending.raw_header).decode('ascii'),
            'record_already_stored':any(r.selection is self._pending for r,_ in self._entries)}
        footer=line({'summary':self.summary(),'uncommitted_target':pending})
        size=len(self._meta)+sum(len(encoded) for _,encoded in self._entries)+len(footer)
        if size>self.limits.encoded_bytes: raise CaptureFault('Footer exceeds evidence budget')
        return self._meta+b''.join(encoded for _,encoded in self._entries)+footer

    def scan_chunks(self):
        """Observed-success chunks only; NOT libusb transfers, ASP frames or pixels."""
        if not self._closed or self._issues: raise CaptureFault('Incomplete/ambiguous evidence; no stream extraction')
        chunks=[]
        for pair in sorted(self._pairs,key=lambda p:p.submission.index):
            s,t=pair.submission,pair.terminal; h=t.header
            if h.transfer!=3 or h.endpoint not in (self.identity.scan_out,self.identity.scan_in): continue
            data=t.payload if h.incoming else s.payload[:h.length]
            chunks.append(Chunk(h.endpoint,s.index,t.index,data))
        return tuple(chunks)
