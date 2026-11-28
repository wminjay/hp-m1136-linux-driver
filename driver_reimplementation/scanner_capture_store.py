"""Private append-only evidence files, NOT a USB capture program.

Real local regular-file I/O only, under a caller-owned private directory fd.
No pathname traversal, replacement, rename, unlink, finalizer, or device access.
Visible write errors stop permanently; unknown write effects are never replayed.
"""
import base64
from contextlib import contextmanager
from dataclasses import asdict,dataclass
import hashlib
import json
import math
import os
import re
import stat
import struct
import threading
import time
from .scanner_usbmon import ABI,Identity,Record,integer,decode_header

MAGIC=b'M1136JNL\x01'
FRAME=struct.Struct('>QI32s')
MAX_FRAME=2*1024*1024
MAX_FILE=64*1024*1024
_LIVE={}


def now(): return time.monotonic_ns()//1000000


def line(value):
    return (json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False)+'\n').encode('ascii')


class StoreFault(RuntimeError): pass


@dataclass
class Descriptor:
    fd: int
    close_attempted: bool=False
    closed: bool=False


def private_fd(fd,directory):
    s=os.fstat(fd)
    kind=stat.S_ISDIR if directory else stat.S_ISREG
    if not kind(s.st_mode) or s.st_uid!=os.geteuid() or stat.S_IMODE(s.st_mode)!=(0o700 if directory else 0o600):
        raise StoreFault('Owned private directory/regular file required')
    if not directory and s.st_nlink!=1: raise StoreFault('Hard-linked evidence refused')
    return s


def encode_record(record):
    return {'kind':'record','index':record.index,'header_base64':base64.b64encode(record.selection.raw_header).decode('ascii'),
            'payload_base64':base64.b64encode(record.payload).decode('ascii'),
            'supplied_length':record.supplied_length,'issues':record.issues}


