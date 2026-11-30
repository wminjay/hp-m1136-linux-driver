# SPDX-License-Identifier: GPL-2.0-or-later
"""Synchronous native SCAN backend for BoundedChannel/ScanBridge.

Loads only an explicitly pinned library. No implicit claim, defaults, reset,
scan, service changes or retry. Call in an owned process after maintenance.
libusb timeouts are not hard process deadlines. No host cancellation API is
advertised; a synchronous call must return before its buffers are released.
"""
from contextlib import contextmanager
import ctypes as C
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import stat
import threading

from .scanner_transport import ClaimResult,ReadResult,WriteResult,CloseResult

MAX_BYTES=64*1024*1024
MAX_CALLS=65536
USBFS_READ_BLOCK=16*1024
MAX_RESERVED_BYTES=MAX_CALLS*USBFS_READ_BLOCK
_LIBRARIES=[]  # Process-lifetime loads; no unsafe dlclose of native code.
_LIVE={}       # Retain unresolved native ownership/buffers on Python failures.


class Report(C.Structure):
    _fields_=[(name,C.c_int) for name in ('result','native_rc','raw_count','count_known','claim_attempted',
        'claimed','release_attempted','release_returned','release_rc','close_returned','exit_returned')]
    def facts(self):return {name:int(getattr(self,name)) for name,_ in self._fields_}


def integer(value,low,high,label):
    if type(value) is not int or not low<=value<=high:raise ValueError(label)
    return value


class Library:
    """Pinned ordinary-file load, retained until process exit (at most 8)."""
    def __init__(self,path,sha256):
        if len(_LIBRARIES)>=8:raise RuntimeError('Native library load budget')
        if type(sha256) is not str or not re.fullmatch('[0-9a-f]{64}',sha256):raise ValueError('Independent library SHA256 required')
        path=Path(path)
        if not path.is_absolute():raise ValueError('Absolute native library path required')
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC);retained=False
        try:
            before=os.fstat(fd)
            mode=stat.S_IMODE(before.st_mode)
            private=before.st_uid in (0,os.geteuid()) and mode==0o500
            installed=before.st_uid==0 and mode==0o555
            if not (stat.S_ISREG(before.st_mode) and (private or installed) and
                    before.st_nlink==1 and 1024<=before.st_size<=4*1024*1024):
                raise ValueError('Private native library metadata')
            data=os.pread(fd,before.st_size+1,0)
            if len(data)!=before.st_size or hashlib.sha256(data).hexdigest()!=sha256:raise ValueError('Native library hash')
            prefix='/proc/self/fd/' if os.path.isdir('/proc/self/fd') else '/dev/fd/'
            # Keep this fd number reserved for the life of its load. Reusing a
            # /proc/self/fd/N pathname can make dlopen return an older image.
            self._fd=fd;_LIBRARIES.append(self);retained=True
            self.api=C.CDLL(prefix+str(fd),mode=os.RTLD_NOW|os.RTLD_LOCAL)
            after=os.fstat(fd)
            if (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns)!=(
                    after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns):raise ValueError('Native library changed during load')
            pointer=C.POINTER(Report)
            for name,args in {'su_open':[C.c_uint,C.POINTER(C.c_void_p),pointer],
                'su_read':[C.c_void_p,C.c_void_p,C.c_size_t,C.c_uint,pointer],
                'su_write':[C.c_void_p,C.c_void_p,C.c_size_t,C.c_uint,pointer],
                'su_close':[C.c_void_p,pointer],'su_dispose':[C.POINTER(C.c_void_p)]}.items():
                function=getattr(self.api,name);function.argtypes=args;function.restype=C.c_int
            self.sha256=sha256
        finally:
            if not retained:os.close(fd)

    def first_image_reader(self):
        function=getattr(self.api,'su_read_first_image',None)
        if function is None:raise ValueError('Pinned native library lacks the first-image read entry point')
        function.argtypes=[C.c_void_p,C.c_void_p,C.c_size_t,C.c_uint,C.POINTER(Report)]
        function.restype=C.c_int
        return function


@dataclass(frozen=True)
class Evidence:
    operation: str
    result: int
    native: dict
    data: bytes


