# SPDX-License-Identifier: GPL-2.0-or-later
"""Dedicated fixed-page parent, using the real supervised child and root actor.

No action at import and no implicit CLI. A separately reviewed invocation must
authorize its payload and concrete scope. This controller permanently reserves
the formal registry BEFORE spawn, measures the owned child at READY, waits for
root issuance, syncs its intent and sends at most one gate packet. Every known
child is waited even on log/pipe failure. There is no retry, kill, root unlock,
unknown-result recovery, arbitrary page/target or success inferred from paper.
"""
from contextlib import ExitStack
import hashlib
import os
from pathlib import Path
import resource
import secrets
import stat
import struct
import subprocess
import threading

from driver_reimplementation import print_first_page_prelaunch as page
from driver_reimplementation import print_first_page_authority as wire
from driver_reimplementation import print_first_page_scope as scope_policy
from driver_reimplementation import print_runtime_text as runtime
from tools import print_first_page_issue as facts
from tools.print_first_page_root_client import RootBroker, BrokerFault, bootstrap, encoded

BUILD_PARENT=Path('/home/jamie/m1136-driver-builds')
BACKEND=BUILD_PARENT/'first-page-supervised-v2-20261126-025218-afb386/first-page-supervised'
LIBRARIES={
    'ld-linux-armhf.so.3':(167456,'ff87e5bd53fecc164dc499c5bccdef960b9c057f30ad0a601378c8bbdb9afca7'),
    'libc.so.6':(1508068,'431c4b437fefaee3f5bd149cd57cabd5742fbeffc45a1ae018c40301b7feaff9'),
    'libarmmem-v6l.so':(9512,'aab4f3f21955a90103056c5c9fe09685fe4d81320fa8a5b62d279c5135d7cc8d'),
    'libpthread.so.0':(5524,'f768540fa394a483922fe984bc0434968c88200b57dda6e7e38c2785c76e396e'),
    'libudev.so.1.7.5':(165584,'8e40965f3b82407f3ccf176c949a7a104a8446d22ac3592f8ce8a1ed987ee4c7'),
    'libusb-1.0.so.0.3.0':(100288,'3d8f27a2e7fcf3ea3ada5ddc18b89912490d704a43eb89b3ae2691a22a1059ba'),
}
ENV={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}


class ControlFault(ValueError):
    pass


def need(value,why):
    if not value:raise ControlFault(why)


def failure(phase,exc):
    """Preserve our fixed failure reason without serializing external data."""
    row=dict(phase=phase,error=type(exc).__name__)
    if isinstance(exc,(ControlFault,BrokerFault,facts.IssueFault,wire.AuthorityFault,runtime.RuntimeTextFault)):
        reason=str(exc)
        if all(32<=ord(c)<=126 for c in reason):row['reason']=reason[:512]
    if isinstance(exc,OSError):row['errno']=exc.errno
    return row


def platform_check():
    u=os.uname()
    need((u.sysname,u.nodename,u.release,u.machine,os.getuid(),os.geteuid(),os.getgid(),os.getegid(),struct.calcsize('P'))==
         ('Linux','printpi','6.12.109+rpt-rpi-v6','armv6l',1000,1000,1000,1000,4),'dedicated printpi ordinary parent required')
    need(threading.active_count()==1 and resource.getrlimit(resource.RLIMIT_CORE)==(0,0),'one thread and core dumps disabled')


def address():
    base='/sys/bus/usb/devices/1-1.3/'
    for leaf,value in {'idVendor':b'03f0','idProduct':b'042a','serial':b'000000000QHDAGR6PR1a','busnum':b'1',
                       'devpath':b'1.3','bConfigurationValue':b'1','bNumInterfaces':b'3'}.items():
        need(facts.read_file(base+leaf,128).strip()==value,'physical target metadata changed')
    need(facts.sha(facts.read_file(base+'descriptors',103)).hex()==
         'e4969af455a2367264e76ae2a3ca9d45928224fadd4c54938ffeb212585b1f20','physical descriptor cache changed')
    raw=facts.read_file(base+'devnum',8).strip()
    need(raw.isdigit() and str(int(raw)).encode()==raw and 1<=int(raw)<=127,'fresh USB address')
    return int(raw)


def pinned_file(path,size,digest,uid,modes):
    need(type(path) is Path or isinstance(path,Path),'pinned path required')
    need(path.is_absolute() and path.resolve(strict=True)==path,'canonical pinned path')
    before=path.lstat()
    need(stat.S_ISREG(before.st_mode) and before.st_uid==uid and before.st_nlink==1 and before.st_size==size and
         stat.S_IMODE(before.st_mode) in modes,'pinned file metadata')
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    try:
        need(facts.identity(os.fstat(fd))==facts.identity(before),'pinned file replaced before open')
        data=os.pread(fd,size+1,0)
        need(len(data)==size and hashlib.sha256(data).hexdigest()==digest and
             facts.identity(os.fstat(fd))==facts.identity(before)==facts.identity(path.lstat()),'pinned file bytes changed')
        return data,stat.S_IMODE(before.st_mode)
    finally:os.close(fd)