class PrivateJournal:
    """Explicit create/append/seal/close. No persistence success from file existence.

    Parent must be a stable, exclusively borrowed owned 0700 directory fd.
    Mode checks do NOT defeat same-UID/root attackers or prove absence of ACLs.
    A descriptor close with an uncertain return is NOT retried (fd reuse risk).
    """
    def __init__(self,identity,abi,*,max_bytes,deadline_ms):
        if type(identity) is not Identity or type(abi) is not ABI: raise ValueError('Explicit metadata required')
        integer(max_bytes,16384,MAX_FILE); integer(deadline_ms,1,2**63-1)
        integer(deadline_ms-now(),1,200000)
        self._identity=identity; self._abi=abi; self._max_bytes=max_bytes; self._deadline=deadline_ms
        self._thread=threading.current_thread(); self._busy=False; self._descriptors=[]
        self._parent=None; self._directory=None; self._data=None; self._marker=None
        self._create_attempted=False; self._failed=False; self._closed=False; self._seal_attempted=False
        self._sequence=0; self._chain=b'\0'*32; self._size=0; self._hash=hashlib.sha256()
        self._last_index=0; self._frames=0; self._record_count=0; self._name=None; self._acquisition_uncertain=False
        self._data_sync=False; self._marker_sync=False; self._directory_sync=False
        if len(_LIVE)>=64: raise StoreFault('Retained journal budget exhausted')
        _LIVE[id(self)]=self

    @property
    def identity(self): return self._identity
    @property
    def abi(self): return self._abi
    @property
    def deadline(self): return self._deadline
    @property
    def max_bytes(self): return self._max_bytes

    @contextmanager
    def _guard(self):
        if threading.current_thread() is not self._thread: raise StoreFault('Wrong controlling Thread object')
        if self._busy: raise StoreFault('Reentrant journal operation')
        self._busy=True
        try: yield
        except BaseException:
            self._failed=True; raise
        finally: self._busy=False

    def _time(self):
        if self._closed or self._failed: raise StoreFault('Journal stopped; no write continuation')
        if now()>=self.deadline: raise StoreFault('Journal deadline expired')

    def _own(self,fd):
        d=Descriptor(fd); self._descriptors.append(d); return d

    def _acquire(self,function,*args,**kwargs):
        # Python cannot recover a syscall fd whose return was interrupted before
        # assignment. Retain UNKNOWN; never enumerate/guess or force-close fds.
        self._acquisition_uncertain=True
        descriptor=self._own(function(*args,**kwargs))
        self._acquisition_uncertain=False
        return descriptor

    def _write(self,descriptor,data):
        # Positive regular-file write counts permit a suffix write. This is NOT
        # permission to resume a USB short write. Any visible exception stops.
        offset=0
        for _ in range(64):
            self._time()
            n=os.write(descriptor.fd,data[offset:])
            if type(n) is not int or not 0<n<=len(data)-offset: raise StoreFault('Invalid or zero file write count')
            offset+=n
            if offset==len(data): return
        raise StoreFault('File write-call budget exhausted')

    def _append(self,value):
        payload=line(value)
        if len(payload)>MAX_FRAME: raise StoreFault('Frame bound exceeded')
        prefix=struct.pack('>QI',self._sequence,len(payload))
        chain=hashlib.sha256(self._chain+prefix+payload).digest()
        packet=prefix+chain+payload
        if self._size+len(packet)>self.max_bytes: raise StoreFault('Journal byte budget exhausted')
        self._write(self._data,packet)
        # A lost return/interrupt anywhere here stops all writes; inspect the
        # original file instead of guessing the unconfirmed count or replaying.
        self._hash.update(packet); self._size+=len(packet); self._chain=chain
        self._sequence+=1; self._frames+=1
        self._time()

    def create(self,parent_fd,name):
        with self._guard():
            self._time()
            if self._create_attempted: raise StoreFault('Directory creation is single-attempt')
            if type(name) is not str or re.fullmatch(r'[A-Za-z0-9_-]{1,64}',name) is None: raise ValueError('Single safe component required')
            private_fd(parent_fd,True)
            self._create_attempted=True; self._name=name
            self._parent=self._acquire(os.dup,parent_fd)
            os.mkdir(name,0o700,dir_fd=self._parent.fd)
            flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
            self._directory=self._acquire(os.open,name,flags,dir_fd=self._parent.fd); private_fd(self._directory.fd,True)
            flags=os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC
            self._data=self._acquire(os.open,'events.part',flags,0o600,dir_fd=self._directory.fd); private_fd(self._data.fd,False)
            self._write(self._data,MAGIC); self._hash.update(MAGIC); self._size=len(MAGIC)
            self._append({'kind':'metadata','schema':'m1136-private-journal-v1','identity':asdict(self.identity),
                          'abi':asdict(self.abi),'capture_complete':False})

    def append(self,record):
        with self._guard():
            self._time()
            if self._seal_attempted or self._data is None: raise StoreFault('Journal not writable')
            if type(record) is not Record or record.index<=self._last_index: raise StoreFault('New ordered selected Record required')
            h=decode_header(record.selection.raw_header,self.abi)
            if h!=record.header or (h.bus,h.address)!=(self.identity.bus,self.identity.address) or h.event==ord('@'):
                raise StoreFault('Non-target or inconsistent record refused')
            if len(record.payload)>h.captured: raise StoreFault('Outside-record bytes refused')
            self._append(encode_record(record)); self._last_index=record.index; self._record_count+=1

    def checkpoint(self):
        with self._guard():
            self._time()
            if self._data is None: raise StoreFault('No data file')
            os.fsync(self._data.fd)
            # A new file's data sync alone does not sync its naming directories.
            # Complete these checkpoints before the caller may discard a batch.
            os.fsync(self._directory.fd); os.fsync(self._parent.fd); self._time()
            return self._size

    def seal(self,summary):
        with self._guard():
            self._time()
            if self._seal_attempted or self._data is None: raise StoreFault('Seal is single-attempt')
            if type(summary) is not dict or summary.get('sealed') is not True or summary.get('capture_complete') is not False:
                raise StoreFault('Explicit failed-or-finished capture summary required')
            if type(summary.get('target_records')) is not int or summary['target_records']!=self._record_count:
                raise StoreFault('Capture record count differs from stored records')
            self._seal_attempted=True
            self._append({'kind':'end','summary':summary})
            os.fsync(self._data.fd); self._data_sync=True; self._time()
            s=private_fd(self._data.fd,False)
            if s.st_size!=self._size: raise StoreFault('File size differs from confirmed writes')
            digest=hashlib.sha256(); offset=0
            while offset<self._size:
                self._time(); data=os.pread(self._data.fd,min(65536,self._size-offset),offset)
                if not data: raise StoreFault('Unexpected file EOF during verification')
                digest.update(data); offset+=len(data)
            if digest.digest()!=self._hash.digest(): raise StoreFault('Read-back digest mismatch')
            marker=line({'schema':'m1136-private-seal-v1','bytes':self._size,'sha256':self._hash.hexdigest(),
                         'frames':self._frames,'chain':self._chain.hex(),'capture_complete':False})
            flags=os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC
            self._marker=self._acquire(os.open,'seal.json',flags,0o600,dir_fd=self._directory.fd); private_fd(self._marker.fd,False)
            self._write(self._marker,marker); os.fsync(self._marker.fd); self._marker_sync=True
            os.fsync(self._directory.fd); os.fsync(self._parent.fd); self._directory_sync=True; self._time()
            return self.status()

    def status(self):
        return {'failed':self._failed,'closed':self._closed,'seal_attempted':self._seal_attempted,
                'data_fsync_returned':self._data_sync,'marker_fsync_returned':self._marker_sync,
                'directory_fsync_returned':self._directory_sync,'confirmed_frame_prefix_lower_bound':self._size,
                'descriptor_acquisition_uncertain':self._acquisition_uncertain,
                'uncertain_closes':sum(d.close_attempted and not d.closed for d in self._descriptors),
                'capture_complete':False}

    def close(self):
        """Only close descriptors not previously attempted. Never remove files."""
        with self._guard():
            for d in reversed(self._descriptors):
                if d.closed: continue
                if d.close_attempted: raise StoreFault('Descriptor close outcome unknown; do not retry reused fd')
                d.close_attempted=True; os.close(d.fd); d.closed=True
            if self._acquisition_uncertain: raise StoreFault('Descriptor acquisition outcome unknown; process-scope cleanup required')
            self._closed=True; _LIVE.pop(id(self),None)


