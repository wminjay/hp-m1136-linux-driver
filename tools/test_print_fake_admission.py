"""Local FAKE startup IPC tests. Native cases need a statically audited test build.

No Pi, production binary, libusb, services or real target. Fault cases each have
an independent synthetic root; they are not retries of an unknown device job.
"""
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

from driver_reimplementation import print_fake_admission as a
from driver_reimplementation.print_native_plan import NativeTarget,make_plan
from driver_reimplementation.print_transaction import VerifiedJob
from driver_reimplementation.print_parent_receipts import verify_fake_success
from tools.inspect_print_usb import ALLOWED

ROOT=Path(__file__).resolve().parents[1]
CANDIDATE=ROOT/'analysis/reimplementation/print-usb/first-paper/20261115-042641/candidate/bundle'
ENV={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C','TZ':'UTC',
     'ASAN_OPTIONS':'halt_on_error=1:symbolize=0','UBSAN_OPTIONS':'halt_on_error=1:symbolize=0'}

def sha(data):return hashlib.sha256(data).hexdigest()
def put(p,data):
    with p.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
    p.chmod(0o600)
def fixture(base):
    registry=base/'registry';bundle=base/'bundle'
    for p in (registry,bundle):p.mkdir(mode=0o700);p.chmod(0o700)
    data=(CANDIDATE/'offline-only.job').read_bytes();manifest=(CANDIDATE/'manifest.json').read_bytes()
    job=VerifiedJob(manifest,data,a.MANIFEST_SHA,a.JOB_SHA,2807)
    fd=os.open(registry,os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC)
    try:cap=make_plan(job,fd,approval=b'\x51'*32,target=NativeTarget(1,7,(1,2),'TEST-M1136',100,1000),offline_test=True)
    finally:os.close(fd)
    for name,b in (('plan.bin',cap),('manifest.json',manifest),('offline-only.job',data)):put(bundle/name,b)
    # Fixture-only permanent reservation, not a production root/provider/ledger.
    put(registry/'parent.once',b'LOCAL FAKE ADMISSION FIXTURE; NOT USER AUTHORIZATION\n')
    return registry,bundle,cap

class ChannelTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='m1136-fake-gate-unit-');self.addCleanup(self.tmp.cleanup)
        _,_,self.cap=fixture(Path(self.tmp.name).resolve())
        self.c=a.FakeAdmissionChannel(self.cap);self.addCleanup(self.c.abort)

    def ready_model(self):
        self.c.prepare();childfds=self.c.mark_spawn_attempted()
        ready=os.dup(childfds[0]);decision=os.dup(childfds[1]);self.addCleanup(os.close,decision)
        self.c.child_started(1234)
        os.write(ready,a._packet(1,1234,self.c._pin));os.close(ready)
        self.c.receive_ready()
        return decision

    def test_fixed_packet_and_full_roundtrip(self):
        fd=self.ready_model();self.c.decide(True)
        self.assertEqual(os.read(fd,65),a._packet(2,1234,self.c._pin));self.assertEqual(os.read(fd,1),b'')
        s=self.c.status();self.assertEqual(s.accepted_decision_bytes,64);self.assertTrue(s.decision_writer_close_returned)
        self.assertTrue(s.allow_may_have_been_delivered);self.assertFalse(s.production_authorized)
        self.assertEqual(s.pending_known_descriptors,0)

    def test_no_live_or_real_target_or_changed_job_plan_even_opens_pipe(self):
        cases=[]
        for offset,value in ((8,0),(24,2),(28,3),(36,ord('X')),(232,0)):
            cap=bytearray(self.cap);cap[offset]=value;cases.append(bytes(cap))
        with patch.object(a.os,'pipe',side_effect=AssertionError('must not open')):
            for cap in cases:
                with self.assertRaises(a.AdmissionFault):a.FakeAdmissionChannel(cap)

    def test_deny_packet_has_no_allow_claim(self):
        fd=self.ready_model();self.c.decide(False)
        self.assertEqual(os.read(fd,65),a._packet(3,1234,self.c._pin));self.assertFalse(self.c.status().allow_may_have_been_delivered)

    def test_abort_before_spawn_closes_all_known(self):
        self.c.prepare();ends=[x.fd for x in self.c._ends];s=self.c.abort()
        self.assertEqual(s.pending_known_descriptors,0)
        for fd in ends:
            with self.assertRaises(OSError):os.fstat(fd)
        with self.assertRaises(a.AdmissionFault):self.c.prepare()

    def test_duplicate_decision_does_not_write(self):
        self.ready_model();self.c.decide(False)
        with patch.object(a.os,'write',side_effect=AssertionError('second write')):
            with self.assertRaises(a.AdmissionFault):self.c.decide(True)
        self.assertTrue(self.c.status().failed)

    def test_no_decision_before_ready(self):
        self.c.prepare()
        with self.assertRaises(a.AdmissionFault):self.c.decide(True)
        self.assertEqual(self.c.status().pending_known_descriptors,0)

    def test_bad_ready_pid_hash_opcode_reserved_and_short(self):
        packet=a._packet(1,1234,self.c._pin)
        for offset in (0,16,17,20,24,56):
            bad=bytearray(packet);bad[offset]^=1
            with self.assertRaises(a.AdmissionFault):a._ready(bytes(bad),1234,self.c._pin)
        for n in range(64):
            with self.assertRaises(a.AdmissionFault):a._ready(packet[:n],1234,self.c._pin)

    def test_ready_eof_before_packet_poisoned(self):
        self.c.prepare();self.c.mark_spawn_attempted();self.c.child_started(1234)
        with self.assertRaises(a.AdmissionFault):self.c.receive_ready()
        self.assertEqual(self.c.status().pending_known_descriptors,0)

    def test_ready_extra_byte_rejected(self):
        self.c.prepare();fds=self.c.mark_spawn_attempted();writer=os.dup(fds[0]);self.c.child_started(1234)
        os.write(writer,a._packet(1,1234,self.c._pin)+b'x');os.close(writer)
        with self.assertRaises(a.AdmissionFault):self.c.receive_ready()
        self.assertFalse(self.c.status().ready_packet_and_eof_observed)

    def test_second_pipe_acquisition_failure_cleans_first_pair(self):
        real=os.pipe;calls=[]
        def pipe():
            if calls:raise OSError('injected acquisition failure')
            pair=real();calls.extend(pair);return pair
        with patch.object(a.os,'pipe',side_effect=pipe):
            with self.assertRaises(OSError):self.c.prepare()
        self.assertTrue(self.c.status().acquisition_uncertain)
        for fd in calls:
            with self.assertRaises(OSError):os.fstat(fd)

    def test_stop_after_ready_prevents_write_and_produces_eof(self):
        fd=self.ready_model();self.c.request_stop()
        with patch.object(a.os,'write',side_effect=AssertionError('stop ignored')):
            with self.assertRaises(a.AdmissionFault):self.c.decide(True)
        self.assertEqual(os.read(fd,1),b'');self.assertFalse(self.c.status().decision_write_attempted)

    def test_partial_error_not_retried_and_allow_uncertain(self):
        fd=self.ready_model();real=os.write;calls=[]
        def write(n,b):
            calls.append(len(b))
            if len(calls)==1:return real(n,b[:7])
            raise OSError('injected write loss')
        with patch.object(a.os,'write',side_effect=write):
            with self.assertRaises(OSError):self.c.decide(True)
        self.assertEqual(calls,[64,57]);self.assertEqual(os.read(fd,65),a._packet(2,1234,self.c._pin)[:7])
        s=self.c.status();self.assertEqual(s.accepted_decision_bytes,7);self.assertTrue(s.allow_may_have_been_delivered)

    def test_close_return_loss_still_closes_other_known_descriptors(self):
        self.c.prepare();lost=self.c._write_decision.fd;real=os.close;calls=[]
        def close(fd):
            calls.append(fd);real(fd)
            if fd==lost:raise OSError('injected lost close return')
        with patch.object(a.os,'close',side_effect=close):s=self.c.abort()
        self.assertEqual(len(calls),4);self.assertEqual(len(set(calls)),4)
        self.assertTrue(s.failed);self.assertTrue(s.close_uncertain);self.assertEqual(s.pending_known_descriptors,0)
        self.c.abort();self.assertEqual(len(calls),4)

    def test_wrong_thread_cannot_close_owner_fds(self):
        self.c.prepare();failures=[]
        def other():
            try:self.c.abort()
            except a.AdmissionFault:failures.append(True)
        t=threading.Thread(target=other);t.start();t.join()
        self.assertEqual(failures,[True]);self.assertEqual(self.c.status().pending_known_descriptors,4)

    def test_reentry_poison_even_when_nested_exception_is_caught(self):
        real=os.pipe
        def pipe():
            with self.assertRaises(a.AdmissionFault):self.c.prepare()
            return real()
        with patch.object(a.os,'pipe',side_effect=pipe):
            with self.assertRaises(a.AdmissionFault):self.c.prepare()
        self.assertTrue(self.c.status().failed);self.assertEqual(self.c.status().pending_known_descriptors,0)


