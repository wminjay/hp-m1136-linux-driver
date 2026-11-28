# SPDX-License-Identifier: GPL-2.0-or-later
"""Linux/ARMv6 adapter for the existing checked-native FAKE transaction.

No live lane. Only the two exact ARM CLI builds audited in the v2 Pi run can
be selected. Calling this API is not user authorization to contact/run on Pi.
The historical Mac controller and native production guards remain unchanged.

Reuses the Mac controller's filesystem/resource/ledger helpers, but owns its
platform admission, constructor, procfd spawn and orchestration. A retained
readonly ELF fd is passed across exec and selected through /proc/self/fd/N;
this is Linux procfs descriptor-path execution, NOT Python fexecve, dependency
resolution attestation, protection against hostile root/same-UID writers, or
whole-device exclusivity. The extra readonly image fd survives until child exit.

Use a dedicated single-threaded process, private cooperative directories and
RLIMIT_CORE=0. No retry, unlock, kill, service operation, libusb load or recovery.
"""
import hashlib
import os
from pathlib import Path
import platform
import resource
import stat
import struct
import subprocess
import threading
from types import MappingProxyType

from .print_parent_rehearsal import (OfflineController, _Ledger, _hash, _encoded,
    SEAL, ARTIFACTS, MAX_BUILD, MAX_OUTPUT)
from .print_parent_receipts import MAX_FRAME, verify_fake_success
from .print_native_plan import parse_plan, PLAN_SIZE, MAX_JOURNAL
from .print_transaction import TransactionFault, VerifiedJob, _require, _integer, _digest, _json, _identity

POLICY_SCHEMA='m1136-linux-offline-parent-policy-v1'
EXEC_BINDING='linux-proc-self-fd-retained-readonly-image'
# Execution allowlist specific to THIS fake adapter, not inferred from DATA facts.
# No audit-tests, journal-tests, Mach-O builds, production or arbitrary caller pin.
AUDITED_FAKE_BUILDS=MappingProxyType({
    '5e8014f5ef6c94b7fefa7260567fb42abe9eae9410d9c4797c42360fbf47c753':False,
    '67d328a59b9c2782e606433ed0a92c73885bf9f1e99973c7c3ceb19f4cc6fcbe':True,
})
# Current read-only observation, not a certificate of actual loader resolution.
RUNTIME_FILES=MappingProxyType({
    '/usr/lib/arm-linux-gnueabihf/libc.so.6':(1508068,'431c4b437fefaee3f5bd149cd57cabd5742fbeffc45a1ae018c40301b7feaff9'),
    '/usr/lib/arm-linux-gnueabihf/ld-linux-armhf.so.3':(167456,'ff87e5bd53fecc164dc499c5bccdef960b9c057f30ad0a601378c8bbdb9afca7'),
})


def _faults(value,build):
    _require(type(value) is dict and (not value or AUDITED_FAKE_BUILDS[build]),'Fault settings require pinned fault CLI')
    bounds={'FSYNC_AT':(1,2000),'WRITE_AT':(1,100000),'CLOSE_AT':(1,2),
            'NATIVE_RC':(-99,0),'NATIVE_COUNT':(-2,65537),'RELEASE_RC':(-99,0)}
    for key,item in value.items():
        if key=='WRITE_STYLE':
            _require(type(item) is str and item in ('error','partial-error','zero','over','one','short'),'Known fault style required')
        else:
            _require(key in bounds,'Unknown fake environment setting');_integer(item,*bounds[key])


def parse_policy(data,expected_sha256):
    _digest(expected_sha256)
    _require(type(data) is bytes and 0<len(data)<=MAX_FRAME and _hash(data)==expected_sha256,'Policy pin/bound mismatch')
    p=_json(data,MAX_FRAME)
    _require(type(p) is dict and set(p)=={'schema','execution_kind','registry_path','registry_dev','registry_ino',
                                        'plan_sha256','build_sha256','faults'},'Exact Linux fake policy required')
    _require(p['schema']==POLICY_SCHEMA and p['execution_kind']=='audited-fake-only','No live policy supported')
    _require(type(p['registry_path']) is str and 0<len(p['registry_path'])<=1024 and '\x00' not in p['registry_path'] and
             Path(p['registry_path']).is_absolute(),'Bounded absolute registry path required')
    _integer(p['registry_dev'],0,2**64-1);_integer(p['registry_ino'],1,2**64-1)
    _digest(p['plan_sha256']);_digest(p['build_sha256'])
    _require(p['build_sha256'] in AUDITED_FAKE_BUILDS,'Only two reviewed ARM fake CLIs supported')
    _faults(p['faults'],p['build_sha256'])
    _require(_encoded(p)==data,'Canonical policy bytes required')
    return p