def runtime_specs(image):
    pinned_file(Path('/etc/ld.so.preload'),54,'c9e8d08ca797596f66cf389983cc0a630f2a9332c41922635eaadad24154268a',0,(0o644,))
    specs=[runtime.FileSpec(str(image),scope_policy.BACKEND_BYTES,scope_policy.BACKEND,1000,0o500)]
    for name,(size,digest) in LIBRARIES.items():
        path=Path('/usr/lib/arm-linux-gnueabihf')/name
        _,mode=pinned_file(path,size,digest,0,(0o644,0o755))
        specs.append(runtime.FileSpec(str(path),size,digest,0,mode))
    return tuple(specs)


def private_directory(path):
    need(path.resolve(strict=True)==path,'canonical private directory')
    s=os.lstat(path)
    need(stat.S_ISDIR(s.st_mode) and (s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))==(1000,1000,0o700),'private directory ownership')
    return s


def new_file(root,name,data,mode):
    fd=os.open(name,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=root)
    try:
        need(os.write(fd,data)==len(data),'short private file write; consumed')
        need(os.pread(fd,len(data)+1,0)==data,'private file readback')
        os.fchmod(fd,mode);os.fsync(fd);os.fsync(root)
    finally:os.close(fd)


def read_private(root,name,maximum,mode):
    before=os.stat(name,dir_fd=root,follow_symlinks=False)
    need(stat.S_ISREG(before.st_mode) and (before.st_uid,before.st_gid,stat.S_IMODE(before.st_mode),before.st_nlink)==
         (1000,1000,mode,1) and 0<=before.st_size<=maximum,'private file metadata')
    fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=root)
    try:
        need(facts.identity(os.fstat(fd))==facts.identity(before),'private file replaced')
        data=os.pread(fd,maximum+1,0)
        need(len(data)==before.st_size and facts.identity(os.fstat(fd))==facts.identity(before)==
             facts.identity(os.stat(name,dir_fd=root,follow_symlinks=False)),'private file changed')
        os.fsync(fd);os.fsync(root);return data
    finally:os.close(fd)


class ParentLedger:
    def __init__(self,root,stack):
        self.root=root;self.fd=os.open('parent.control',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=root)
        stack.callback(self.close);self.initial=os.fstat(self.fd);self.failed=False;self.size=0;self.seq=0;self.digest=bytes(32)

    def append(self,event,**details):
        need(not self.failed and self.fd is not None,'parent journal unavailable');self.failed=True
        body=encoded(dict(sequence=self.seq,event=event,previous_sha256=self.digest.hex(),details=details));data=body+b'\n'
        need(self.seq<32 and len(body)<=8192 and self.size+len(data)<=131072,'parent journal bound')
        s=os.fstat(self.fd)
        need(os.path.samestat(self.initial,s) and facts.identity(s)==facts.identity(os.stat('parent.control',dir_fd=self.root,follow_symlinks=False)) and
             (s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode),s.st_nlink,s.st_size)==(1000,1000,0o600,1,self.size),'parent journal changed')
        need(os.write(self.fd,data)==len(data) and os.pread(self.fd,len(data),self.size)==data,'parent journal short write/readback')
        os.fsync(self.fd);os.fsync(self.root)
        s=os.fstat(self.fd)
        need(s.st_size==self.size+len(data) and facts.identity(s)==facts.identity(os.stat('parent.control',dir_fd=self.root,follow_symlinks=False)),
             'parent journal changed after sync')
        self.size+=len(data);self.seq+=1;self.digest=facts.sha(body);self.failed=False

    def close(self):
        if self.fd is not None:
            fd=self.fd;self.fd=None;self.failed=True;os.close(fd)


