# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed single READY observation; no CLI arguments, decision packet or live lane.
Called only by the pinned installer for a newly/exclusively created namespace.
Normal termination is writer EOF then one wait125, not a deny/allow decision.
"""
import base64
from dataclasses import asdict
import hashlib
import os
from pathlib import Path
import resource
import signal
import struct
import sys
import threading

from driver_reimplementation import print_child_maps_v2 as v2
from driver_reimplementation.print_ready_observer import observe_ready_then_stop, _hash_fd
from driver_reimplementation.print_fake_admission import FakeAdmissionChannel, JOB_SHA, MANIFEST_SHA
from driver_reimplementation.print_gated_parent import GatedFakeController, LINUX_GATE_BUILDS, _gate_denial
from driver_reimplementation.print_linux_parent import LinuxOfflineController
from driver_reimplementation.print_parent_rehearsal import _encoded, _Ledger, ARTIFACTS, SEAL
from driver_reimplementation.print_native_plan import NativeTarget, make_plan
from driver_reimplementation.print_transaction import VerifiedJob, TransactionFault, _identity, _integer, _require

ROOT=Path('/home/jamie/m1136-driver-builds/gate-observe-v2-20261119-135649')
REG=ROOT/'registry';SOURCE=ROOT.parent/'gate-b1-20261118-133131/gate-arm.data'
PIN='c2dfa805419667a91051b134fae83acc7a489fef7cbdc11679cf95314dc7fb68'
LABEL=hashlib.sha256(b'synthetic observe-stop only / gate-observe-v2-20261119-135649').digest()
TARGET=NativeTarget(1,7,(1,2),'TEST-M1136',100,1000)
SCHEMA='m1136-arm-ready-observe-stop-v1'
FLAGS=os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC

def sha(data):return hashlib.sha256(data).hexdigest()

def host():
    u=os.uname()
    _require((u.sysname,u.nodename,u.machine,u.release,os.geteuid(),struct.calcsize('P'),os.sysconf('SC_PAGE_SIZE'))==
             ('Linux','printpi','armv6l','6.12.109+rpt-rpi-v6',1000,4,4096),'Fixed observation host only')
    _require(sys.version_info[:3]==(3,11,2) and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and
             not LINUX_GATE_BUILDS and Path(v2.OBSERVER_IMAGE)==REG/ARTIFACTS/'backend','Fixed isolated observation profile')

class Journal(_Ledger):
    """Separate NDJSON wire format in the permanent exclusive root seal."""
    def record(self,event,data,*,cleanup=False):
        _require(not self.failed and self.sequence<12,'Observation ledger stopped')
        try:
            self._metadata(self.size,self.identity is not None)
            line=_encoded(dict(schema=SCHEMA,seq=self.sequence,event=event,data=data))
            _require(len(line)<=8192 and self.size+len(line)<=32768,'Observation frame bound')
            self.owner._write(self.descriptor,line,allow_failed=cleanup)
            self._checkpoint();self._metadata(self.size+len(line),False)
            self.size+=len(line);self.sequence+=1
        except BaseException:
            self.failed=True
            raise

class ObserveOnce(LinuxOfflineController):
    # No invocation of any inherited run loop. Use only the five-fd Popen and
    # existing file/snapshot/descriptor primitives; channel never gets a packet.
    _spawn=GatedFakeController._spawn
    request_stop=GatedFakeController.request_stop

    def __init__(self):
        self._owner=threading.current_thread();self._attempted=self._busy=self._failed=self._stop=False
        self._acquisition_unknown=self._close_uncertain=False;self._descriptors=[]
        self._ledger=self._root=self._artifacts=self._bundle=self._image=self._stdout=self._stderr=None
        self._image_identity=self._channel=self._child=self._pid=self._returncode=None
        self._spawn_returned=self._spawn_attempted=self._exit_observed=False;self._stage='new';self._lane='linux'
        self._errors=[];self._policy=None;self._runtime_observations=None;self.external_stop=False
        self.cap=None;self.obs=None;self.native='unknown';self.claim=None;self.output=None;self.channel_end=None
        self.wait_attempted=False

    def _fail(self,exc):
        self._failed=True
        if len(self._errors)<12:
            # No raw maps, paths from maps, stack dumps or input bytes in results.
            msg=str(exc) if isinstance(exc,TransactionFault) else ''
            reasons=('Fixed DSO layout differs','ARM sigpage shape','Unexpected file-backed mapping','Mapped file identity differs',
                     'Missing or duplicate fixed mapping','File mapping outside rounded file size','Fixed leaf profile','Known child exe differs',
                     'Different child lifetime before second sample','Changed samples or child lifetime','Directory mode/owner','Proc leaf profile')
            self._errors.append(dict(stage=self._stage,type=type(exc).__name__,reason=msg if msg in reasons else 'other',errno=getattr(exc,'errno',None)))

    def _prepare(self):
        host();self._platform_gate();_require(resource.getrlimit(resource.RLIMIT_CORE)[0]==0,'Core limit')
        self._stage='reserve'
        base=self._directory(ROOT);self._root=self._new_directory(base,'registry');self._close(base)
        s=os.fstat(self._root.number);self._policy=dict(schema=SCHEMA,registry_path=str(REG),registry_dev=s.st_dev,registry_ino=s.st_ino,
                                                      build_sha256=PIN,operation='observe-then-eof',label=LABEL.hex())
        self._root_ok();mark=self._acquire(os.open,SEAL,os.O_APPEND|os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_CLOEXEC|os.O_NOFOLLOW,0o600,dir_fd=self._root.number)
        self._ledger=Journal(self,mark);self._ledger.record('reserved',self._policy)
        self._stage='inputs';d=self._directory(ROOT/'fixtures');manifest=self._read_leaf(d,'manifest.json',4096);data=self._read_leaf(d,'offline-only.job',2807);self._close(d)
        job=VerifiedJob(manifest,data,MANIFEST_SHA,JOB_SHA,2807);self.cap=make_plan(job,self._root.number,approval=LABEL,target=TARGET,offline_test=True)
        self._channel=FakeAdmissionChannel(self.cap);d=self._directory(SOURCE.parent);image=self._read_leaf(d,SOURCE.name,43824,{0o400});self._close(d)
        _require(len(image)==43824 and sha(image)==PIN,'Wrong B1 DATA')
        self._stage='snapshot';self._artifacts=self._new_directory(self._root,ARTIFACTS);self._bundle=self._new_directory(self._artifacts,'bundle')
        for name,raw in (('plan.bin',self.cap),('offline-only.job',data),('manifest.json',manifest)):
            self._close(self._new_file(self._bundle,name,raw))
        writer=self._new_file(self._artifacts,'backend',image,0o500);self._image_identity=_identity(os.fstat(writer.number));self._close(writer)
        self._image=self._acquire(os.open,'backend',FLAGS,dir_fd=self._artifacts.number)
        self._stdout=self._new_file(self._artifacts,'stdout.bin');self._stderr=self._new_file(self._artifacts,'stderr.bin')
        snapshot=self._image_ok();self._channel.prepare();self._ipc=self._channel.mark_spawn_attempted()
        self._preloads()
        return [str(snapshot),'--admission-fake','--execute','--service-window-confirmed','--usb-lifecycle-ack',str(self._root.number),
                str(self._bundle.number),sha(self.cap),*(str(i) for i in self._ipc)]

    def _preloads(self):
        # Verify fixed preload config/DSO as DATA before invoking even the fake.
        for path,size,pin,uid,mode in v2._OBSERVER_FILES[3:]:
            p=Path(path);s=p.lstat();_require(p.resolve(strict=True)==p and (s.st_size,s.st_mode,s.st_uid)==(size,mode,uid),'Preload metadata')
            fd=self._acquire(os.open,p,FLAGS)
            try:
                _require(_identity(s)==_identity(os.fstat(fd.number)) and _hash_fd(self,fd.number,size)==pin and
                         _identity(s)==_identity(os.fstat(fd.number))==_identity(p.lstat()),'Preload file differs')
            finally:self._close(fd)

    def _handoff(self,argv):
        self._stage='spawn-intent';self._ledger.record('spawn-intent',dict(plan_sha256=sha(self.cap),build_sha256=PIN,inherited_fds=5))
        self._active();self._stage='spawn';self._spawn_attempted=True
        self._child=self._spawn(argv,dict(PATH='/usr/bin:/bin',LANG='C',LC_ALL='C',TZ='UTC'))
        self._spawn_returned=True;self._pid=_integer(self._child.pid,1,2**31-1)
        self._ledger.record('spawn-returned',dict(pid=self._pid));self._stage='ready'
        self._channel.child_started(self._pid);self._channel.receive_ready();self._ledger.record('ready',dict(pid=self._pid))
        self._stage='observe-ready';self.obs=observe_ready_then_stop(self)

    def _receipts(self):
        self._root_ok()
        try:os.stat(LABEL.hex()+'.pjt',dir_fd=self._root.number,follow_symlinks=False)
        except FileNotFoundError:self.native='absent'
        else:self.native='present'
        out=self._read_capture(self._stdout,'stdout.bin');err=self._read_capture(self._stderr,'stderr.bin')
        os.fsync(self._stdout.number);os.fsync(self._stderr.number);os.fsync(self._artifacts.number)
        self.output=dict(stdout=base64.b64encode(out).decode(),stderr=base64.b64encode(err).decode())
        _require(self.native=='absent','Unexpected native journal')
        self.claim=_gate_denial(out,err,self._returncode,None)
        _require(self.claim['ready_bytes']==64 and self.claim['complete_decision_eof_observed']==0 and self.claim['decision_close_returned']==1 and
                 self.claim['ready_close_returned']==1 and self.claim['pipe_close_uncertain']==0,'No-packet EOF claim required')

    def run(self):
        _require(threading.current_thread() is self._owner and not self._attempted,'One attempt on owning thread');self._attempted=self._busy=True
        try:self._handoff(self._prepare())
        except BaseException as exc:self._fail(exc)
        self._stage='ipc-close'
        if self._channel is not None:
            try:
                self.channel_end=asdict(self._channel.abort())
                c=self.channel_end
                _require(not any(c[k] for k in ('failed','acquisition_uncertain','close_uncertain','decision_write_attempted',
                         'allow_may_have_been_delivered','pending_known_descriptors','accepted_decision_bytes')) and c['decision'] is None,'IPC uncertainty')
            except BaseException as exc:self._fail(exc)
        if self._child is not None:
            self._stage='wait';self.wait_attempted=True
            try:self._returncode=self._child.wait();_integer(self._returncode,-128,255);self._exit_observed=True
            except BaseException as exc:self._fail(exc)
        if self._exit_observed:
            self._stage='receipts'
            try:self._receipts()
            except BaseException as exc:self._fail(exc)
        complete=bool(self.obs and self._stop and self.channel_end and self.channel_end['decision_writer_close_returned'] and
                      self._exit_observed and self._returncode==125 and self.claim and not self.external_stop and not self._failed)
        if self._ledger is not None and not self._ledger.failed:
            self._stage='evidence'
            try:self._ledger.record('end',dict(complete=complete,observation=self.obs,child_wait=self._returncode,channel=self.channel_end,
                                               native=self.native,errors=self._errors),cleanup=True)
            except BaseException as exc:self._fail(exc)
        self._stage='close'
        for fd in reversed(self._descriptors):
            try:self._close(fd)
            except BaseException as exc:self._fail(exc)
        self._busy=False
        return dict(schema=SCHEMA,status='observed-then-eof' if complete and not self._failed and not self.external_stop else 'unknown',errors=self._errors,
                    observation=self.obs,channel=self.channel_end,pid=self._pid,ppid=os.getpid(),spawn_attempted=self._spawn_attempted,
                    spawn_returned=self._spawn_returned,wait_attempted=self.wait_attempted,exit_observed=self._exit_observed,child_wait=self._returncode,
                    acquisition_unknown=self._acquisition_unknown,close_uncertain=self._close_uncertain,external_stop=self.external_stop,
                    ack_records=self._ledger.sequence if self._ledger else 0,journal_failed=self._ledger.failed if self._ledger else None,
                    cap=None if self.cap is None else self.cap.hex(),output=self.output,native=self.native,safe_to_retry=False,production_authorized=False)

def run_once():
    host();o=ObserveOnce()
    def stop(_signum,_frame):o.external_stop=True;o.request_stop()
    signal.signal(signal.SIGINT,stop);signal.signal(signal.SIGTERM,stop)
    result=o.run();raw=_encoded(result)
    with (ROOT/'result.json').open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
    print(raw.decode(),end='',flush=True)
    if o._ledger is not None:
        path=REG/SEAL;s=path.lstat();o._file_info(s,{0o600});_require(s.st_size<=32768,'Seal readback bound')
        fd=os.open(path,FLAGS)
        with os.fdopen(fd,'rb') as f:
            _require(_identity(s)==_identity(os.fstat(fd)),'Seal readback open');b=f.read(32769)
            _require(len(b)==s.st_size and _identity(s)==_identity(os.fstat(fd))==_identity(path.lstat()),'Seal readback changed')
        print(_encoded(dict(event='closed-seal',bytes=len(b),sha256=sha(b),data=base64.b64encode(b).decode())).decode(),end='',flush=True)
    return 0 if result['status']=='observed-then-eof' else 2
