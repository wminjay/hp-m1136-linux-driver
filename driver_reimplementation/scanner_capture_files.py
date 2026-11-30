# SPDX-License-Identifier: GPL-2.0-or-later
"""Exclusive private artifacts for one scan attempt; no device operations.

Local short writes may continue with their known suffix. Files are never
replaced, deleted or reopened for a new attempt. Failed/partial output remains.
The final manifest is a file receipt, not a device completion or retry grant.
"""
from contextlib import contextmanager
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
from . import scanner_capture_profile as full_platen


FILE_BLOCK_BYTES = 65536


def encoded(value):return (json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True)+'\n').encode()


def filesystem_sync():
    if sys.platform != 'linux':
        return None
    sync = getattr(ctypes.CDLL(None, use_errno=True), 'syncfs', None)
    if sync is not None:
        sync.argtypes = [ctypes.c_int]
        sync.restype = ctypes.c_int
    return sync


class CaptureFiles:
    def __init__(self,path,*,full_color=False,full_platen_candidate=False,archive=None):
        self.path=Path(path);self.fd=None;self.journal=None;self.failed=False;self.sealed=False
        self.files={};self.total=0;self.events=0
        self.batching=False
        self.observation_bytes=0
        self.observation_sync=None
        self.observation_sync_checked=False
        self.image_limit=(32 if full_color else 16)*1024*1024
        self.total_limit=(96 if full_color else 64)*1024*1024
        self.entry_limit=20000
        self.event_limit=4*1024*1024
        self.manifest_limit=4*1024*1024
        self.large_gray=(full_platen_candidate or archive is not None) and not full_color
        if full_platen_candidate:
            self.image_limit=full_platen.IMAGE_BYTES
            self.total_limit=full_platen.ARTIFACT_BYTES
            self.entry_limit=full_platen.ARTIFACTS
            self.event_limit=full_platen.EVENT_BYTES
            self.manifest_limit=full_platen.MANIFEST_BYTES
        if archive is not None:
            self.image_limit=archive.image_bytes
            self.total_limit=archive.total_bytes
            self.entry_limit=archive.entries
            self.event_limit=archive.event_bytes
            self.manifest_limit=archive.manifest_bytes
        self.path.mkdir(mode=0o700,parents=False,exist_ok=False)
        try:
            self.fd=os.open(self.path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
            s=os.fstat(self.fd)
            if not(stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700):
                raise ValueError('Private output directory required')
            parent=os.open(self.path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC)
            try:os.fsync(parent)
            finally:os.close(parent)
            self.journal=os.open('events.jsonl',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=self.fd)
            os.fsync(self.fd)
        except BaseException:
            self.close();raise

    def __enter__(self):return self
    def __exit__(self,*args):self.close()

    @contextmanager
    def defer_observations(self):
        """Record observations now, leaving their sync to a batch boundary."""
        if self.batching or self.failed or self.sealed or self.fd is None:
            raise RuntimeError('Artifact writer unavailable for an observation batch')
        try:
            if not self.observation_sync_checked:
                self.observation_sync = filesystem_sync()
                self.observation_sync_checked = True
            self.batching = self.observation_sync is not None
            yield
        except BaseException:
            self.failed = True
            raise
        finally:
            self.batching = False

    def flush_observations(self):
        if self.batching or self.failed or self.sealed or self.fd is None:
            raise RuntimeError('Artifact writer unavailable for syncing observations')
        if not self.observation_bytes:
            return
        try:
            if self.observation_sync(self.fd) != 0:
                error = ctypes.get_errno()
                raise OSError(error, os.strerror(error), self.path)
        except BaseException:
            self.failed = True
            raise
        self.observation_bytes = 0

    def close(self):
        # Drop each known fd before its one close attempt, including exceptions.
        errors=[]
        for name in ('journal','fd'):
            fd=getattr(self,name);setattr(self,name,None)
            if fd is not None:
                try:os.close(fd)
                except BaseException as exc:errors.append(exc)
        if errors:raise errors[0]

    @staticmethod
    def _write(fd,data):
        view=memoryview(data)
        while view:
            n=os.write(fd,view)
            if type(n) is not int or not 0<n<=len(view):raise OSError('Invalid local file write count')
            view=view[n:]

    def put(self,name,data):
        if type(data) is not bytes:raise ValueError('Artifact name/byte budget')
        return self.put_chunks(name,len(data),(data,))

    def put_chunks(self,name,size,chunks):
        if self.failed or self.sealed or self.fd is None:raise RuntimeError('Artifact writer unavailable')
        large_image=name in ('image.ppm','pixels.partial') or (self.large_gray and name=='image.pgm')
        limit=self.image_limit if large_image else (
            self.manifest_limit if name=='manifest.json' else 16*1024*1024)
        if (type(name) is not str or not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.-]{0,100}',name) or
            name=='events.jsonl' or type(size) is not int or len(self.files)>=self.entry_limit or
            not 0<=size<=limit or self.total+size>self.total_limit):raise ValueError('Artifact name/byte budget')
        fd=None
        try:
            fd=os.open(name,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=self.fd)
            written=0;expected=hashlib.sha256()
            for block in chunks:
                if type(block) is not bytes or written+len(block)>size:
                    raise ValueError('Artifact chunk exceeds its declared length')
                self._write(fd,block)
                expected.update(block);written+=len(block)
            if written!=size:raise OSError('Artifact chunks ended early')
            if not self.batching:
                os.fsync(fd)
            s=os.fstat(fd)
            if not(stat.S_ISREG(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o600 and
                   s.st_nlink==1 and s.st_size==size):raise OSError('Artifact metadata changed')
            digest=hashlib.sha256()
            for block in _read_chunks(fd,size):
                digest.update(block)
            if digest.digest()!=expected.digest():raise OSError('Artifact readback differs')
            known=fd;fd=None;os.close(known)
            if not self.batching:
                os.fsync(self.fd)
            else:
                self.observation_bytes+=size
            fact=dict(bytes=size,sha256=digest.hexdigest());self.files[name]=fact;self.total+=size
            return fact
        except BaseException:
            self.failed=True;raise
        finally:
            if fd is not None:os.close(fd)

    def event(self,event,**facts):
        if self.failed or self.sealed or self.journal is None:raise RuntimeError('Event writer unavailable')
        data=encoded(dict(sequence=self.events,event=event,**facts))
        if len(data)>32768 or self.events>=self.entry_limit or os.fstat(self.journal).st_size+len(data)>self.event_limit:
            raise ValueError('Event budget')
        try:
            self._write(self.journal,data)
            if not self.batching:
                os.fsync(self.journal)
            else:
                self.observation_bytes+=len(data)
            self.events += 1
        except BaseException:self.failed=True;raise

    def finish(self,result):
        if self.batching or self.observation_bytes:
            raise RuntimeError('Observation batch must be durable before publishing the receipt')
        self.event('result-candidate',result=result)
        size=os.fstat(self.journal).st_size;digest=hashlib.sha256()
        for block in _read_chunks(self.journal,size):
            digest.update(block)
        if os.fstat(self.journal).st_size!=size:raise OSError('Event journal size changed')
        known=self.journal;self.journal=None;os.close(known)
        self.files['events.jsonl']=dict(bytes=size,sha256=digest.hexdigest())
        self.total+=size
        self.put('result.json',encoded(result))
        manifest=encoded(dict(schema='m1136-scan-artifacts-v1',files=self.files,device_completion_inferred=False))
        receipt=self.put('manifest.json',manifest);self.sealed=True
        return receipt


def _read_chunks(fd,size):
    offset=0
    while offset<size:
        block=os.pread(fd,min(FILE_BLOCK_BYTES,size-offset),offset)
        if not block:raise OSError('Artifact readback ended early')
        yield block
        offset+=len(block)


class PixelSpool:
    """Keep only complete captured rows in a private unnamed temporary file."""
    def __init__(self,files):
        self.files=files
        self.file=tempfile.TemporaryFile(mode='w+b',buffering=0,dir=files.path)
        self.size=0
        self.digest=hashlib.sha256()

    def __enter__(self):return self

    def __exit__(self,*args):self.file.close()

    def append(self,row):
        try:
            if self.size+len(row)>self.files.image_limit:
                raise ValueError('Pixel spool exceeds the image budget')
            self.files._write(self.file.fileno(),row)
            self.digest.update(row);self.size+=len(row)
        except BaseException:
            self.files.failed=True
            raise

    def save(self,name,prefix=b''):
        def chunks():
            yield prefix
            digest=hashlib.sha256()
            for block in _read_chunks(self.file.fileno(),self.size):
                digest.update(block)
                yield block
            if os.fstat(self.file.fileno()).st_size!=self.size or digest.digest()!=self.digest.digest():
                raise OSError('Pixel spool differs from captured rows')
        return self.files.put_chunks(name,len(prefix)+self.size,chunks())
