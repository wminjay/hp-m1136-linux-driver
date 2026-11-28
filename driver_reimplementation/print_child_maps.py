# SPDX-License-Identifier: GPL-2.0-or-later
"""Bounded, read-only observations of the known gated Linux FAKE child.

Not memory attestation, ELF segment validation, authorization or maintenance.
No process enumeration, memory/environ reads, map_files, ptrace, signals, spawn,
wait or library loading. Only /proc, the retained child's directory, stat/maps
and metadata via its exe magic link. No paths taken from maps are opened.
Requires cooperative procfs/OS, no external reaper or internal-fd mutation.
The public Linux gate build allowlist remains empty pending qualification.
"""
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import platform
import re
import stat

from .print_transaction import _require, _integer, _identity, TransactionFault
from .print_linux_parent import RUNTIME_FILES

MAX_MAPS=65536
MAX_LINES=256
MAX_LINE=1536
MAX_STAT=4096
MAX_READS=64
PAGE=4096
PROFILE='linux-arm32-gated-fake-proc-observations-v1'


@dataclass(frozen=True)
class MappedFile:
    path: str
    device: int
    inode: int
    size: int


def parse_stat(data,*,pid,ppid):
    """Narrow Linux stat profile; comm may contain spaces/parentheses, not LF."""
    _integer(pid,1,2**31-1);_integer(ppid,1,2**31-1)
    _require(type(data) is bytes and 0<len(data)<=MAX_STAT and data.endswith(b'\n') and data.count(b'\n')==1,'Proc stat bound/line')
    prefix=str(pid).encode()+b' (';end=data.rfind(b') ')
    _require(data.startswith(prefix) and end>=len(prefix),'Proc stat pid/comm')
    comm=data[len(prefix):end]
    _require(0<len(comm)<=64 and all(32<=v<=126 for v in comm),'Proc comm profile')
    fields=data[end+2:-1].split(b' ')
    _require(len(fields)==50 and fields[0] in (b'R',b'S'),'Proc stat layout or non-running child')
    _require(all(re.fullmatch(rb'-?[0-9]{1,20}',v) for v in fields[1:]),'Proc numeric fields')
    _require(int(fields[1])==ppid and int(fields[17])==1,'Own single-threaded child required')
    start=int(fields[19]);_integer(start,1,2**64-1)
    # CPU counters, state R/S and other volatile fields are deliberately omitted.
    return dict(pid=pid,ppid=ppid,start_ticks=start,threads=1)


