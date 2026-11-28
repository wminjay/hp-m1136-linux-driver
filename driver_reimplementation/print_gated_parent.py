# SPDX-License-Identifier: GPL-2.0-or-later
"""Gated FAKE parent: integrate the existing Linux flow, READY and durable GO intent.

Old controllers/allowlists, native sources and production guards are unchanged.
Only two already-audited Darwin gate builds are qualified here. The five-fd
Linux/procfs branch exists, but its ARM gate-build allowlist is deliberately
EMPTY pending separately authorized build/audit/qualification. No caller hash,
platform flag, fake decision or inherited pipe confers real printing authority.

At READY, checks cover private files and, on Linux, bounded observations of
this known child's exe/stat/maps. These are NOT memory/runtime attestation,
services or genuine approval. Root-wide permanent reservation precedes spawn.
Pipe cleanup precedes a single wait for every known child, even after log loss.
No timeout, kill, recovery, retry, root unlock, destructor or production lane.
"""
from dataclasses import asdict
import hashlib
import os
from pathlib import Path
import platform
import resource
import struct
import subprocess
import threading
from types import MappingProxyType

from .print_linux_parent import LinuxOfflineController, EXEC_BINDING as LINUX_BINDING
from .print_parent_rehearsal import _Ledger, _encoded, _hash, SEAL, ARTIFACTS, MAX_BUILD
from .print_parent_receipts import MAX_PARENT, MAX_FRAME, MAX_FRAMES, FRAME, verify_fake_success
from .print_native_plan import parse_plan, PLAN_SIZE, MAX_JOURNAL
from .print_transaction import TransactionFault, VerifiedJob, _require, _integer, _digest, _json, _identity
from .print_fake_admission import FakeAdmissionChannel
from .print_child_maps import observe_known_child

DARWIN_GATE_BUILDS=MappingProxyType({
    '9a3aa51c00963f2cff3448d3f5ab933e07f40db4d1a24499100deddb26b7a679':False,
    'aabb947d0f03af5b5add345a2152ac04865efd9ca513f6d4d392b2e41f10602b':True,
})
LINUX_GATE_BUILDS=MappingProxyType({})  # B1 static DATA review did not qualify an ARM build for execution.
POLICY_SCHEMA='m1136-gated-fake-parent-policy-v1'
EXECUTION_KIND='audited-gated-fake-only'
DARWIN_BINDING='private-verified-path-retained-readonly-image'
MAGIC=b'M1136GATEDPARENT\x01'
KINDS=('reserved','prepared','spawn-intent','spawn-returned','ready','checks',
       'decision-intent','decision-returned','child-returned','receipts','end')
POSITIVE=('fake-normal-observed','fake-denied-observed')


def parse_policy(data,expected_sha256):
    _digest(expected_sha256)
    _require(type(data) is bytes and 0<len(data)<=MAX_FRAME and _hash(data)==expected_sha256,'Policy pin/bound')
    p=_json(data,MAX_FRAME)
    _require(type(p) is dict and set(p)=={'schema','execution_kind','registry_path','registry_dev','registry_ino',
                                        'plan_sha256','build_sha256','decision'},'Exact gated fake policy')
    _require(p['schema']==POLICY_SCHEMA and p['execution_kind']==EXECUTION_KIND,'No live policy')
    _require(type(p['registry_path']) is str and 0<len(p['registry_path'])<=1024 and '\0' not in p['registry_path'] and
             Path(p['registry_path']).is_absolute(),'Absolute bounded root')
    _integer(p['registry_dev'],0,2**64-1);_integer(p['registry_ino'],1,2**64-1)
    _digest(p['plan_sha256']);_digest(p['build_sha256'])
    _require(p['build_sha256'] in DARWIN_GATE_BUILDS or p['build_sha256'] in LINUX_GATE_BUILDS,'Unqualified gated fake build')
    _require(type(p['decision']) is str and p['decision'] in ('allow-fake','deny-fake'),'Explicit fake decision only')
    _require(_encoded(p)==data,'Canonical policy required')
    return p


