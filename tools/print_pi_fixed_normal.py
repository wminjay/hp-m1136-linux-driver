"""One fixed normal fake experiment; no CLI, alternate build or registry path.
The unmodified gated loop owns intent sync, one decision, cleanup and wait.
This profile binds four in-memory samples to two distinct checkpoints. It is
not a generic admission policy, not a live lane and does not run on import.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import resource
import signal
from dataclasses import asdict
import struct
import sys
import threading

from driver_reimplementation.print_gated_parent import GatedFakeController, LINUX_GATE_BUILDS, EXECUTION_KIND
from driver_reimplementation.print_linux_parent import LinuxOfflineController
from driver_reimplementation.print_parent_rehearsal import _encoded
from driver_reimplementation.print_transaction import TransactionFault,VerifiedJob,_require,_identity
from driver_reimplementation.print_native_plan import NativeTarget,make_plan,parse_plan
from driver_reimplementation.print_fake_admission import JOB_SHA,MANIFEST_SHA
from driver_reimplementation import print_child_maps_v2 as maps
from driver_reimplementation.print_ready_observer import _View, _hash_fd, _FLAGS

ROOT=Path('/home/jamie/m1136-driver-builds/fake-normal-20261122-131405')
REG=ROOT/'registry';BUNDLE=ROOT/'input'
SOURCE=Path('/home/jamie/m1136-driver-builds/gate-b1-20261118-133131/gate-arm.data')
PIN='c2dfa805419667a91051b134fae83acc7a489fef7cbdc11679cf95314dc7fb68'
LABEL=hashlib.sha256(b'synthetic normal fake only / 20261122-131405').hexdigest()
SPEC=((str(REG/'parent-artifacts/backend'),*maps._FILES[0][1:]),*maps._FILES[1:])
PROFILE='linux-arm32-fixed-normal-fake-maps-v1'
POLICY='m1136-single-arm-normal-fake-v1'

class _NormalView(_View):
    _spec=SPEC
    @staticmethod
    def _assess(raw,files):
        return maps._assess_rows(raw,files,maps._bound_roles(files,SPEC),PROFILE)

TARGET=NativeTarget(1,7,(1,2),'TEST-M1136',100,1000)

def sha(data):return hashlib.sha256(data).hexdigest()

def platform_check():
    u=os.uname()
    _require((u.sysname,u.machine,u.release,u.nodename,os.geteuid(),struct.calcsize('P'))==
             ('Linux','armv6l','6.12.109+rpt-rpi-v6','printpi',1000,4) and os.sysconf('SC_PAGE_SIZE')==4096,'Fixed normal fake host')
    _require(sys.version_info[:3]==(3,11,2) and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode,'B2 Python profile')

def private(path):
    _require(path.resolve(strict=True)==path,'B2 canonical path');LinuxOfflineController._directory_info(path.lstat())

def load(path,maximum,mode=0o600):
    private(path.parent);before=path.lstat();LinuxOfflineController._file_info(before,{mode})
    _require(before.st_size<=maximum,'B2 return/input bound')
    fd=os.open(path,os.O_RDONLY|os.O_CLOEXEC|os.O_NONBLOCK|os.O_NOFOLLOW)
    with os.fdopen(fd,'rb') as f:
        _require(_identity(before)==_identity(os.fstat(f.fileno())),'B2 file open changed')
        data=f.read(maximum+1)
        _require(len(data)==before.st_size and _identity(before)==_identity(os.fstat(f.fileno()))==_identity(path.lstat()),'B2 file changed')
    return data

def write(path,data):
    with path.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())

def fixed_policy(cap,registry_info):
    LinuxOfflineController._directory_info(registry_info);p=parse_plan(cap)
    _require(p['target']==TARGET and p['approval']==LABEL and p['offline_test'] is True and
             p['job_bytes']==2807 and p['job_sha256']==JOB_SHA and p['manifest_sha256']==MANIFEST_SHA and
             (p['registry_dev'],p['registry_ino'])==(registry_info.st_dev,registry_info.st_ino),'Fixed B2 plan only')
    return dict(schema=POLICY,execution_kind=EXECUTION_KIND,registry_path=str(REG),
                registry_dev=p['registry_dev'],registry_ino=p['registry_ino'],build_sha256=PIN,plan_sha256=sha(cap),decision='allow-fake')

class FixedNormal(GatedFakeController):
    # Separate fixed policy constructor; no generic policy/hash or build arguments.
    def __init__(self,cap):
        self._fixed_cap=cap;self._policy=fixed_policy(cap,REG.lstat())
        self._policy_bytes=_encoded(self._policy);self._policy_sha=sha(self._policy_bytes)
        self._owner=threading.current_thread();self._attempted=self._busy=self._failed=False
        self._acquisition_unknown=self._close_uncertain=False;self._descriptors=[]
        self._root=self._artifacts=self._bundle=self._image=self._stdout=self._stderr=None
        self._image_identity=self._ledger=self._child=self._pid=None;self._stop=False
        self._spawn_attempted=self._spawn_returned=self._exit_observed=False;self._returncode=None
        self._stage='new';self._errors=[];self._receipt_hashes={};self._runtime_observations=None
        self._seal_exists_refusal=False;self._channel=None;self._channel_facts=None;self._ipc=None;self._capsule=None
        self._decision_checkpoint_returned=self._decision_returned=False;self._checks=None
        self._native_presence='unknown';self._receipt_observation=None;self._lane='linux';self.diagnostics=[];self._before=None;self.pairs_returned=0

    def _platform_gate(self):
        platform_check();private(ROOT);private(REG);private(BUNDLE);private(SOURCE.parent)
        _require(not LINUX_GATE_BUILDS and self._policy==fixed_policy(self._fixed_cap,REG.lstat()),'B2 configuration changed')
        blob=load(SOURCE,43824,0o400);_require(len(blob)==43824 and sha(blob)==PIN,'B1 DATA differs')
        LinuxOfflineController._platform_gate(self)  # includes original OS + fixed runtime file checks

    def _check_preloads(self):
        # Verify the fixed configuration and injected library BEFORE exec, too.
        for name,size,pin,uid,mode in SPEC[3:]:
            path=Path(name);s=path.lstat()
            _require(path.resolve(strict=True)==path and (s.st_uid,s.st_mode,s.st_size)==(uid,mode,size) and s.st_nlink>0,'Preload profile')
            fd=self._acquire(os.open,path,_FLAGS)
            try:
                _require(_identity(s)==_identity(os.fstat(fd.number)) and _hash_fd(self,fd.number,size)==pin and
                         _identity(os.fstat(fd.number))==_identity(s)==_identity(path.lstat()),'Preload file changed')
            finally:self._close(fd)

    def _spawn(self,argv,environment):
        self._check_preloads();return super()._spawn(argv,environment)

    def _sample_pair(self,previous_life):
        start=len(self._descriptors)
        try:
            view=_NormalView(self);view.ready();view.prepare()
            first=view.sample(previous_life);second=view.sample(first[2]);_require(first==second,'READY samples differ')
            # Include full stable metadata across intent, not fd numbers, which
            # may legitimately be recycled after their single close attempt.
            stamps=(tuple((name,ident) for _,name,_,ident in view.dirs),tuple(stamp for _,_,_,stamp in view.files))
            self._active();return first,stamps
        finally:
            failure=None
            for i in reversed(range(start,len(self._descriptors))):
                try:self._close(self._descriptors[i])
                except BaseException as exc:
                    if failure is None:failure=exc
            if failure is not None:raise failure

    def _child_mapping_observation(self):
        self._active();_require(threading.current_thread() is self._owner and self._policy==fixed_policy(self._capsule,REG.lstat()) and
                               not self._decision_returned and not self._ledger.failed,'Fixed armed fake phase only')
        if self._stage=='checks':
            _require(self.pairs_returned==0 and self._before is None and not self._decision_checkpoint_returned and self._ledger.sequence==5,'First READY check order')
            pair=self._sample_pair(None);self._before=pair
        else:
            _require(self._stage=='decision' and self.pairs_returned==1 and self._before is not None and self._decision_checkpoint_returned and
                     self._ledger.sequence==7 and self._ledger.pending_kind=='decision-intent','Post-check requires returned intent')
            pair=self._sample_pair(self._before[0][2]);_require(pair==self._before,'READY changed across durable intent');self._before=None
        (raw,files,life,facts),stamps=pair;self.pairs_returned+=1
        return dict(**facts,**life,samples=2,files=[asdict(f) for f in files],stamps_sha256=sha(_encoded(stamps)),continuous_identity_proven=False)

    def run(self):
        try:return super().run(build=SOURCE,bundle=BUNDLE)
        finally:self._before=None  # Never persist raw maps, even on refusal.

    def _error(self,exc):
        super()._error(exc)
        # Only enumerated reasons from the existing checks; never return raw maps or arbitrary exceptions.
        if len(self.diagnostics)<8:
            whitelist={'Unexpected file-backed mapping','Unknown named mapping','File mapping permissions',
                       'File mapping outside rounded file size','Proc stat layout or non-running child','Maps ranges/order/alignment',
                       'Maps row grammar','Missing mapped file role/header/text','Mapped file identity differs','Proc file profile',
                       'Child exe metadata differs','Maps changed between observations','Post-intent files changed','Proc directory identity/mode',
                       'Own single-threaded child required','Anonymous executable/shared mapping','ARM vectors profile',
                       'READY samples differ','READY changed across durable intent','Fixed DSO layout differs','ARM sigpage shape',
                       'Fixed leaf profile','Different child lifetime before second sample','Missing or duplicate fixed mapping'}
            msg=str(exc) if isinstance(exc,TransactionFault) else None
            self.diagnostics.append(dict(stage=self._stage,reason=msg if msg in whitelist else 'other',errno=exc.errno if isinstance(exc,OSError) else None))

def run_once():
    platform_check();private(ROOT);resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    stopped=False;controller=None
    def stop(_signum,_frame):
        nonlocal stopped
        stopped=True
        if controller is not None:controller.request_stop()
    signal.signal(signal.SIGINT,stop);signal.signal(signal.SIGTERM,stop)
    REG.mkdir(mode=0o700);BUNDLE.mkdir(mode=0o700)
    manifest=load(ROOT/'fixtures/manifest.json',4096);job=load(ROOT/'fixtures/offline-only.job',2807)
    verified=VerifiedJob(manifest,job,MANIFEST_SHA,JOB_SHA,2807)
    fd=os.open(REG,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:cap=make_plan(verified,fd,approval=bytes.fromhex(LABEL),target=TARGET,offline_test=True)
    finally:os.close(fd)
    for name,data in (('manifest.json',manifest),('offline-only.job',job),('plan.bin',cap)):write(BUNDLE/name,data)
    controller=FixedNormal(cap);write(ROOT/'policy.json',controller._policy_bytes)
    if stopped:controller.request_stop()
    result=controller.run();write(ROOT/'result.json',_encoded(result))
    # Same-session capture only. Read no volatile child captures if its wait was not observed.
    leaves=[(BUNDLE/'plan.bin',280),(ROOT/'policy.json',4096),(ROOT/'result.json',32768),(REG/'parent.once',65536)]
    if result['child_exit_observed']:
        leaves.extend([(REG/'parent-artifacts/stdout.bin',65536),(REG/'parent-artifacts/stderr.bin',65536),
                       (REG/(LABEL+'.pjt'),2*1024*1024)])
    files={}
    for path,limit in leaves:
        try:value=base64.b64encode(load(path,limit)).decode('ascii')
        except FileNotFoundError:value=None
        files[str(path.relative_to(ROOT))]=value
    print(_encoded(dict(schema='m1136-normal-fake-evidence-v1',parent_pid=os.getpid(),pairs_returned=controller.pairs_returned,files=files,diagnostics=controller.diagnostics)).decode(),end='',flush=True)
    return 0 if result['status']=='fake-normal-observed' else 2