def make_policy(registry,*,plan_sha256,build_sha256,faults=None):
    """Local policy bytes, no reservation, process or permission grant."""
    path=Path(registry)
    _require(not path.is_symlink(),'Symlink registry refused');path=path.resolve(strict=True)
    info=path.stat()
    _require(stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode)==0o700 and info.st_uid==os.geteuid() and info.st_nlink>0,
             'Owned private registry required')
    data=_encoded(dict(schema=POLICY_SCHEMA,execution_kind='audited-fake-only',registry_path=str(path),
                       registry_dev=info.st_dev,registry_ino=info.st_ino,plan_sha256=plan_sha256,
                       build_sha256=build_sha256,faults={} if faults is None else faults))
    parse_policy(data,_hash(data));return data


class LinuxOfflineController(OfflineController):
    def __init__(self,policy,*,expected_policy_sha256):
        # Do not forge a Mac policy or monkeypatch its global platform/allowlist.
        self._policy=parse_policy(policy,expected_policy_sha256)
        self._policy_bytes=policy;self._policy_sha=expected_policy_sha256
        self._owner=threading.current_thread()
        self._attempted=self._busy=self._failed=self._acquisition_unknown=self._close_uncertain=False
        self._descriptors=[]
        self._root=self._artifacts=self._bundle=self._image=self._stdout=self._stderr=None
        self._image_identity=self._ledger=self._child=self._pid=None
        self._stop=False
        self._spawn_attempted=self._spawn_returned=self._exit_observed=False
        self._returncode=None;self._stage='new';self._errors=[];self._receipt_hashes={}
        self._runtime_observations=None;self._seal_exists_refusal=False

    def _runtime_files(self):
        observations={}
        for name,(size,digest) in RUNTIME_FILES.items():
            path=Path(name)
            _require(path.resolve(strict=True)==path,'Canonical fixed runtime file required')
            before=path.lstat()
            _require(stat.S_ISREG(before.st_mode) and before.st_uid==0 and before.st_size==size and
                     not stat.S_IMODE(before.st_mode)&0o022,'Expected root-owned runtime file required')
            token=self._acquire(os.open,path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
            try:
                _require(_identity(os.fstat(token.number))==_identity(before),'Runtime file changed during open')
                h=hashlib.sha256();count=0
                for _ in range(64):
                    block=os.read(token.number,min(65536,size+1-count))
                    if not block:break
                    h.update(block);count+=len(block)
                    _require(count<=size,'Runtime grew')
                _require(count==size and h.hexdigest()==digest and _identity(os.fstat(token.number))==_identity(before)
                         and _identity(path.lstat())==_identity(before),'Runtime bytes/metadata differ')
                observations[name]=dict(sha256=digest,bytes=size,identity=_identity(before))
            finally:self._close(token)
        return observations

    def _platform_gate(self):
        _require(platform.system()=='Linux' and platform.machine()=='armv6l' and struct.calcsize('P')==4 and
                 platform.node()=='printpi' and os.geteuid()==1000,'Only separately approved printpi ARMv6/32-bit fake lane')
        _require(platform.release()=='6.12.109+rpt-rpi-v6','Kernel version differs from reviewed observation')
        self._runtime_observations=self._runtime_files()

    def _procfd_image(self):
        self._image_ok()
        path='/proc/self/fd/'+str(self._image.number)
        _require(_identity(os.stat(path))==self._image_identity,'Procfd image does not match retained snapshot')
        return path

    def _spawn(self,argv,environment):
        self._active()
        _require(self._runtime_files()==self._runtime_observations,'Runtime files changed before spawn')
        executable=self._procfd_image()
        self._active()  # A stop/poison during file checks must still prevent Popen.
        # Explicit executable selection, not a shell or path search. pass_fds
        # keeps the readonly image fd available when the child resolves procfs.
        return subprocess.Popen(argv,executable=executable,stdin=subprocess.DEVNULL,
                                stdout=self._stdout.number,stderr=self._stderr.number,close_fds=True,
                                pass_fds=(self._root.number,self._bundle.number,self._image.number),env=environment)

    def run(self,*,bundle,build):
        _require(threading.current_thread() is self._owner,'Wrong controlling thread')
        if self._busy:
            self._failed=True;raise TransactionFault('Reentrant controller refused')
        _require(not self._attempted,'Controller object already consumed')
        self._attempted=self._busy=True
        capsule=None;normal=False
        try:
            self._stage='reserve';self._platform_gate()
            self._root=self._directory(Path(self._policy['registry_path']));self._root_ok()
            try:
                marker=self._acquire(os.open,SEAL,os.O_WRONLY|os.O_APPEND|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,
                                     0o600,dir_fd=self._root.number)
            except FileExistsError:
                self._seal_exists_refusal=True
                raise
            self._ledger=_Ledger(self,marker)
            self._append('reserved',dict(policy_sha256=self._policy_sha,plan_sha256=self._policy['plan_sha256'],
                         build_sha256=self._policy['build_sha256'],registry_dev=self._policy['registry_dev'],
                         registry_ino=self._policy['registry_ino'],authorization='not-established',platform='linux-armv6-fake'))
            self._stage='inputs';source=self._directory(Path(bundle))
            _require((os.fstat(source.number).st_dev,os.fstat(source.number).st_ino)!=
                     (self._policy['registry_dev'],self._policy['registry_ino']),'Bundle must not be registry')
            capsule=self._read_leaf(source,'plan.bin',PLAN_SIZE)
            _require(_hash(capsule)==self._policy['plan_sha256'],'Capsule pin mismatch');plan=parse_plan(capsule)
            _require(plan['offline_test'] is True and (plan['registry_dev'],plan['registry_ino'])==
                     (self._policy['registry_dev'],self._policy['registry_ino']),'Capsule lane/root mismatch')
            t=plan['target']
            _require((t.bus,t.address,t.ports,t.serial)==(1,7,(1,2),'TEST-M1136'),'Exact synthetic fake target required')
            manifest=self._read_leaf(source,'manifest.json',128*1024)
            data=self._read_leaf(source,'offline-only.job',plan['job_bytes'])
            VerifiedJob(manifest,data,plan['manifest_sha256'],plan['job_sha256'],plan['job_bytes']);self._close(source)
            image_path=Path(build);_require(image_path.is_absolute(),'Absolute source build required')
            source_build_dir=self._directory(image_path.parent)
            image=self._read_leaf(source_build_dir,image_path.name,MAX_BUILD,{0o600,0o700,0o500});self._close(source_build_dir)
            _require(_hash(image)==self._policy['build_sha256'],'Reviewed ARM fake bytes mismatch')
            self._stage='snapshots';self._artifacts=self._new_directory(self._root,ARTIFACTS)
            self._bundle=self._new_directory(self._artifacts,'bundle')
            for name,content in (('plan.bin',capsule),('manifest.json',manifest),('offline-only.job',data)):
                self._close(self._new_file(self._bundle,name,content))
            self._close(self._new_file(self._artifacts,'policy.json',self._policy_bytes))
            writer=self._new_file(self._artifacts,'backend',image,0o500)
            self._image_identity=_identity(os.fstat(writer.number));self._close(writer)
            self._image=self._acquire(os.open,'backend',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=self._artifacts.number)
            _require(_identity(os.fstat(self._image.number))==self._image_identity,'Snapshot changed on reopen')
            self._stdout=self._new_file(self._artifacts,'stdout.bin');self._stderr=self._new_file(self._artifacts,'stderr.bin')
            snapshot=self._image_ok()
            self._append('prepared',dict(approval=plan['approval'],job_sha256=plan['job_sha256'],manifest_sha256=plan['manifest_sha256'],
                         job_bytes=plan['job_bytes'],snapshot_sha256=_hash(image),snapshot_dev=self._image_identity[0],
                         snapshot_ino=self._image_identity[1],snapshot_bytes=len(image),exec_binding=EXEC_BINDING,
                         runtime_file_observations=self._runtime_observations,loaded_dependencies_attested=False))
            environment=dict(PATH='/usr/bin:/bin',LANG='C',LC_ALL='C',TZ='UTC')
            environment.update({'M1136_TEST_'+k:str(v) for k,v in self._policy['faults'].items()})
            argv=[str(snapshot),'--execute','--service-window-confirmed','--usb-lifecycle-ack',
                  str(self._root.number),str(self._bundle.number),self._policy['plan_sha256']]
            self._stage='spawn-intent'
            _require(resource.getrlimit(resource.RLIMIT_CORE)[0]==0,'Dedicated parent must disable core dumps')
            self._append('spawn-intent',dict(plan_sha256=self._policy['plan_sha256'],build_sha256=self._policy['build_sha256'],
                         fault_settings=self._policy['faults'],stdio='private-regular-files',inherited_directories=2,
                         inherited_readonly_images=1,exec_binding=EXEC_BINDING))
            self._image_ok();self._active();self._stage='spawn'
            self._spawn_attempted=True;self._child=self._spawn(argv,environment);self._spawn_returned=True
            self._pid=_integer(self._child.pid,1,2**31-1);self._append('spawn-returned',dict(pid=self._pid))
        except BaseException as exc:self._error(exc)
        # Inherited cleanup semantics: log failure never skips the known-child wait.
        if self._child is not None:
            self._stage='wait'
            try:
                self._returncode=self._child.wait();_integer(self._returncode,-128,255);self._exit_observed=True
                if not self._failed:self._append('child-returned',dict(returncode=self._returncode))
            except BaseException as exc:self._error(exc)
        if self._exit_observed and capsule is not None:
            self._stage='receipts'
            try:
                self._image_ok();out=self._read_capture(self._stdout,'stdout.bin');err=self._read_capture(self._stderr,'stderr.bin')
                os.fsync(self._stdout.number);os.fsync(self._stderr.number);os.fsync(self._artifacts.number)
                native=self._read_leaf(self._root,parse_plan(capsule)['approval']+'.pjt',MAX_JOURNAL,empty=True)
                self._receipt_hashes=dict(stdout_sha256=_hash(out),stderr_sha256=_hash(err),native_sha256=_hash(native))
                observation=verify_fake_success(capsule,native,out,err,self._returncode,
                                                fault_build=AUDITED_FAKE_BUILDS[self._policy['build_sha256']])
                if not self._failed:self._append('receipts',dict(**self._receipt_hashes,**observation));normal=True
            except BaseException as exc:self._error(exc)
        self._stage='end'
        if self._stop:self._error(TransactionFault('Stopped'))
        status='fake-normal-observed' if normal and not self._failed else 'unknown'
        if self._ledger is not None and not self._ledger.failed:
            try:self._ledger.append('end',dict(status=status,child_exit_observed=self._exit_observed,returncode=self._returncode,
                                   errors=self._errors,global_gate_released=False,safe_to_retry=False,device_print_verified=False))
            except BaseException as exc:self._error(exc)
        self._stage='close'
        for descriptor in reversed(self._descriptors):
            try:self._close(descriptor)
            except BaseException as exc:self._error(exc)
        self._busy=False
        return dict(schema='m1136-linux-offline-parent-result-v1',status='unknown' if self._failed or self._stop else status,
                    policy_sha256=self._policy_sha,spawn_attempted=self._spawn_attempted,spawn_returned=self._spawn_returned,
                    child_exit_observed=self._exit_observed,child_returncode=self._returncode,child_pid=self._pid,
                    stop_requested=self._stop,child_may_exist_without_exit_receipt=self._spawn_attempted and not self._exit_observed,
                    descriptor_acquisition_uncertain=self._acquisition_unknown,close_uncertain=self._close_uncertain,
                    parent_journal_failed=bool(self._ledger and self._ledger.failed),
                    acknowledged_parent_records=0 if self._ledger is None else self._ledger.sequence,
                    receipt_hashes=self._receipt_hashes,errors=self._errors,global_gate_released=False,safe_to_retry=False,
                    device_print_verified=False,authorization='not-established',running_image_attested=False,
                    loaded_dependencies_attested=False,runtime_files_checked=self._runtime_observations is not None,
                    seal_exists_refusal_observed=self._seal_exists_refusal,exec_binding=EXEC_BINDING)