def make_policy(registry,*,plan_sha256,build_sha256,decision):
    path=Path(registry);_require(not path.is_symlink(),'Symlink root refused');path=path.resolve(strict=True)
    info=path.stat();LinuxOfflineController._directory_info(info)
    data=_encoded(dict(schema=POLICY_SCHEMA,execution_kind=EXECUTION_KIND,registry_path=str(path),
                       registry_dev=info.st_dev,registry_ino=info.st_ino,plan_sha256=plan_sha256,
                       build_sha256=build_sha256,decision=decision))
    parse_policy(data,_hash(data));return data


def _order(sequence,kind,data):
    _require(sequence<len(KINDS),'Too many gated parent records')
    if kind=='end':
        _require(sequence>0 and data.get('status') in ('unknown',*POSITIVE),'End status')
        _require(data.get('status')=='unknown' or sequence==len(KINDS)-1,'Incomplete positive parent path')
    else:_require(kind==KINDS[sequence],'Gated parent order')


class _GatedLedger(_Ledger):
    """Reuse existing metadata/checkpoint/write primitives, with a distinct wire profile."""
    def __init__(self,owner,descriptor):
        super().__init__(owner,descriptor);self.chain=hashlib.sha256(MAGIC).digest();self.terminal=False

    def append(self,kind,data):
        _require(not self.failed and not self.terminal,'Parent log permanently stopped')
        self.pending_kind=kind
        try:
            _order(self.sequence,kind,data);self._metadata(self.size,self.identity is not None)
            payload=_encoded(dict(kind=kind,execution_kind=EXECUTION_KIND,data=data))
            _require(0<len(payload)<=MAX_FRAME and self.sequence<MAX_FRAMES,'Parent payload/frame bound')
            prefix=struct.pack('>II',self.sequence,len(payload));checksum=hashlib.sha256(self.chain+prefix+payload).digest()
            packet=(MAGIC if self.sequence==0 else b'')+prefix+checksum+payload
            _require(self.size+len(packet)<=MAX_PARENT,'Parent file bound')
            failure_end=kind=='end' and data.get('status')=='unknown'
            self.owner._write(self.descriptor,packet,allow_failed=failure_end)
            self._checkpoint()  # BOTH file and root fsync must RETURN before acknowledgement.
            self._metadata(self.size+len(packet),False)
            _require(not self.owner._failed or failure_end,'Controller poisoned during checkpoint')
            self.chain=checksum;self.size+=len(packet);self.sequence+=1;self.terminal=kind=='end'
        except BaseException:self.failed=True;raise


def inspect_gated_parent_journal(data):
    """Selected DATA structure/order only; a frame cannot prove checkpoint return or GO."""
    result=dict(schema='m1136-gated-fake-parent-journal-v1',records=[],valid_prefix_bytes=0,
                structurally_complete=False,problem=None,decision_intent_record_present=False,
                checkpoint_returns_inferable=False,authorization='not-established',safe_to_retry=False,
                device_print_verified=False,global_gate_released=False)
    try:
        _require(type(data) is bytes and len(data)<=MAX_PARENT and data.startswith(MAGIC),'Gated parent header/bound')
        offset=len(MAGIC);chain=hashlib.sha256(MAGIC).digest();result['valid_prefix_bytes']=offset;terminal=False
        while offset<len(data):
            _require(not terminal and len(result['records'])<MAX_FRAMES and len(data)-offset>=FRAME.size,'Trailing/partial frame')
            seq,size,checksum=FRAME.unpack_from(data,offset)
            _require(seq==len(result['records']) and 0<size<=MAX_FRAME,'Frame size/sequence')
            end=offset+FRAME.size+size;_require(end<=len(data),'Partial payload')
            payload=data[offset+FRAME.size:end]
            _require(hashlib.sha256(chain+data[offset:offset+8]+payload).digest()==checksum,'Frame chain')
            value=_json(payload,MAX_FRAME)
            _require(type(value) is dict and set(value)=={'kind','execution_kind','data'} and value['execution_kind']==EXECUTION_KIND and
                     type(value['kind']) is str and type(value['data']) is dict and _encoded(value)==payload,'Gated record schema')
            _order(seq,value['kind'],value['data']);terminal=value['kind']=='end'
            result['records'].append(value);offset=end;chain=checksum;result['valid_prefix_bytes']=offset
            if value['kind']=='decision-intent':result['decision_intent_record_present']=True
        result['structurally_complete']=terminal
        if not terminal:result['problem']='Missing end'
    except (TransactionFault,struct.error,IndexError) as exc:result['problem']=str(exc)
    return result


