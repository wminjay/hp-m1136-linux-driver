# SPDX-License-Identifier: GPL-2.0-or-later
"""Archive ONE pinned, completed zero-transport refusal and create a new epoch.

No action at import, no CLI and NOT an installed privileged helper. This source
is only for a separately authorized isolated sealed-source root invocation.
It does not print, issue a grant, change a service, delete a record or recover
an unknown attempt. The sole accepted case is the preserved 20261126-023634
refusal. A failure after reservation leaves its marker/archive; never retry or
repair an uncertain mutation. Read-only validation cannot authorize execution.
The caller must observe actual process wait0 before preparing a new operation.
"""
from contextlib import ExitStack
import ctypes
import hashlib
import json
import os
import re
import stat
import struct
import time

GRANT_SHA='39644bb8051b398f76acc88ecc5afca518020da2fcb7712593a119525ac7a166'
CAPSULE_SHA='519bf13c5d84bf7ee397689e2b3916a00a5e4a11ec65ea0d3eaa5c815ec4940f'
SCOPE_SHA='a68f098736ccc0285f77382a9fe297637d0cb22e2958c4414b3173a8ffd9e68c'
OLD_DEV,OLD_INO=45826,131774
ARCHIVE='attempt-'+GRANT_SHA
MARKER='renew.once'
STAMP=struct.Struct('>8sQQ')
GRANT=struct.Struct('>16s32s32s32s32s32sIIQQQQQ32x')
PACKET=struct.Struct('>16sB7xIIQQ32s32s32s32s16x')
ANCHOR_FILES={
    'registry.id':(24,0,0o444,'acfea5aada7d4cfb530fdfe919ddbd95338af7bef036f039d1b73f7663e33951'),
    'approval':(256,0,0o444,GRANT_SHA),
    'window.once':(6866,0,0o600,'66be1b6ec5ac06011c704a83da3b77366aed011d0d4eb6819f5aa1b21c58d95a'),
}
REGISTRY_FILES={
    'parent.once':(68,1000,0o600,'0f72b5751450abf76dc3de37c6f24a07322fe47ee66a82ebc50c0a507f15576d'),
    'parent.control':(5208,1000,0o600,'d24c81d07bac95e49c09293e2cacee87e8a7f847c68375ac395dff5e5fa4e91a'),
    'admission.intent':(192,1000,0o600,'c6ee21eda1e8067432651c062b9a69301f2ef2f125ccddb4feba3d37641b6e5a'),
}


class RenewalFault(ValueError):
    pass


def need(value,why):
    if not value:raise RenewalFault(why)