class LinuxBackend:
    """One native context/channel, one controlling Thread, no cross-use.

    IN requests are rounded to 512-byte USB packets. All returned bytes are
    retained; a logical header read cannot discard its following payload.
    Buffered input prevents OUT until consumed. Zero input never implies EOF.
    The default transfer budget is 64 MiB / 65536 calls. A recorder may
    discard the saved prefix of the evidence without resetting either limit.
    """
    def __init__(self,library,address,*,byte_budget=None,call_budget=None,first_image_ms=0):
        if type(library) is not Library:raise TypeError('Pinned Library required')
        integer(address,1,127,'Fresh device address required')
        if len(_LIVE)>=32:raise RuntimeError('Native backend ownership budget')
        integer(first_image_ms,0,90_000,'First image read limit')
        self._first_image_read=library.first_image_reader() if first_image_ms else None
        self._first_image_ms=first_image_ms
        self.library=library;self.address=address;self._pointer=C.c_void_p();self._handle=object()
        self._thread=threading.current_thread();self._busy=False;self._claimed=False;self._failed=False;self._closed=False
        self._byte_budget=MAX_BYTES if byte_budget is None else integer(
            byte_budget,1,MAX_RESERVED_BYTES,'Native scan byte budget')
        self._call_budget=MAX_CALLS if call_budget is None else integer(call_budget,1,MAX_CALLS,'Native scan call budget')
        self._pending=None;self._spill=b'';self._history=[];self._reserved=0;self._calls=0
        _LIVE[id(self)]=self

    @property
    def history(self):return tuple(self._history)

    def discard_history(self,count):
        """Forget the leading evidence records after the caller has stored them."""
        if threading.current_thread() is not self._thread or self._busy:
            raise RuntimeError('Wrong Thread or reentrant backend call')
        integer(count,0,len(self._history),'Retained native evidence count')
        del self._history[:count]
    @property
    def retained_spill(self):return self._spill
    @property
    def possibly_inflight(self):return self._pending is not None
    @property
    def closed(self):return self._closed

    @contextmanager
    def _guard(self):
        if threading.current_thread() is not self._thread or self._busy:raise RuntimeError('Wrong Thread or reentrant backend call')
        self._busy=True
        try:yield
        except BaseException:
            self._failed=True;raise
        finally:self._busy=False

    def _record(self,operation,code,r,data=b''):
        self._history.append(Evidence(operation,int(code),r.facts(),data))
        self._calls+=1

    def _error(self,code,r):return None if code==0 else 'native:%d;libusb:%d;release:%d'%(code,r.native_rc,r.release_rc)

    def _dispose(self):
        # A known closed C object can be freed even when release reported an
        # error; this does not assert protocol resource release.
        if self._pointer.value and self.library.api.su_dispose(C.byref(self._pointer))!=0:
            raise RuntimeError('Native closed-object disposal failed')

    def claim(self,timeout_ms):
        integer(timeout_ms,1,3600000,'Positive timeout required')
        with self._guard():
            if self._claimed or self._closed or self._failed:raise RuntimeError('Single native claim only')
            self._claimed=True;r=Report();self._pending=(self._pointer,r)
            code=self.library.api.su_open(self.address,C.byref(self._pointer),C.byref(r))
            self._pending=None;self._record('open',code,r)
            if code:
                self._failed=True;self._dispose();self._closed=True;_LIVE.pop(id(self),None)
                return ClaimResult(None,False,error=self._error(code,r))
            if not self._pointer.value or r.claimed!=1:raise RuntimeError('Native claim result inconsistent')
            return ClaimResult(self._handle,True)

    def _check(self,handle):
        if handle is not self._handle or not self._claimed or self._closed:raise ValueError('Current local channel handle required')
        if self._pending is not None:raise RuntimeError('Unresolved native call')

    def _transfer(self,kind,data,timeout):
        r=Report();self._pending=(data,r,self._pointer)
        if kind=='read' and timeout>30_000 and self._first_image_read is not None:
            function,limit=self._first_image_read,self._first_image_ms
        else:
            function,limit=getattr(self.library.api,'su_'+kind),30_000
        code=function(self._pointer,data,len(data),min(timeout,limit),C.byref(r))
        self._pending=None
        known=r.count_known==1 and 0<=r.raw_count<=len(data)
        raw=bytes(data[:r.raw_count]) if kind=='read' and known else b''
        self._record(kind,code,r,raw)
        if code:self._failed=True
        return code,r,raw

    def read(self,handle,max_bytes,timeout_ms):
        integer(max_bytes,1,65536,'Read bound');integer(timeout_ms,1,3600000,'Positive timeout required')
        with self._guard():
            self._check(handle)
            if self._failed:raise RuntimeError('Native backend stopped')
            if self._spill:
                result=self._spill[:max_bytes];self._spill=self._spill[len(result):];return ReadResult(result)
            # Keep each SCAN IN within a single libusb usbfs bulk URB, including
            # on controllers that split larger requests and queue continuations.
            capacity=min(((max_bytes+511)//512)*512,USBFS_READ_BLOCK)
            if self._calls>=self._call_budget or self._reserved+capacity>self._byte_budget:
                self._failed=True;return ReadResult(b'',error='native-evidence-budget')
            self._reserved+=capacity
            code,r,raw=self._transfer('read',(C.c_ubyte*capacity)(),timeout_ms)
            result=raw[:max_bytes];self._spill=raw[len(result):]
            return ReadResult(result,error=self._error(code,r))

    def write(self,handle,data,timeout_ms):
        if type(data) is not bytes or not 1<=len(data)<=65536:raise ValueError('Bounded immutable write required')
        integer(timeout_ms,1,3600000,'Positive timeout required')
        with self._guard():
            self._check(handle)
            if self._failed:raise RuntimeError('Native backend stopped')
            if self._spill:
                self._failed=True;return WriteResult(0,error='pending-input-before-write')
            if self._calls>=self._call_budget or self._reserved+len(data)>self._byte_budget:
                self._failed=True;return WriteResult(0,error='native-evidence-budget')
            self._reserved+=len(data)
            code,r,_=self._transfer('write',(C.c_ubyte*len(data)).from_buffer_copy(data),timeout_ms)
            count=r.raw_count if r.count_known==1 and 0<=r.raw_count<=len(data) else None
            return WriteResult(count,error=self._error(code,r))

    def close(self,handle,timeout_ms):
        integer(timeout_ms,1,3600000,'Positive timeout required')
        with self._guard():
            self._check(handle)
            self._closed=True;r=Report();self._pending=(self._pointer,r)
            code=self.library.api.su_close(self._pointer,C.byref(r))
            self._pending=None;self._record('close',code,r)
            released=code==0 and all(getattr(r,k)==1 for k in ('release_returned','close_returned','exit_returned')) and r.release_rc==0
            self._dispose();_LIVE.pop(id(self),None)
            return CloseResult(released,error=self._error(code,r))