def assess_maps(data,expected):
    """Selected map records only. Expected identities come from verified files.

    Does not compare mapped memory with file bytes, PT_LOAD ranges or page
    contents. Unknown mappings are refusals, not automatic allowlist additions.
    """
    _require(type(expected) is tuple and len(expected)==3 and all(type(f) is MappedFile for f in expected),'Three fixed file roles')
    by_path={}
    identities=set()
    for f in expected:
        _require(type(f.path) is str and f.path.startswith('/') and len(f.path)<=1024 and
                 all(33<=ord(c)<=126 and c!='\\' for c in f.path) and str(Path(f.path))==f.path and
                 '..' not in Path(f.path).parts,'Unambiguous expected path')
        _integer(f.device,0,2**64-1);_integer(f.inode,1,2**64-1);_integer(f.size,1,16*1024*1024)
        identity=(os.major(f.device),os.minor(f.device),f.inode)
        _require(f.path not in by_path and identity not in identities,'Distinct mapped files')
        by_path[f.path]=f;identities.add(identity)
    _require(type(data) is bytes and 0<len(data)<=MAX_MAPS and data.endswith(b'\n'),'Maps byte/EOF bound')
    lines=data[:-1].split(b'\n');_require(0<len(lines)<=MAX_LINES,'Maps line bound')
    counts={f.path:0 for f in expected};executable=set();offset_zero=set();special=set();previous=0
    pattern=rb'([0-9a-f]{1,8})-([0-9a-f]{1,8}) ([r-][w-][x-][ps]) ([0-9a-f]{1,16}) ([0-9a-f]{1,8}):([0-9a-f]{1,8}) ([0-9]{1,20})(?: +([^\n]*))?'
    for line in lines:
        _require(0<len(line)<=MAX_LINE,'Maps row bound')
        match=re.fullmatch(pattern,line);_require(match is not None,'Maps row grammar')
        lo,hi,perms,offset,major,minor,inode,path=match.groups()
        lo,hi,offset,major,minor,inode=(int(lo,16),int(hi,16),int(offset,16),int(major,16),int(minor,16),int(inode))
        _require(0<lo<hi<=2**32 and lo>=previous and lo%PAGE==hi%PAGE==offset%PAGE==0,'Maps ranges/order/alignment')
        previous=hi
        _require(path is None or all(32<=c<=126 for c in path),'Maps path encoding')
        name='' if path is None else path.decode('ascii')
        if name in by_path:
            f=by_path[name]
            _require((major,minor,inode)==(os.major(f.device),os.minor(f.device),f.inode),'Mapped file identity differs')
            _require(perms in (b'r--p',b'r-xp',b'rw-p',b'---p'),'File mapping permissions')
            _require(offset+(hi-lo)<=((f.size+PAGE-1)//PAGE)*PAGE,'File mapping outside rounded file size')
            counts[name]+=1
            if offset==0:offset_zero.add(name)
            if b'x' in perms:executable.add(name)
        else:
            _require((major,minor,inode,offset)==(0,0,0,0),'Unexpected file-backed mapping')
            if not name:_require(perms in (b'rw-p',b'r--p',b'---p'),'Anonymous executable/shared mapping')
            else:
                _require(name not in special,'Duplicate special mapping');special.add(name)
                if name=='[vdso]':_require(perms==b'r-xp' and hi-lo<=16*PAGE,'vDSO profile')
                elif name=='[vectors]':_require(lo==0xffff0000 and hi==0xffff1000 and perms in (b'r-xp',b'--xp'),'ARM vectors profile')
                elif name=='[vvar]':_require(perms==b'r--p' and hi-lo<=16*PAGE,'vvar profile')
                elif name in ('[heap]','[stack]'):_require(perms==b'rw-p','Heap/stack profile')
                else:raise TransactionFault('Unknown named mapping')
    _require(all(counts.values()) and executable==set(by_path) and offset_zero==set(by_path),'Missing mapped file role/header/text')
    return dict(profile=PROFILE,maps_sha256=hashlib.sha256(data).hexdigest(),mapping_count=len(lines),
                file_mapping_counts=list(counts.values()),mapped_memory_verified=False,authorization='not-established')


def observe_known_child(owner):
    """Internal controller adapter; uses its tracked fd acquisition/close helpers.

    No caller PID/path/provider argument. Known tokens get one close attempt,
    all remaining tokens are attempted after any close failure, then the parent
    still aborts IPC and waits its known child. Proc pseudo-files use EOF bounds,
    NOT st_size. Repeated snapshots establish observations, not continuous truth.
    """
    owner._active()
    _require(owner._lane=='linux' and platform.system()=='Linux','Linux child observations only')
    _require(owner._spawn_returned and owner._child is not None and owner._child.pid==owner._pid,'Known retained child required')
    pid=_integer(owner._pid,1,2**31-1);ppid=os.getpid();state=owner._channel.status()
    _require(state.ready_packet_and_eof_observed and state.child_pid_reported_by_caller==pid and
             not state.failed and not state.stop_requested and not state.decision_write_attempted,'Only before decision at READY')
    observations=owner._runtime_observations
    _require(type(observations) is dict and set(observations)==set(RUNTIME_FILES),'Fixed runtime observations required')
    image=owner._image_identity
    expected=[MappedFile(str(Path(owner._policy['registry_path'])/'parent-artifacts/backend'),image[0],image[1],image[3])]
    for path,(size,pin) in RUNTIME_FILES.items():
        fact=observations[path];identity=fact['identity']
        _require(fact['sha256']==pin and fact['bytes']==size and identity[3]==size,'Runtime observation changed')
        expected.append(MappedFile(path,identity[0],identity[1],size))
    known=[]
    def acquire(*args,**kwargs):
        token=owner._acquire(os.open,*args,**kwargs);known.append(token);return token
    def proc_identity(info):return (info.st_dev,info.st_ino,info.st_mode,info.st_uid,info.st_gid)
    def directory(token,uid):
        info=os.fstat(token.number)
        _require(stat.S_ISDIR(info.st_mode) and info.st_uid==uid and not info.st_mode&0o022,'Proc directory identity/mode')
        return proc_identity(info)
    flags=os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK
    try:
        root=acquire('/proc',flags|os.O_DIRECTORY);root_id=directory(root,0)
        process=acquire(str(pid),flags|os.O_DIRECTORY,dir_fd=root.number);process_id=directory(process,os.geteuid())
        def stable():
            owner._active()
            _require(directory(root,0)==root_id and directory(process,os.geteuid())==process_id,'Proc directory changed')
            _require(proc_identity(os.stat('/proc',follow_symlinks=False))==root_id and
                     proc_identity(os.stat(str(pid),dir_fd=root.number,follow_symlinks=False))==process_id,'Proc namespace changed')
            _require(_identity(os.fstat(owner._image.number))==image,'Retained image changed')
            # Deliberate stat of this known child's exe magic link; no open/read.
            _require(_identity(os.stat('exe',dir_fd=process.number,follow_symlinks=True))==image,'Child exe metadata differs')
        def read(leaf,maximum):
            token=acquire(leaf,flags,dir_fd=process.number)
            try:
                before=os.fstat(token.number)
                _require(stat.S_ISREG(before.st_mode) and before.st_uid==os.geteuid() and not before.st_mode&0o222,'Proc file profile')
                chunks=[];length=0
                for _ in range(MAX_READS):
                    owner._active();chunk=os.read(token.number,min(4096,maximum+1-length));owner._active()
                    _require(type(chunk) is bytes,'Proc read contract')
                    if not chunk:break
                    chunks.append(chunk);length+=len(chunk);_require(length<=maximum,'Proc byte bound exceeded')
                else:raise TransactionFault('Proc read-call bound exceeded')
                _require(proc_identity(os.fstat(token.number))==proc_identity(before) and
                         proc_identity(os.stat(leaf,dir_fd=process.number,follow_symlinks=False))==proc_identity(before),'Proc file changed')
                return b''.join(chunks)
            finally:owner._close(token)
        stable();first=parse_stat(read('stat',MAX_STAT),pid=pid,ppid=ppid)
        maps=read('maps',MAX_MAPS);facts=assess_maps(maps,tuple(expected));stable()
        _require(read('maps',MAX_MAPS)==maps,'Maps changed between observations')
        _require(parse_stat(read('stat',MAX_STAT),pid=pid,ppid=ppid)==first,'Child lifetime changed')
        stable()
        return dict(**facts,**first,exe_metadata_matches=True,continuous_identity_proven=False,
                    loaded_dependencies_attested=False,production_authorized=False)
    finally:
        failure=None
        for token in reversed(known):
            try:owner._close(token)
            except BaseException as exc:
                if failure is None:failure=exc
        if failure is not None:raise failure