class FirstPageController:
    def __init__(self):
        self.owner=threading.get_ident();self.pid=os.getpid();self.used=False;self.stop=False
        self.child=None;self.broker=None;self.pipes={};self.wait_result=None;self.go_attempted=False;self.decision_bytes=None
        self.errors=[];self.phase='new';self.restored=False;self.artifact_path=None

    def request_stop(self):
        self.stop=True  # signal-handler safe: no I/O, exceptions or reentry

    def active(self):
        need(not self.stop and threading.get_ident()==self.owner and os.getpid()==self.pid,'stopped or wrong parent owner')

    def close_pipe(self,name):
        fd=self.pipes.pop(name,None)
        if fd is not None:os.close(fd)  # clear ownership before possibly lost close return

    def cleanup_child(self):
        problems=[]
        for name in ('decision_write','ready_write','decision_read','ready_read'):
            try:self.close_pipe(name)
            except BaseException as exc:problems.append(exc)
        if self.child is not None and self.wait_result is None:
            try:
                try:self.wait_result=self.child.wait()
                except BaseException:
                    self.wait_result=self.child.wait();raise
            except BaseException as exc:problems.append(exc)
        if problems:raise ControlFault('child pipe/wait cleanup uncertain') from problems[0]

    def run(self,manifest,job,scope_bytes,root_payload,*,reviewed_scope_sha256,reviewed_payload_sha256):
        need(not self.used,'parent object already consumed');self.used=True
        stack=ExitStack();result=None
        try:
            self.active();platform_check()
            policy=facts.parse_scope(scope_bytes,reviewed_scope_sha256)
            need(type(root_payload) is bytes and facts.sha(root_payload).hex()==reviewed_payload_sha256,'reviewed root source pin')
            bootstrap(len(root_payload),reviewed_payload_sha256,reviewed_scope_sha256)
            current=address();need(current==policy['device']['address'],'reviewed device address changed')
            prepared,recheck=stack.enter_context(page.prepare_first_page(manifest,job,attempt_label=secrets.token_bytes(32),
                current_address=current,call_ms=5000,total_ms=20000))
            root=prepared.root;s=os.fstat(root)
            need(scope_policy.make_scope(current_address=current,registry_dev=s.st_dev,registry_ino=s.st_ino)==scope_bytes,'reviewed registry changed')
            image,_=pinned_file(BACKEND,scope_policy.BACKEND_BYTES,scope_policy.BACKEND,1000,(0o500,))
            runtime_specs(BACKEND)  # changed/missing dependencies do not consume the formal attempt
            parent=BUILD_PARENT;parent_info=os.stat(parent)
            need(parent.resolve(strict=True)==parent and parent_info.st_uid==1000 and stat.S_ISDIR(parent_info.st_mode) and
                 not parent_info.st_mode&0o022,'build parent')
            self.phase='reservation';self.active()
            check=stack.enter_context(page._reserved(prepared,recheck))
            journal=ParentLedger(root,stack)
            journal.append('reserved',scope_sha256=reviewed_scope_sha256,payload_sha256=reviewed_payload_sha256,
                           capsule_sha256=facts.sha(prepared.capsule).hex())
            work=parent/('first-page-run-'+secrets.token_hex(12));work.mkdir(mode=0o700);private_directory(work)
            self.artifact_path=str(work)
            workfd=os.open(work,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC);stack.callback(os.close,workfd)
            (work/'bundle').mkdir(mode=0o700);private_directory(work/'bundle')
            bundle=os.open('bundle',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=workfd);stack.callback(os.close,bundle)
            for name,data in (('plan.bin',prepared.capsule),('manifest.json',manifest),('offline-only.job',job)):new_file(bundle,name,data,0o400)
            new_file(workfd,'backend',image,0o500)
            held_image=os.open('backend',os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=workfd);stack.callback(os.close,held_image)
            for name in ('stdout','stderr'):new_file(workfd,name,b'',0o600)
            stdout=os.open('stdout',os.O_WRONLY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=workfd);stack.callback(os.close,stdout)
            stderr=os.open('stderr',os.O_WRONLY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=workfd);stack.callback(os.close,stderr)
            specs=runtime_specs(work/'backend');session=secrets.token_bytes(32)
            self.pipes['ready_read'],self.pipes['ready_write']=os.pipe()
            self.pipes['decision_read'],self.pipes['decision_write']=os.pipe()
            check();self.active();need(address()==current,'physical address changed before spawn')
            journal.append('spawn-intent',image_sha256=scope_policy.BACKEND,session=session.hex())
            self.phase='spawn'
            self.child=subprocess.Popen((str(work/'backend'),'--first-page-supervised',str(root),str(bundle),
                str(self.pipes['ready_write']),str(self.pipes['decision_read']),session.hex()),executable='/proc/self/fd/'+str(held_image),
                stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,close_fds=True,
                pass_fds=(root,bundle,held_image,self.pipes['ready_write'],self.pipes['decision_read']),cwd='/',env=ENV)
            self.close_pipe('ready_write');self.close_pipe('decision_read')
            journal.append('spawn-return',child_pid=self.child.pid)
            self.phase='ready';parts=[];length=0
            for _ in range(193):
                block=os.read(self.pipes['ready_read'],193-length)
                if not block:break
                parts.append(block);length+=len(block);need(length<=192,'extra READY bytes')
            ready=b''.join(parts);self.close_pipe('ready_read')
            need(ready==wire.ready_packet(child_pid=self.child.pid,parent_pid=self.pid,registry_dev=s.st_dev,registry_ino=s.st_ino,
                                         capsule=prepared.capsule,session=session),'owned child READY binding')

            def ready_checks():
                self.active();check();private_directory(work);private_directory(work/'bundle')
                need(address()==current,'physical address changed at READY')
                need(all(read_private(bundle,name,len(data),0o400)==data for name,data in
                    (('plan.bin',prepared.capsule),('manifest.json',manifest),('offline-only.job',job))),'immutable bundle changed')
                need(read_private(workfd,'stdout',8192,0o600)==read_private(workfd,'stderr',8192,0o600)==b'','premature child output')
                result=runtime.observe_child_text(self.child,specs,executable=str(work/'backend'))
                need(runtime_specs(work/'backend')==specs,'runtime files changed')
                check();self.active();return result

            measured=ready_checks();journal.append('ready-measured',ready_sha256=facts.sha(ready).hex(),runtime=measured)
            self.phase='maintenance';self.active()
            self.broker=RootBroker(root_payload,reviewed_payload_sha256=reviewed_payload_sha256,reviewed_scope_sha256=reviewed_scope_sha256)
            paused=self.broker.request('begin',scope=scope_bytes.hex(),capsule=prepared.capsule.hex(),ready=ready.hex())
            journal.append('maintenance-return',receipt=paused)
            self.active();candidate=facts.child_context(ready);now=facts.time.clock_gettime_ns(facts.time.CLOCK_BOOTTIME)
            grant=wire.Grant(facts.sha(prepared.capsule),bytes.fromhex(scope_policy.BACKEND),session,bytes.fromhex(reviewed_scope_sha256),
                facts.boot_digest(),self.pid,1000,candidate['parent'][2],now,now+120_000_000_000,s.st_dev,s.st_ino).encode()
            self.phase='issue';issued=self.broker.request('issue',grant=grant.hex())
            need(issued['receipt'].get('grant_sha256')==facts.sha(grant).hex() and issued['receipt'].get('scope_sha256')==reviewed_scope_sha256,
                 'issuer returned other grant or scope')
            journal.append('issuer-return',receipt=issued)
            request=wire.admission_request(ready,grant_sha256=facts.sha(grant),scope_sha256=bytes.fromhex(reviewed_scope_sha256))
            self.phase='intent';new_file(root,'admission.intent',request,0o600)
            ready_checks();journal.append('go-intent',request_sha256=facts.sha(request).hex())
            armed=self.broker.request('arm');need(armed.get('decision_sent') is False,'root actor sent a decision')
            self.active();check();need(address()==current,'physical address changed before GO')
            now=facts.time.clock_gettime_ns(facts.time.CLOCK_BOOTTIME)
            parsed=wire.parse_grant(grant);need(parsed.not_before_ns<=now<parsed.not_after_ns,'grant expired before GO')
            # One pipe write, never a replay. EOF after this point can release
            # a complete packet even if the writer's close return is lost.
            self.phase='go';self.go_attempted=True
            self.decision_bytes=os.write(self.pipes['decision_write'],request)
            need(self.decision_bytes==len(request),'short/unknown GO write; never retry')
            self.close_pipe('decision_write');journal.append('go-write-return',bytes_written=self.decision_bytes)
            self.phase='wait';self.cleanup_child();journal.append('child-wait-return',returncode=self.wait_result)
            out=read_private(workfd,'stdout',8192,0o600);err=read_private(workfd,'stderr',8192,0o600)
            self.phase='restore'
            receipt=self.broker.request('finish',stdout=out.hex(),stderr=err.hex(),parent_wait=self.wait_result)
            self.restored=True;journal.append('maintenance-finish-return',receipt=receipt)
            wait=self.broker.close();need(type(wait) is int and wait==0,'root actor did not exit cleanly')
            journal.append('finished',root_wait=wait,paper_verified=False,retry_allowed=False)
            result=dict(result='first-page-host-flow-returned',child_wait=self.wait_result,root_wait=wait,
                        decision_bytes=self.decision_bytes,services_restored=True,paper_verified=False,retry_allowed=False,
                        classification=receipt.get('classification'),artifacts=str(work))
        except BaseException as exc:self.errors.append(failure(self.phase,exc))
        finally:
            try:self.cleanup_child()
            except BaseException as exc:self.errors.append(failure('child-cleanup',exc))
            if self.broker is not None:
                try:self.broker.close()
                except BaseException as exc:self.errors.append(failure('root-cleanup',exc))
            try:stack.close()
            except BaseException as exc:self.errors.append(failure('descriptor-cleanup',exc))
        if self.errors:
            return dict(result='unknown-no-retry',errors=self.errors,child_wait=self.wait_result,go_attempted=self.go_attempted,
                        decision_bytes=self.decision_bytes,services_restored_receipt_observed=self.restored,paper_verified=False,retry_allowed=False,
                        artifacts=self.artifact_path,root_lifecycle=getattr(self.broker,'diagnostics',None))
        return result