def encoded(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')


def case_bytes():
    """Review data only; neither its digest nor encoding confers authority."""
    return encoded(dict(schema='m1136-known-denial-renewal-v1',old_registry=dict(dev=OLD_DEV,ino=OLD_INO),
        anchor_files=ANCHOR_FILES,registry_files=REGISTRY_FILES,archive=ARCHIVE,
        classification='known-admission-denial',preserve='rename-no-replace-all-records',
        new_registry='uid1000-gid1000-mode0700-fresh-inode',attempts=1,
        services='no-actions',device='no-open',retry='never-after-unknown'))


def no_replace_function():
    """Linux renameat2(RENAME_NOREPLACE), with no replace-capable fallback."""
    libc=ctypes.CDLL(None,use_errno=True)
    fn=libc.renameat2
    fn.argtypes=(ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint)
    fn.restype=ctypes.c_int
    def move(source,name,target):
        need(name in ('registry','registry.id','approval','window.once',MARKER),'fixed move leaf')
        if fn(source,name.encode('ascii'),target,name.encode('ascii'),1):
            error=ctypes.get_errno();raise OSError(error,'fixed no-replace archive move')
    return move


def identity(s):
    return (s.st_dev,s.st_ino,s.st_mode,s.st_uid,s.st_gid,s.st_nlink,s.st_size,s.st_mtime_ns,s.st_ctime_ns)


def chain(data):
    previous=bytes(32);frames=[]
    for index,line in enumerate(data.splitlines()):
        row=json.loads(line)
        need(type(row) is dict and encoded(row)==line and type(row.get('sequence')) is int and row['sequence']==index and
             row.get('previous_sha256')==previous.hex(),'completed journal chain')
        frames.append(row);previous=hashlib.sha256(line).digest()
    return frames


def check_case(anchor_data,registry_data):
    root=chain(anchor_data['window.once']);parent=chain(registry_data['parent.control'])
    need(len(root)==19 and root[0]['event']=='window-begin' and root[-1]['event']=='window-finished' and
         root[0]['facts']['scope_sha256']==SCOPE_SHA and root[0]['facts']['capsule_sha256']==CAPSULE_SHA and
         root[0]['facts']['parent_pid']==2907 and root[0]['facts']['child_pid']==2920 and
         root[-1]['facts']['classification']=='known-admission-denial','completed protected refusal')
    clean=[r for r in root if r['event']=='known-child-cleanup']
    need(len(clean)==1 and clean[0]['facts']['classification']=='known-admission-denial' and clean[0]['facts']['parent_wait']==2,
         'known child refusal/cleanup')
    before=root[0]['facts']['units'];after=root[-1]['facts']['units']
    need(set(before)==set(after)=={'cups.socket','cups.path','cups.service','airsaned.service'} and
         all(before[n]['ActiveState']==after[n]['ActiveState']=='active' for n in before),'recorded active set restoration')
    need(len(parent)==11 and parent[-1]['event']=='finished' and parent[-1]['details']['root_wait']==0 and
         parent[8]['event']=='child-wait-return' and parent[8]['details']['returncode']==2 and
         parent[3]['details']['runtime']['start_ticks']==22688414,'actual parent terminal records')
    grant=GRANT.unpack(anchor_data['approval'])
    need(GRANT.pack(*grant)==anchor_data['approval'] and grant[0]==b'M1136APPROVAL1\0\0' and
         grant[1].hex()==CAPSULE_SHA and grant[4].hex()==SCOPE_SHA and grant[6:9]==(2907,1000,22687755) and
         grant[11:]==(OLD_DEV,OLD_INO) and 0<grant[9]<grant[10] and grant[10]-grant[9]<=120_000_000_000,'old grant binding')
    packet=PACKET.unpack(registry_data['admission.intent'])
    need(PACKET.pack(*packet)==registry_data['admission.intent'] and packet[0]==b'M1136FIRSTGATE1\0' and
         packet[1:6]==(2,2920,2907,OLD_DEV,OLD_INO) and packet[6:8]==(grant[1],grant[3]) and
         packet[8].hex()==GRANT_SHA and packet[9]==grant[4],'old decision binding')
    need(anchor_data['registry.id']==STAMP.pack(b'M1136R1\0',OLD_DEV,OLD_INO),'old stamp binding')
    return grant


def retired_process(pid,start):
    """Metadata only; never signal, wait for, or acquire an enumerated process."""
    try:
        with open('/proc/%d/stat'%pid,'rb') as stream:data=stream.read(4097)
    except FileNotFoundError:return
    split=data.rfind(b') ')
    need(0<len(data)<=4096 and data.startswith(str(pid).encode()+b' (') and split>0 and data.endswith(b'\n'),'retired process metadata')
    fields=data[split+2:-1].split(b' ')
    need(len(fields)==50 and fields[19].isdigit() and int(fields[19])!=start,'original process still present')


def retirement(grant):
    with open('/proc/sys/kernel/random/boot_id','rb') as stream:boot=stream.read(38)
    need(re.fullmatch(rb'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\n',boot),'current boot metadata')
    if hashlib.sha256(boot[:-1]).digest()==grant[5]:
        need(time.clock_gettime_ns(time.CLOCK_BOOTTIME)>=grant[10],'old grant has not expired')
        retired_process(2907,22687755);retired_process(2920,22688414)


def renew(*,reviewed_case_sha256):
    """One externally authorized administration action; no call in review mode."""
    u=os.uname()
    need((u.sysname,u.nodename,u.machine,os.getuid(),os.geteuid(),os.getgid(),os.getegid())==
         ('Linux','printpi','armv6l',0,0,0,0),'isolated root printpi renewal required')
    need(type(reviewed_case_sha256) is str and hashlib.sha256(case_bytes()).hexdigest()==reviewed_case_sha256,'independently reviewed fixed case')
    move=no_replace_function()  # resolve support BEFORE consuming anything
    flags=os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC
    with ExitStack() as stack:
        def retain(fd):
            token=[fd]
            def close():
                if token:
                    held=token.pop();os.close(held)
            stack.callback(close);return fd,close
        def directory(name,parent,owner):
            fd,close=retain(os.open(name,flags|os.O_DIRECTORY,dir_fd=parent));s=os.fstat(fd)
            need(stat.S_ISDIR(s.st_mode) and s.st_nlink>0,'fixed directory')
            need(os.path.samestat(s,os.stat(name,dir_fd=parent,follow_symlinks=False)),'directory replaced before open')
            if owner is None:need(s.st_uid==0 and not s.st_mode&0o022,'trusted ancestor')
            else:need((s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))==owner,'fixed directory owner/mode')
            return fd,s,close
        def read_fixed(parent,name,spec):
            size,uid,mode,pin=spec;s=os.stat(name,dir_fd=parent,follow_symlinks=False)
            need(stat.S_ISREG(s.st_mode) and (s.st_size,s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode),s.st_nlink)==
                 (size,uid,uid,mode,1),'pinned record metadata')
            fd,close=retain(os.open(name,flags|os.O_NONBLOCK,dir_fd=parent))
            try:
                need(identity(os.fstat(fd))==identity(s),'pinned record replaced')
                data=os.pread(fd,size+1,0)
                need(len(data)==size and hashlib.sha256(data).hexdigest()==pin and
                     identity(os.fstat(fd))==identity(s)==identity(os.stat(name,dir_fd=parent,follow_symlinks=False)),'pinned record changed')
                return data,s
            finally:close()
        ancestors=[];parent=None
        for name in ('/','var','lib'):
            previous=parent;parent,s,_=directory(name,parent,None);ancestors.append((name,previous,parent,s,None))
        anchor,a,_=directory('m1136-first-page',parent,(0,0,0o755))
        root,r,close_root=directory('registry',anchor,(1000,1000,0o700))
        need((r.st_dev,r.st_ino)==(OLD_DEV,OLD_INO),'only the known old registry')
        archive=None;ar=None
        def trusted():
            for name,up,fd,s,owner in (*ancestors,('m1136-first-page',parent,anchor,a,(0,0,0o755))):
                for current in (os.fstat(fd),os.stat(name,dir_fd=up,follow_symlinks=False)):
                    need(os.path.samestat(s,current) and stat.S_ISDIR(current.st_mode) and current.st_nlink>0,'fixed ancestor changed')
                    if owner is None:need(current.st_uid==0 and not current.st_mode&0o022,'ancestor became untrusted')
                    else:need((current.st_uid,current.st_gid,stat.S_IMODE(current.st_mode))==owner,'anchor metadata changed')
            if archive is not None:
                for current in (os.fstat(archive),os.stat(ARCHIVE,dir_fd=anchor,follow_symlinks=False)):
                    need(os.path.samestat(ar,current) and stat.S_ISDIR(current.st_mode) and current.st_nlink>0 and
                         (current.st_uid,current.st_gid,stat.S_IMODE(current.st_mode))==(0,0,0o700),'archive name/metadata changed')
        def old_records():
            trusted()
            need(set(os.listdir(anchor))=={'registry',*ANCHOR_FILES} and set(os.listdir(root))==set(REGISTRY_FILES),'unexpected or consumed namespace')
            need(os.path.samestat(r,os.stat('registry',dir_fd=anchor,follow_symlinks=False)),'old registry replaced')
            aa={n:read_fixed(anchor,n,s)[0] for n,s in ANCHOR_FILES.items()}
            rr={n:read_fixed(root,n,s)[0] for n,s in REGISTRY_FILES.items()}
            return check_case(aa,rr)
        grant=old_records();retirement(grant);old_records()
        marker,close_marker=retain(os.open(MARKER,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=anchor))
        marker_identity=os.fstat(marker)
        need((marker_identity.st_uid,marker_identity.st_gid,stat.S_IMODE(marker_identity.st_mode),marker_identity.st_nlink,marker_identity.st_size)==
             (0,0,0o600,1,0),'exclusive renewal intent')
        intent=encoded(dict(event='renew-intent',case_sha256=reviewed_case_sha256,archive=ARCHIVE))+b'\n'
        need(os.write(marker,intent)==len(intent) and os.pread(marker,len(intent)+1,0)==intent,'short renewal intent; consumed')
        os.fsync(marker);os.fsync(anchor)
        need(os.path.samestat(marker_identity,os.fstat(marker)) and
             identity(os.fstat(marker))==identity(os.stat(MARKER,dir_fd=anchor,follow_symlinks=False)),'renewal intent replaced')
        retirement(grant);trusted()
        os.mkdir(ARCHIVE,0o700,dir_fd=anchor)
        archive,ar,close_archive=directory(ARCHIVE,anchor,(0,0,0o700));os.fsync(archive);os.fsync(anchor)
        need(not os.listdir(archive),'new archive is not empty')
        for name in ('registry',*ANCHOR_FILES):
            trusted();move(anchor,name,archive);os.fsync(anchor);os.fsync(archive)
        need(os.path.samestat(r,os.stat('registry',dir_fd=archive,follow_symlinks=False)),'archived registry inode changed')
        for name,spec in ANCHOR_FILES.items():read_fixed(archive,name,spec)
        for name,spec in REGISTRY_FILES.items():read_fixed(root,name,spec)
        need(set(os.listdir(root))==set(REGISTRY_FILES),'archived records changed')
        close_root()
        os.mkdir('registry',0o700,dir_fd=anchor)
        new,n,close_new=directory('registry',anchor,(0,0,0o700))
        need(n.st_dev==r.st_dev and n.st_ino!=r.st_ino,'fresh registry must have a distinct inode on the same filesystem')
        os.fchown(new,1000,1000);os.fsync(new);os.fsync(anchor)
        need(not os.listdir(new) and (os.fstat(new).st_uid,os.fstat(new).st_gid,stat.S_IMODE(os.fstat(new).st_mode))==(1000,1000,0o700),'fresh empty registry metadata')
        stamp=STAMP.pack(b'M1136R1\0',n.st_dev,n.st_ino)
        fd,close_stamp=retain(os.open('registry.id',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=anchor))
        need(os.write(fd,stamp)==len(stamp) and os.pread(fd,len(stamp)+1,0)==stamp,'new stamp write/readback')
        os.fchmod(fd,0o444);os.fsync(fd);os.fsync(anchor);close_stamp()
        read_fixed(anchor,'registry.id',(24,0,0o444,hashlib.sha256(stamp).hexdigest()))
        close_new()
        complete=encoded(dict(event='renew-complete',case_sha256=reviewed_case_sha256,new_registry_dev=n.st_dev,new_registry_ino=n.st_ino))+b'\n'
        need(os.write(marker,complete)==len(complete) and os.pread(marker,len(intent)+len(complete)+1,0)==intent+complete,'renewal completion record')
        os.fsync(marker);os.fsync(anchor)
        completed_marker=os.fstat(marker)
        need(os.path.samestat(marker_identity,completed_marker) and
             identity(completed_marker)==identity(os.stat(MARKER,dir_fd=anchor,follow_symlinks=False)),'completion marker replaced')
        close_marker();trusted()
        # This final no-replace move publishes availability. Consumers reject
        # ANY marker left at the anchor. Its original bytes stay in the archive.
        need(identity(os.stat(MARKER,dir_fd=anchor,follow_symlinks=False))==identity(completed_marker),'publication marker changed')
        move(anchor,MARKER,archive);os.fsync(anchor);os.fsync(archive)
        read_fixed(archive,MARKER,(len(intent+complete),0,0o600,hashlib.sha256(intent+complete).hexdigest()))
        need(set(os.listdir(archive))=={'registry',*ANCHOR_FILES,MARKER},'archive inventory changed')
        trusted();close_archive();archive=None
        trusted()
        need(set(os.listdir(anchor))=={'registry','registry.id',ARCHIVE},'final namespace differs')
        need(os.path.samestat(ar,os.stat(ARCHIVE,dir_fd=anchor,follow_symlinks=False)) and
             os.path.samestat(n,os.stat('registry',dir_fd=anchor,follow_symlinks=False)),'final directory identities changed')
    return dict(result='known-denial-epoch-renewal-calls-returned',case_sha256=reviewed_case_sha256,archive=ARCHIVE,
        old_registry_dev=OLD_DEV,old_registry_ino=OLD_INO,new_registry_dev=n.st_dev,new_registry_ino=n.st_ino,
        old_records_preserved=True,approval_issued=False,services_modified=False,device_opened=False,execution_authorized=False)