def retained_journals():
    return tuple(x for x in tuple(_LIVE.values()) if x._thread is threading.current_thread())


def strict_json(data):
    def pairs(items):
        result={}
        for k,v in items:
            if k in result: raise ValueError('Duplicate JSON key')
            result[k]=v
        return result
    def finite(value):
        result=float(value)
        if not math.isfinite(result): raise ValueError('Nonfinite JSON value')
        return result
    return json.loads(data,object_pairs_hook=pairs,parse_float=finite,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Nonfinite JSON value'))) 


def verify_bytes(data,marker=None):
    """Bounded offline integrity inspection, not durability/authenticity proof.
    Returns offsets/counts only on malformed input, never prints raw payload.
    """
    if type(data) is not bytes or len(data)>MAX_FILE or marker is not None and (type(marker) is not bytes or len(marker)>8192):
        raise ValueError('Bounded immutable artifact bytes required')
    result={'file_consistent':False,'capture_complete':False,'durability':'not-inferable-from-files',
            'verified_frames':0,'verified_prefix_bytes':0,'trailing_bytes':len(data),'reason':'bad-magic'}
    if not data.startswith(MAGIC): return result
    offset=len(MAGIC); seq=0; chain=b'\0'*32; ended=False; metadata=None; record_count=0; last_index=0
    while offset<len(data):
        if len(data)-offset<FRAME.size: result['reason']='partial-frame-header'; break
        number,length,expected=FRAME.unpack_from(data,offset)
        if number!=seq or not 1<=length<=MAX_FRAME: result['reason']='invalid-sequence-or-length'; break
        end=offset+FRAME.size+length
        if end>len(data): result['reason']='partial-frame-payload'; break
        payload=data[offset+FRAME.size:end]
        actual=hashlib.sha256(chain+struct.pack('>QI',number,length)+payload).digest()
        if actual!=expected: result['reason']='frame-digest-mismatch'; break
        try:
            value=strict_json(payload)
            if type(value) is not dict or ended: raise ValueError('Invalid record order')
            if seq==0:
                if value['kind']!='metadata' or value['schema']!='m1136-private-journal-v1' or value['capture_complete'] is not False: raise ValueError()
                identity=Identity(**value['identity']); abi=ABI(**value['abi']); metadata=(identity,abi)
            elif value.get('kind')=='record':
                integer(value['index'],last_index+1,10000000)
                hraw=base64.b64decode(value['header_base64'],validate=True); raw=base64.b64decode(value['payload_base64'],validate=True)
                h=decode_header(hraw,metadata[1])
                if (h.bus,h.address)!=(metadata[0].bus,metadata[0].address) or h.event==ord('@') or len(raw)>h.captured: raise ValueError()
                record_count+=1; last_index=value['index']
            elif value.get('kind')=='end':
                s=value['summary']
                if s['sealed'] is not True or s['capture_complete'] is not False or type(s['target_records']) is not int or s['target_records']!=record_count: raise ValueError()
                ended=True
            else: raise ValueError()
        except (ValueError,TypeError,KeyError,UnicodeError,RecursionError): result['reason']='invalid-frame-content'; break
        offset=end; chain=actual; seq+=1
    else: result['reason']='unsealed'
    result.update(verified_frames=seq,verified_prefix_bytes=offset,trailing_bytes=len(data)-offset)
    if offset!=len(data) or not ended or marker is None: return result
    try:
        m=strict_json(marker)
        valid=(type(m) is dict and m['schema']=='m1136-private-seal-v1' and type(m['bytes']) is int and m['bytes']==len(data)
               and type(m['frames']) is int and m['frames']==seq and m['chain']==chain.hex()
               and m['sha256']==hashlib.sha256(data).hexdigest() and m['capture_complete'] is False)
    except (ValueError,TypeError,KeyError,UnicodeError,RecursionError): valid=False
    result.update(file_consistent=valid,reason='verified-file-bytes-not-capture-proof' if valid else 'invalid-seal')
    return result


def inspect_directory(directory_fd):
    """Read-only inspection of fixed regular filenames below a trusted 0700 fd.

    Refuses symlinks/hardlinks/non-regular entries and observed concurrent edits.
    This is not a sandbox against a hostile process with the SAME uid/root.
    """
    private_fd(directory_fd,True)
    def read_file(name,maximum,optional=False):
        try: before=os.stat(name,dir_fd=directory_fd,follow_symlinks=False)
        except FileNotFoundError:
            if optional: return None
            raise
        if not stat.S_ISREG(before.st_mode) or before.st_nlink!=1 or not 0<=before.st_size<=maximum:
            raise StoreFault('Bounded single-link regular artifact required')
        fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=directory_fd)
        try:
            first=private_fd(fd,False)
            if (first.st_dev,first.st_ino)!=(before.st_dev,before.st_ino): raise StoreFault('Artifact changed during open')
            if first.st_size>maximum: raise StoreFault('Artifact byte bound exceeded')
            blocks=[]; offset=0
            while offset<first.st_size:
                block=os.pread(fd,min(65536,first.st_size-offset),offset)
                if not block: raise StoreFault('Artifact changed/shortened while inspecting')
                blocks.append(block); offset+=len(block)
            after=private_fd(fd,False)
            key=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
            if key(first)!=key(after): raise StoreFault('Concurrent artifact edit observed')
            return b''.join(blocks)
        finally:
            os.close(fd) # Exactly one attempt; a raised close is NOT retried.
    data=read_file('events.part',MAX_FILE)
    marker=read_file('seal.json',8192,True)
    return verify_bytes(data,marker)