def _gate_denial(stdout,stderr,returncode,native):
    _require(returncode==125 and stderr==b'' and native is None,'No matching gate denial')
    out=_json(stdout,64*1024)
    fixed={'admission_test_only':True,'legacy_main_called':False,'fake_init_calls':0,'fake_bulk_calls':0,
           'safe_to_retry':False,'device_print_verified':False}
    bits=('ready_close_returned','complete_decision_eof_observed','decision_close_returned','pipe_close_uncertain')
    _require(type(out) is dict and set(out)==set(fixed)|set(bits)|{'ready_bytes'},'Gate stdout shape')
    for k,v in fixed.items():_require(type(out[k]) is type(v) and out[k]==v,'Gate stdout claim')
    for k in bits:_integer(out[k],0,1)
    _integer(out['ready_bytes'],0,64)
    return out


class GatedFakeController(LinuxOfflineController):
    """Same private-root/resource discipline, explicit READY/check/decision phase.

    Uses no caller-supplied checker or authorization callback. Checks are fixed
    fake-file/proc observations only. Known child assignment precedes post-spawn work.
    A future Linux qualification needs a reviewed ARM gate image, not a flag.
    """
    def __init__(self,policy,*,expected_policy_sha256):
        self._policy=parse_policy(policy,expected_policy_sha256);self._policy_bytes=policy;self._policy_sha=expected_policy_sha256
        self._owner=threading.current_thread();self._attempted=self._busy=self._failed=False
        self._acquisition_unknown=self._close_uncertain=False;self._descriptors=[]
        self._root=self._artifacts=self._bundle=self._image=self._stdout=self._stderr=None
        self._image_identity=self._ledger=self._child=self._pid=None;self._stop=False
        self._spawn_attempted=self._spawn_returned=self._exit_observed=False;self._returncode=None
        self._stage='new';self._errors=[];self._receipt_hashes={};self._runtime_observations=None
        self._seal_exists_refusal=False;self._channel=None;self._channel_facts=None;self._ipc=None;self._capsule=None
        self._decision_checkpoint_returned=self._decision_returned=False;self._checks=None
        self._native_presence='unknown';self._receipt_observation=None
        self._lane='darwin' if self._policy['build_sha256'] in DARWIN_GATE_BUILDS else 'linux'

    def request_stop(self):
        self._stop=True
        if self._channel is not None:self._channel.request_stop()  # Flags only, no I/O.

    def _platform_gate(self):
        if self._lane=='darwin':
            _require(platform.system()=='Darwin' and platform.machine()=='arm64' and struct.calcsize('P')==8,
                     'Only qualified Darwin ARM64 fake image')
        else:
            _require(self._policy['build_sha256'] in LINUX_GATE_BUILDS,'No qualified Linux gate build')
            super()._platform_gate()

    def _binding(self):return LINUX_BINDING if self._lane=='linux' else DARWIN_BINDING

    def _spawn(self,argv,environment):
        self._active();snapshot=self._image_ok()
        if self._lane=='linux':
            _require(self._runtime_files()==self._runtime_observations,'Runtime files changed')
            executable=self._procfd_image()
        else:executable=str(snapshot)
        fds=(self._root.number,self._bundle.number,self._image.number,*self._ipc)
        _require(len(set(fds))==5 and all(type(n) is int and n>=3 for n in fds),'Five distinct inherited descriptors')
        self._active()
        # No READY read/check/logging here: return the Popen object immediately.
        return subprocess.Popen(argv,executable=executable,stdin=subprocess.DEVNULL,stdout=self._stdout.number,
                                stderr=self._stderr.number,close_fds=True,pass_fds=fds,env=environment)

    def _native_bytes(self):
        self._root_ok();leaf=parse_plan(self._capsule)['approval']+'.pjt'
        try:os.stat(leaf,dir_fd=self._root.number,follow_symlinks=False)
        except FileNotFoundError:
            self._root_ok();return None  # Only initial absence; later open/read errors propagate.
        return self._read_leaf(self._root,leaf,MAX_JOURNAL,empty=True)

    def _child_mapping_observation(self):
        return observe_known_child(self)

    def _ready_checks(self):
        """Fixed fake files/proc observations; NOT attestation/approval/maintenance."""
        self._image_ok();cap=self._read_leaf(self._bundle,'plan.bin',PLAN_SIZE)
        _require(cap==self._capsule,'Capsule changed at READY')
        p=parse_plan(cap);m=self._read_leaf(self._bundle,'manifest.json',128*1024)
        job=self._read_leaf(self._bundle,'offline-only.job',p['job_bytes'])
        VerifiedJob(m,job,p['manifest_sha256'],p['job_sha256'],p['job_bytes'])
        _require(self._native_bytes() is None,'Native journal already present before decision')
        _require(self._read_capture(self._stdout,'stdout.bin')==b'' and self._read_capture(self._stderr,'stderr.bin')==b'',
                 'Unexpected output before decision')
        maps=None
        if self._lane=='linux':
            _require(self._runtime_files()==self._runtime_observations,'Runtime changed at READY')
            maps=self._child_mapping_observation()
            _require(self._runtime_files()==self._runtime_observations,'Runtime files changed after proc observation')
            self._image_ok()
        facts=dict(scope='fixed-fake-private-files-only' if maps is None else 'fixed-fake-files-and-proc-observations',
                   plan_sha256=_hash(cap),job_sha256=_hash(job),manifest_sha256=_hash(m),
                   image_sha256=self._policy['build_sha256'],registry_dev=p['registry_dev'],registry_ino=p['registry_ino'],
                   running_image_attested=False,loaded_dependencies_attested=False,genuine_approval_checked=False,
                   service_window_checked=False)
        if maps is not None:facts['child_proc_observation']=maps
        return facts

    def _close_channel(self):
        if self._channel is None:return
        try:
            self._channel_facts=asdict(self._channel.abort())
            if self._channel_facts['failed'] or self._channel_facts['close_uncertain'] or self._channel_facts['acquisition_uncertain']:
                self._error(TransactionFault('Channel uncertainty'))
        except BaseException as exc:self._error(exc)

    def _collect_receipts(self):
        self._image_ok();out=self._read_capture(self._stdout,'stdout.bin');err=self._read_capture(self._stderr,'stderr.bin')
        self._receipt_hashes=dict(stdout_sha256=_hash(out),stderr_sha256=_hash(err),native_sha256=None)
        os.fsync(self._stdout.number);os.fsync(self._stderr.number);os.fsync(self._artifacts.number)
        native=self._native_bytes();self._native_presence='absent' if native is None else 'present'
        if native is not None:self._receipt_hashes['native_sha256']=_hash(native)
        if self._returncode==0:
            self._receipt_observation=verify_fake_success(self._capsule,native,out,err,self._returncode,fault_build=False)
        elif self._returncode==125:
            denial=_gate_denial(out,err,self._returncode,native)
            self._receipt_observation=dict(classification='fake-gate-denial-reported',facts=denial,safe_to_retry=False)
        else:raise TransactionFault('Non-normal native result retained; no success upgrade')
        if not self._failed:
            expected='fake-normal-observed' if self._policy['decision']=='allow-fake' else 'fake-gate-denial-reported'
            _require(self._receipt_observation['classification']==expected,'Unexpected fake decision outcome')
            self._append('receipts',dict(**self._receipt_hashes,observation=self._receipt_observation))

    def run(self,*,bundle,build):
        _require(threading.current_thread() is self._owner,'Wrong controlling thread')
        if self._busy:self._failed=True;raise TransactionFault('Reentrant controller refused')
        _require(not self._attempted,'Controller already consumed');self._attempted=self._busy=True
        try:
            self._stage='reserve';self._platform_gate();self._root=self._directory(Path(self._policy['registry_path']));self._root_ok()
            try:marker=self._acquire(os.open,SEAL,os.O_WRONLY|os.O_APPEND|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=self._root.number)
            except FileExistsError:self._seal_exists_refusal=True;raise
            self._ledger=_GatedLedger(self,marker)
            self._append('reserved',dict(policy_sha256=self._policy_sha,plan_sha256=self._policy['plan_sha256'],
                         build_sha256=self._policy['build_sha256'],registry_dev=self._policy['registry_dev'],
                         registry_ino=self._policy['registry_ino'],authorization='not-established'))
            self._stage='inputs';source=self._directory(Path(bundle))
            _require((os.fstat(source.number).st_dev,os.fstat(source.number).st_ino)!=
                     (self._policy['registry_dev'],self._policy['registry_ino']),'Bundle cannot be registry')
            self._capsule=self._read_leaf(source,'plan.bin',PLAN_SIZE)
            _require(_hash(self._capsule)==self._policy['plan_sha256'],'Capsule pin mismatch');p=parse_plan(self._capsule)
            _require((p['registry_dev'],p['registry_ino'])==(self._policy['registry_dev'],self._policy['registry_ino']),'Root binding mismatch')
            self._channel=FakeAdmissionChannel(self._capsule)  # Enforces synthetic lane/fixed page/budgets.
            m=self._read_leaf(source,'manifest.json',128*1024);job=self._read_leaf(source,'offline-only.job',p['job_bytes'])
            VerifiedJob(m,job,p['manifest_sha256'],p['job_sha256'],p['job_bytes']);self._close(source)
            path=Path(build);_require(path.is_absolute(),'Absolute reviewed source image required')
            # B1 leaves its original as readonly, non-executable DATA. Never chmod
            # or launch that file; the separately verified new snapshot is 0500.
            source_modes={0o400} if self._lane=='linux' else {0o500,0o600,0o700}
            source=self._directory(path.parent);image=self._read_leaf(source,path.name,MAX_BUILD,source_modes);self._close(source)
            _require(_hash(image)==self._policy['build_sha256'],'Reviewed gated fake image mismatch')
            self._stage='snapshots';self._artifacts=self._new_directory(self._root,ARTIFACTS);self._bundle=self._new_directory(self._artifacts,'bundle')
            for name,data in (('plan.bin',self._capsule),('manifest.json',m),('offline-only.job',job)):
                self._close(self._new_file(self._bundle,name,data))
            self._close(self._new_file(self._artifacts,'policy.json',self._policy_bytes))
            writer=self._new_file(self._artifacts,'backend',image,0o500);self._image_identity=_identity(os.fstat(writer.number));self._close(writer)
            self._image=self._acquire(os.open,'backend',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=self._artifacts.number)
            _require(_identity(os.fstat(self._image.number))==self._image_identity,'Snapshot changed on reopen')
            self._stdout=self._new_file(self._artifacts,'stdout.bin');self._stderr=self._new_file(self._artifacts,'stderr.bin')
            snapshot=self._image_ok();self._active();self._channel.prepare()
            self._append('prepared',dict(approval=p['approval'],job_sha256=p['job_sha256'],manifest_sha256=p['manifest_sha256'],
                         job_bytes=p['job_bytes'],snapshot_sha256=_hash(image),snapshot_dev=self._image_identity[0],
                         snapshot_ino=self._image_identity[1],exec_binding=self._binding(),ipc_endpoints=2))
            environment=dict(PATH='/usr/bin:/bin',LANG='C',LC_ALL='C',TZ='UTC')
            if DARWIN_GATE_BUILDS.get(self._policy['build_sha256'],False):
                environment.update(ASAN_OPTIONS='halt_on_error=1:symbolize=0',UBSAN_OPTIONS='halt_on_error=1:symbolize=0')
            self._stage='spawn-intent';_require(resource.getrlimit(resource.RLIMIT_CORE)[0]==0,'Disable core dumps in dedicated parent')
            self._append('spawn-intent',dict(plan_sha256=self._policy['plan_sha256'],build_sha256=self._policy['build_sha256'],
                         inherited_directories=2,inherited_readonly_images=1,inherited_ipc_endpoints=2,exec_binding=self._binding()))
            self._ipc=self._channel.mark_spawn_attempted()
            argv=[str(snapshot),'--admission-fake','--execute','--service-window-confirmed','--usb-lifecycle-ack',
                  str(self._root.number),str(self._bundle.number),self._policy['plan_sha256'],*(str(n) for n in self._ipc)]
            self._stage='spawn';self._active();self._spawn_attempted=True
            self._child=self._spawn(argv,environment)  # Retain known child BEFORE any READY/check/log work.
            self._spawn_returned=True;self._pid=_integer(self._child.pid,1,2**31-1)
            self._append('spawn-returned',dict(pid=self._pid))
            self._stage='ready';self._channel.child_started(self._pid);self._channel.receive_ready()
            self._append('ready',dict(pid=self._pid,plan_sha256=self._policy['plan_sha256'],channel=asdict(self._channel.status())))
            self._stage='checks';self._checks=self._ready_checks();self._append('checks',self._checks)
            self._stage='decision-intent'
            self._append('decision-intent',dict(decision=self._policy['decision'],pid=self._pid,
                         plan_sha256=self._policy['plan_sha256'],checks_scope=self._checks['scope'],genuine_approval_checked=False))
            self._decision_checkpoint_returned=True
            self._stage='decision';_require(self._ready_checks()==self._checks,'Post-intent files changed');self._active()
            self._channel.decide(self._policy['decision']=='allow-fake');self._decision_returned=True
            self._append('decision-returned',dict(channel=asdict(self._channel.status())))
        except BaseException as exc:self._error(exc)
        self._stage='pipe-cleanup';self._close_channel()  # BEFORE wait, independently of ledger health.
        if self._child is not None:
            self._stage='wait'
            try:
                self._returncode=self._child.wait();_integer(self._returncode,-128,255);self._exit_observed=True
                if not self._failed:self._append('child-returned',dict(pid=self._pid,returncode=self._returncode))
            except BaseException as exc:self._error(exc)
        if self._exit_observed and self._capsule is not None:
            self._stage='receipts'
            try:self._collect_receipts()
            except BaseException as exc:self._error(exc)
        self._stage='end'
        if self._stop:self._error(TransactionFault('Stopped'))
        status='unknown'
        if not self._failed and self._decision_returned and self._receipt_observation:
            if self._policy['decision']=='allow-fake' and self._receipt_observation['classification']=='fake-normal-observed':status='fake-normal-observed'
            elif self._policy['decision']=='deny-fake' and self._receipt_observation['classification']=='fake-gate-denial-reported':
                f=self._receipt_observation['facts']
                if f['ready_bytes']==64 and all(f[k]==1 for k in ('ready_close_returned','complete_decision_eof_observed','decision_close_returned')) and not f['pipe_close_uncertain']:
                    status='fake-denied-observed'
        if self._ledger is not None and not self._ledger.failed:
            try:self._ledger.append('end',dict(status=status,child_exit_observed=self._exit_observed,returncode=self._returncode,
                          errors=self._errors,channel=self._channel_facts,receipt_hashes=self._receipt_hashes,
                          global_gate_released=False,safe_to_retry=False,device_print_verified=False))
            except BaseException as exc:self._error(exc)
        self._stage='close'
        for descriptor in reversed(self._descriptors):
            try:self._close(descriptor)
            except BaseException as exc:self._error(exc)
        self._busy=False
        return dict(schema='m1136-gated-fake-parent-result-v1',status='unknown' if self._failed or self._stop else status,
                    policy_sha256=self._policy_sha,spawn_attempted=self._spawn_attempted,spawn_returned=self._spawn_returned,
                    child_pid=self._pid,child_exit_observed=self._exit_observed,child_returncode=self._returncode,
                    child_may_exist_without_exit_receipt=self._spawn_attempted and not self._exit_observed,
                    decision_intent_checkpoint_returned=self._decision_checkpoint_returned,decision_returned=self._decision_returned,
                    channel=self._channel_facts,parent_journal_failed=bool(self._ledger and self._ledger.failed),
                    acknowledged_parent_records=0 if self._ledger is None else self._ledger.sequence,
                    descriptor_acquisition_uncertain=bool(self._acquisition_unknown or (self._channel_facts and self._channel_facts['acquisition_uncertain'])),
                    close_uncertain=bool(self._close_uncertain or (self._channel_facts and self._channel_facts['close_uncertain'])),
                    file_descriptor_acquisition_uncertain=self._acquisition_unknown,file_close_uncertain=self._close_uncertain,
                    stop_requested=self._stop,seal_exists_refusal_observed=self._seal_exists_refusal,receipt_hashes=self._receipt_hashes,
                    native_journal_presence=self._native_presence,receipt_observation=self._receipt_observation,errors=self._errors,
                    exec_binding=self._binding(),safe_to_retry=False,global_gate_released=False,device_print_verified=False,
                    production_authorized=False,running_image_attested=False,loaded_dependencies_attested=False,service_window_checked=False)