@unittest.skipUnless(os.environ.get('M1136_ADMISSION_FAKE_BIN'),'requires separately audited LOCAL fake build')
class NativeAdmissionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if platform.system()!='Darwin':raise RuntimeError('This local qualification recipe is Darwin only; no Pi permission')
        cls.binary=Path(os.environ['M1136_ADMISSION_FAKE_BIN']).resolve(strict=True)
        cls.pin=os.environ['M1136_ADMISSION_FAKE_SHA256'];cls.cases=Path(os.environ['M1136_ADMISSION_CASE_ROOT']).resolve(strict=True)
        if sha(cls.binary.read_bytes())!=cls.pin:raise RuntimeError('fake image pin mismatch')
        # A caller-selected hash alone must not execute a production program.
        symbols=subprocess.run(['/usr/bin/nm','-g',str(cls.binary)],check=True,capture_output=True,env=ENV).stdout.decode()
        undefined=subprocess.run(['/usr/bin/nm','-u',str(cls.binary)],check=True,capture_output=True,env=ENV).stdout.decode()
        dynamic=subprocess.run(['/usr/bin/otool','-L',str(cls.binary)],check=True,capture_output=True,env=ENV).stdout.decode()
        if set(re.findall(r'^\S+\s+T\s+_(libusb_\w+)$',symbols,re.M))!=ALLOWED:raise RuntimeError('not strong fake-only symbols')
        if not re.search(r'^\S+\s+T\s+_pu_existing_fake_transaction_main$',symbols,re.M):raise RuntimeError('not admission rehearsal')
        if re.search(r'_libusb_\w+|_(?:dlopen|dlsym|ioctl|system|execve|posix_spawn)\b',undefined):raise RuntimeError('unexpected imports')
        libs=set(re.findall(r'^\s+(\S+) \(compatibility version',dynamic,re.M))
        if libs not in ({'/usr/lib/libSystem.B.dylib'}, {'/usr/lib/libSystem.B.dylib','@rpath/libclang_rt.asan_osx_dynamic.dylib'}):raise RuntimeError('unexpected libraries')

    def run_case(self,mode):
        base=self.cases/self._testMethodName;base.mkdir(mode=0o700)
        registry,bundle,cap=fixture(base);ch=a.FakeAdmissionChannel(cap)
        rootfd=os.open(registry,os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC)
        bfd=os.open(bundle,os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC)
        p=None;rc=None;failure=None;ready_observation=None;waits=0
        with (base/'stdout.bin').open('xb') as out,(base/'stderr.bin').open('xb') as err:
            try:
                ch.prepare();fds=ch.mark_spawn_attempted()
                args=[str(self.binary),'--admission-fake','--execute','--service-window-confirmed','--usb-lifecycle-ack',
                      str(rootfd),str(bfd),sha(cap),str(fds[0]),str(fds[1])]
                if mode in ('live-plan','wrong-target'):
                    put(base/'plan-before-mutation.bin',cap)
                    bad=bytearray(cap)
                    if mode=='live-plan':bad[8]=0
                    else:bad[29]=3  # Still TEST-M1136, never a genuine device capsule.
                    cap=bytes(bad);(bundle/'plan.bin').write_bytes(cap);args[7]=sha(cap)
                if mode=='pipe-directions':args[8],args[9]=args[9],args[8]
                elif mode=='pipe-aliases-registry':args[8]=str(rootfd)
                elif mode=='missing-pipe-argument':args.pop()
                if sha(self.binary.read_bytes())!=self.pin:raise RuntimeError('audited fake changed before spawn')
                p=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=out,stderr=err,
                                   pass_fds=(rootfd,bfd,*fds),close_fds=True,env=ENV)
                if mode=='parent-log-failure':raise OSError('injected log failure AFTER known Popen return')
                ch.child_started(p.pid)
                if mode=='abort-before-ready':ch.abort()
                else:
                    ch.receive_ready()
                    ready_observation=dict(native_journal_exists=(registry/(cap[168:200].hex()+'.pjt')).exists(),
                                           stdout_bytes=os.fstat(out.fileno()).st_size,child_pid=p.pid)
                    self.assertFalse(ready_observation['native_journal_exists']);self.assertEqual(ready_observation['stdout_bytes'],0)
                    if mode in ('allow','deny'):ch.decide(mode=='allow')
                    elif mode=='stop':ch.request_stop();ch.decide(True)
                    elif mode=='close-return-loss':
                        real=os.close;lost=ch._write_decision.fd
                        def close(fd):
                            real(fd)
                            if fd==lost:raise OSError('injected lost decision close return AFTER actual close')
                        with patch.object(a.os,'close',side_effect=close):ch.decide(True)
                    elif mode=='abort-after-ready':ch.abort()
                    elif mode=='changed-job-after-ready':
                        old=(bundle/'offline-only.job').read_bytes();put(base/'job-before-mutation.data',old)
                        bad=bytearray(old);bad[100]^=1;(bundle/'offline-only.job').write_bytes(bad)
                        ch.decide(True)
                    else:
                        # Deliberately malformed raw protocol peer, outside channel API.
                        blob=bytearray(a._packet(2,p.pid,ch._pin))
                        if mode=='wrong-pid':blob[23]^=1
                        elif mode=='wrong-pin':blob[24]^=1
                        elif mode=='wrong-opcode':blob[16]=4
                        elif mode=='reserved-byte':blob[56]=1
                        elif mode=='short-decision':blob=blob[:7]
                        elif mode=='trailing-byte':blob+=b'x'
                        else:raise AssertionError('unknown case')
                        os.write(ch._write_decision.fd,blob);ch.abort()
            except BaseException as exc:failure=type(exc).__name__
            finally:
                # Gate cleanup is BEFORE wait. Leaving a GO writer open here
                # would deadlock a known child; logging failure is not an excuse.
                try:ch.abort()
                except BaseException as exc:failure=failure or type(exc).__name__
                try:
                    if p is not None:waits+=1;rc=p.wait()
                finally:
                    try:os.close(bfd)
                    finally:os.close(rootfd)
                out.flush();err.flush();os.fsync(out.fileno());os.fsync(err.fileno())
        status=asdict(ch.status());data=(base/'stdout.bin').read_bytes();errors=(base/'stderr.bin').read_bytes()
        report=dict(mode=mode,local_fake_only=True,pid=None if p is None else p.pid,wait_calls=waits,observed_returncode=rc,
                    caller_failure=failure,channel=status,ready_observation=ready_observation,
                    image_sha256=self.pin,stdout_sha256=sha(data),stderr_sha256=sha(errors),device_print_verified=False)
        put(base/'result.json',(json.dumps(report,indent=2)+'\n').encode())
        self.assertEqual(waits,1);self.assertEqual(errors,b'');self.assertEqual(sha(self.binary.read_bytes()),self.pin)
        self.assertEqual(status['pending_known_descriptors'],0)
        expected_failure={'stop':'AdmissionFault','live-plan':'AdmissionFault','wrong-target':'AdmissionFault',
                          'pipe-directions':'AdmissionFault','pipe-aliases-registry':'AdmissionFault',
                          'missing-pipe-argument':'AdmissionFault','parent-log-failure':'OSError','close-return-loss':'OSError'}
        self.assertEqual(failure,expected_failure.get(mode))  # Never swallow assertions inside the cleanup region.
        journal=registry/(cap[168:200].hex()+'.pjt')
        if mode in ('allow','close-return-loss'):
            self.assertEqual(rc,0)
            facts=verify_fake_success(cap,journal.read_bytes(),data,errors,rc,fault_build=False)
            self.assertEqual(facts['confirmed_bytes'],2807)
            self.assertEqual(facts['native_records'],39)
            if mode=='close-return-loss':
                self.assertEqual(failure,'OSError');self.assertTrue(status['close_uncertain']);self.assertTrue(status['failed'])
                self.assertTrue(status['allow_may_have_been_delivered']);self.assertFalse(status['decision_writer_close_returned'])
            else:self.assertIsNone(failure);self.assertFalse(status['failed'])
        elif mode=='changed-job-after-ready':
            self.assertEqual(rc,2);reply=json.loads(data)
            self.assertEqual(reply['stage'],'job');self.assertFalse(reply['transport_called'])
            self.assertEqual(reply['fake_init_calls'],0);self.assertEqual(reply['bulk_calls'],0)
            self.assertFalse(journal.exists())
        else:
            self.assertEqual(rc,125);reply=json.loads(data)
            self.assertFalse(reply['legacy_main_called']);self.assertEqual(reply['fake_init_calls'],0);self.assertEqual(reply['fake_bulk_calls'],0)
            self.assertFalse(journal.exists())
        return report

    def test_ready_then_allow_uses_existing_checked_core(self):self.run_case('allow')
    def test_explicit_deny_never_enters_old_main(self):self.run_case('deny')
    def test_parent_abort_before_ready(self):self.run_case('abort-before-ready')
    def test_parent_abort_after_ready(self):self.run_case('abort-after-ready')
    def test_stop_after_ready(self):self.run_case('stop')
    def test_known_child_waited_after_parent_log_failure(self):self.run_case('parent-log-failure')
    def test_lost_close_return_does_not_erase_actual_fake_completion(self):self.run_case('close-return-loss')
    def test_live_plan_refused_before_ready(self):self.run_case('live-plan')
    def test_wrong_pid_decision(self):self.run_case('wrong-pid')
    def test_wrong_pin_decision(self):self.run_case('wrong-pin')
    def test_wrong_opcode_decision(self):self.run_case('wrong-opcode')
    def test_nonzero_reserved_decision(self):self.run_case('reserved-byte')
    def test_partial_decision_eof(self):self.run_case('short-decision')
    def test_extra_decision_byte(self):self.run_case('trailing-byte')
    def test_wrong_pipe_directions(self):self.run_case('pipe-directions')
    def test_pipe_cannot_alias_registry(self):self.run_case('pipe-aliases-registry')
    def test_missing_pipe_argument(self):self.run_case('missing-pipe-argument')
    def test_wrong_synthetic_target_before_ready(self):self.run_case('wrong-target')
    def test_ready_does_not_bypass_final_C_job_hash(self):self.run_case('changed-job-after-ready')

if __name__=='__main__':unittest.main()
