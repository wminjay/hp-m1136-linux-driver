"""Local integrated gated-parent qualification: Linux models + actual Mac fakes.

Real native cases run only with the validator's explicit local-test flag; only
previously audited fixed gate images can be selected. No Pi/production action.
"""
from contextlib import ExitStack
import fcntl
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from driver_reimplementation import print_gated_parent as g
from driver_reimplementation import print_fake_admission as channel
from driver_reimplementation.print_native_plan import NativeTarget,make_plan
from driver_reimplementation.print_transaction import VerifiedJob,TransactionFault
from driver_reimplementation.print_parent_receipts import inspect_parent_journal
from tools.test_print_native_receipts import normal_model,wire

ROOT=Path(__file__).resolve().parents[1]
BUILD_ROOT=ROOT/'analysis/reimplementation/print-usb/fake-admission/20261117-024539-341123'
CANDIDATE=ROOT/'analysis/reimplementation/print-usb/first-paper/20261115-042641/candidate/bundle'
NORMAL='9a3aa51c00963f2cff3448d3f5ab933e07f40db4d1a24499100deddb26b7a679'
SANITIZED='aabb947d0f03af5b5add345a2152ac04865efd9ca513f6d4d392b2e41f10602b'

def sha(data):return hashlib.sha256(data).hexdigest()
def put(p,data):
    with p.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
    p.chmod(0o600)
def fixture(base,pin=NORMAL,decision='allow-fake',label=b'\x61'*32):
    root=base/'registry';bundle=base/'input'
    for d in (root,bundle):d.mkdir(mode=0o700);d.chmod(0o700)
    manifest=(CANDIDATE/'manifest.json').read_bytes();data=(CANDIDATE/'offline-only.job').read_bytes()
    job=VerifiedJob(manifest,data,channel.MANIFEST_SHA,channel.JOB_SHA,2807)
    fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC)
    try:cap=make_plan(job,fd,approval=label,target=NativeTarget(1,7,(1,2),'TEST-M1136',100,1000),offline_test=True)
    finally:os.close(fd)
    for n,b in (('plan.bin',cap),('manifest.json',manifest),('offline-only.job',data)):put(bundle/n,b)
    policy=g.make_policy(root,plan_sha256=sha(cap),build_sha256=pin,decision=decision)
    put(base/'policy.json',policy)
    return root,bundle,cap,g.GatedFakeController(policy,expected_policy_sha256=sha(policy))

def ledger(root):return g.inspect_gated_parent_journal((root/'parent.once').read_bytes())

class ModelTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='m1136-gated-parent-model-');self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name).resolve();self.root,self.bundle,self.cap,self.c=fixture(self.base)
        self.build=BUILD_ROOT/'fake-admission-normal';self.assertEqual(sha(self.build.read_bytes()),NORMAL)
        self.spawns=0;self.waits=0;self.linux=False;self.model_reads=[]

    def use_linux_model(self,source_mode=0o400):
        # Use only a private copy of the Darwin fixture with a mocked Popen.
        # Never chmod the audited fixture or use a returned ARM artifact here.
        copy=self.base/'source.data';put(copy,self.build.read_bytes());copy.chmod(source_mode)
        self.build=copy;self.linux=True

    def popen(self,argv,**kw):
        self.spawns+=1;fds=kw['pass_fds'];self.assertEqual(len(fds),5);self.assertEqual(len(set(fds)),5)
        self.assertEqual(fcntl.fcntl(fds[2],fcntl.F_GETFL)&os.O_ACCMODE,os.O_RDONLY)
        self.assertEqual(os.fstat(fds[2]).st_mode&0o777,0o500)
        self.assertEqual(tuple(map(int,argv[8:10])),fds[3:])
        self.assertEqual(tuple(map(int,argv[5:7])),fds[:2])
        self.assertTrue(kw['close_fds']);self.assertEqual(set(kw['env']),{'PATH','LANG','LC_ALL','TZ'})
        if self.linux:
            self.assertEqual(kw['executable'],'/proc/self/fd/'+str(fds[2]))
            source=self.build.stat();image=os.fstat(fds[2])
            self.assertEqual(source.st_mode&0o777,0o400)
            self.assertNotEqual((source.st_dev,source.st_ino),(image.st_dev,image.st_ino))
        ready=os.dup(fds[3]);decision=os.dup(fds[4]);self.model_reads.append(decision)
        os.write(ready,channel._packet(1,12345,bytes.fromhex(sha(self.cap))));os.close(ready)
        outer=self
        class Child:
            pid=12345
            def wait(self):
                outer.waits+=1
                b=os.read(decision,65);extra=os.read(decision,1);os.close(decision);outer.model_reads.remove(decision)
                if b==channel._packet(2,12345,bytes.fromhex(sha(outer.cap))) and not extra:
                    _,events=normal_model(2807);put(outer.root/(outer.cap[168:200].hex()+'.pjt'),wire(outer.cap,events))
                    data=(BUILD_ROOT/'cases-normal/test_ready_then_allow_uses_existing_checked_core/stdout.bin').read_bytes()
                    os.write(kw['stdout'],data);return 0
                data=dict(admission_test_only=True,legacy_main_called=False,ready_bytes=64,ready_close_returned=1,
                          complete_decision_eof_observed=int(len(b)==64 and not extra),decision_close_returned=1,
                          pipe_close_uncertain=0,fake_init_calls=0,fake_bulk_calls=0,safe_to_retry=False,device_print_verified=False)
                os.write(kw['stdout'],json.dumps(data).encode());return 125
        return Child()

    def model(self):
        stack=ExitStack()
        def gate():
            if self.linux:self.c._lane='linux';self.c._runtime_observations={'model':True}
        stack.enter_context(patch.object(self.c,'_platform_gate',side_effect=gate))
        stack.enter_context(patch.object(self.c,'_runtime_files',return_value={'model':True}))
        # Linux branch only: explicit synthetic observation, never real procfs.
        stack.enter_context(patch.object(self.c,'_child_mapping_observation',return_value={'model':True}))
        original=os.stat
        def st(p,*args,**kw):
            if isinstance(p,str) and p.startswith('/proc/self/fd/'):return os.fstat(int(p.rsplit('/',1)[1]))
            return original(p,*args,**kw)
        stack.enter_context(patch.object(g.os,'stat',side_effect=st))
        stack.enter_context(patch.object(g.resource,'getrlimit',return_value=(0,0)))
        stack.enter_context(patch.object(g.subprocess,'Popen',side_effect=self.popen))
        return stack

    def run_model(self):
        with self.model():return self.c.run(bundle=self.bundle,build=self.build)

    def test_normal_full_eleven_records(self):
        r=self.run_model();self.assertEqual(r['status'],'fake-normal-observed');self.assertEqual(self.spawns,self.waits)
        self.assertEqual(r['acknowledged_parent_records'],11)
        read=ledger(self.root);self.assertEqual([x['kind'] for x in read['records']],list(g.KINDS))
        self.assertTrue(read['structurally_complete']);self.assertFalse(read['checkpoint_returns_inferable'])
        self.assertTrue(r['decision_intent_checkpoint_returned']);self.assertTrue(r['decision_returned'])
        self.assertEqual(r['channel']['accepted_decision_bytes'],64)
        for k in ('production_authorized','device_print_verified','safe_to_retry','service_window_checked','running_image_attested'):
            self.assertFalse(r[k])
        self.assertIsNotNone(inspect_parent_journal((self.root/'parent.once').read_bytes())['problem'])

    def test_linux_five_fd_contract_is_only_a_model(self):
        self.use_linux_model();r=self.run_model()
        self.assertEqual(self.build.stat().st_mode&0o777,0o400);self.assertEqual(sha(self.build.read_bytes()),NORMAL)
        self.assertEqual(r['status'],'fake-normal-observed');self.assertEqual(r['exec_binding'],g.LINUX_BINDING)
        self.assertEqual(self.spawns,1);self.assertEqual(self.waits,1)

    def test_linux_model_refuses_writable_source_before_snapshot(self):
        self.use_linux_model(0o600);r=self.run_model()
        self.assertFalse(r['spawn_attempted']);self.assertEqual(self.spawns,0)
        self.assertEqual(self.build.stat().st_mode&0o777,0o600)
        self.assertFalse((self.root/g.ARTIFACTS).exists())

    def test_linux_model_refuses_executable_source_before_snapshot(self):
        self.use_linux_model(0o500);r=self.run_model()
        self.assertFalse(r['spawn_attempted']);self.assertEqual(self.spawns,0)
        self.assertEqual(self.build.stat().st_mode&0o777,0o500)
        self.assertFalse((self.root/g.ARTIFACTS).exists())

    def test_unqualified_production_old_arm_and_old_mac_rejected(self):
        for pin in ('7edabd4e3fa3f63afa34981c3dd70a6e8a4cc7aad9bd7762f01d2965e57410ee',
                    '5e8014f5ef6c94b7fefa7260567fb42abe9eae9410d9c4797c42360fbf47c753',
                    '3c520a98736ca91bdf8e92b33d29686970f5819a380ebd2d6cc4e7ee4d7ce1df',
                    'c2dfa805419667a91051b134fae83acc7a489fef7cbdc11679cf95314dc7fb68','0'*64):
            p=dict(self.c._policy);p['build_sha256']=pin;b=g._encoded(p)
            with patch.object(g.os,'open',side_effect=AssertionError('no IO')):
                with self.assertRaises(TransactionFault):g.parse_policy(b,sha(b))
        self.assertEqual(dict(g.LINUX_GATE_BUILDS),{})

    def test_wrong_platform_no_root_reservation(self):
        with patch.object(g.platform,'system',return_value='Linux'),patch.object(g.subprocess,'Popen',side_effect=AssertionError('no spawn')):
            r=self.c.run(bundle=self.bundle,build=self.build)
        self.assertFalse(r['spawn_attempted']);self.assertFalse((self.root/'parent.once').exists())

    def test_live_plan_rejection_consumes_root_without_spawn(self):
        cap=bytearray(self.cap);cap[8]=0;self.cap=bytes(cap);(self.bundle/'plan.bin').write_bytes(self.cap)
        p=dict(self.c._policy);p['plan_sha256']=sha(self.cap);b=g._encoded(p);self.c=g.GatedFakeController(b,expected_policy_sha256=sha(b))
        r=self.run_model();self.assertFalse(r['spawn_attempted']);self.assertTrue((self.root/'parent.once').exists())
        self.assertEqual(r['status'],'unknown')

    def test_policy_exact_schema_and_old_reader_refusal(self):
        for key,value in (('decision',True),('decision','production'),('execution_kind','audited-fake-only'),('registry_dev',True),('extra',1)):
            p=dict(self.c._policy);p[key]=value;b=g._encoded(p)
            with self.assertRaises(TransactionFault):g.parse_policy(b,sha(b))
        from driver_reimplementation.print_linux_parent import parse_policy
        with self.assertRaises(TransactionFault):parse_policy(self.c._policy_bytes,self.c._policy_sha)

    def test_duplicate_object_refuses_without_second_spawn(self):
        self.run_model()
        with self.assertRaises(TransactionFault):self.run_model()
        self.assertEqual(self.spawns,1)

    def test_new_id_same_root_does_not_spawn(self):
        self.run_model();before=(self.root/'parent.once').read_bytes()
        cap=bytearray(self.cap);cap[168:200]=b'\x62'*32;self.cap=bytes(cap);(self.bundle/'plan.bin').write_bytes(self.cap)
        p=g.make_policy(self.root,plan_sha256=sha(self.cap),build_sha256=NORMAL,decision='allow-fake')
        self.c=g.GatedFakeController(p,expected_policy_sha256=sha(p));r=self.run_model()
        self.assertTrue(r['seal_exists_refusal_observed']);self.assertFalse(r['spawn_attempted']);self.assertEqual(self.spawns,1)
        self.assertEqual((self.root/'parent.once').read_bytes(),before)

    def test_old_parent_seal_also_blocks(self):
        put(self.root/'parent.once',b'M1136PARENT\x01')
        r=self.run_model();self.assertTrue(r['seal_exists_refusal_observed']);self.assertEqual(self.spawns,0)

    def test_go_cannot_precede_acknowledged_intent(self):
        real=self.c._append;seen=[];original=channel.FakeAdmissionChannel.decide
        def append(kind,data):
            result=real(kind,data);seen.append(kind);return result
        def decide(c,value):
            self.assertEqual(seen[-1],'decision-intent');self.assertTrue(self.c._decision_checkpoint_returned)
            self.assertEqual(self.c._ledger.sequence,7)
            return original(c,value)
        with patch.object(self.c,'_append',side_effect=append),patch.object(channel.FakeAdmissionChannel,'decide',decide):
            self.assertEqual(self.run_model()['status'],'fake-normal-observed')

    def test_reader_truncation_corruption_and_version_separation(self):
        self.run_model();raw=(self.root/'parent.once').read_bytes()
        for n in (*range(len(g.MAGIC)+1),len(raw)-1):
            r=g.inspect_gated_parent_journal(raw[:n]);self.assertFalse(r['structurally_complete'])
        for b in (raw+b'x',b'M1136PARENT\x01',raw[:-1]+bytes([raw[-1]^1])):
            self.assertIsNotNone(g.inspect_gated_parent_journal(b)['problem'])
        read=ledger(self.root);self.assertTrue(read['decision_intent_record_present']);self.assertFalse(read['checkpoint_returns_inferable'])

    def test_input_byte_change_before_snapshot_no_spawn(self):
        (self.bundle/'offline-only.job').write_bytes(b'X'*2807)
        r=self.run_model();self.assertEqual(r['status'],'unknown');self.assertFalse(r['spawn_attempted'])
        self.assertTrue((self.root/'parent.once').exists())

    def test_denial_stdout_is_exact_and_not_a_retry_grant(self):
        raw=(BUILD_ROOT/'cases-normal/test_explicit_deny_never_enters_old_main/stdout.bin').read_bytes()
        facts=g._gate_denial(raw,b'',125,None);self.assertFalse(facts['safe_to_retry'])
        for key,value in (('legacy_main_called',True),('fake_init_calls',1),('ready_bytes',65),
                          ('ready_close_returned',True),('extra',0)):
            out=json.loads(raw);out[key]=value
            with self.assertRaises(TransactionFault):g._gate_denial(json.dumps(out).encode(),b'',125,None)
        for err,code,native in ((b'x',125,None),(b'',0,None),(b'',125,b'')):
            with self.assertRaises(TransactionFault):g._gate_denial(raw,err,code,native)

    def test_reader_rejects_early_positive_end_even_with_valid_hashes(self):
        chain=hashlib.sha256(g.MAGIC).digest();wire_bytes=g.MAGIC
        for seq,(kind,data) in enumerate((('reserved',{}),('end',{'status':'fake-normal-observed'}))):
            payload=g._encoded(dict(kind=kind,data=data,execution_kind=g.EXECUTION_KIND))
            prefix=g.struct.pack('>II',seq,len(payload));chain=hashlib.sha256(chain+prefix+payload).digest()
            wire_bytes+=prefix+chain+payload
        read=g.inspect_gated_parent_journal(wire_bytes)
        self.assertFalse(read['structurally_complete']);self.assertIsNotNone(read['problem'])
        self.assertEqual(len(read['records']),1)


@unittest.skipUnless(os.environ.get('M1136_GATED_PARENT_TESTS')=='local-reviewed-fakes','explicit local qualification only')
class NativeParentTests(unittest.TestCase):
    def setUp(self):
        variant=os.environ['M1136_GATED_VARIANT'];self.assertIn(variant,('normal','sanitized'))
        self.pin=NORMAL if variant=='normal' else SANITIZED
        self.build=BUILD_ROOT/('fake-admission-'+variant);self.assertEqual(sha(self.build.read_bytes()),self.pin)
        self.base=Path(os.environ['M1136_GATED_CASE_ROOT'])/self._testMethodName;self.base.mkdir(mode=0o700)
        decision='deny-fake' if self._testMethodName=='test_explicit_deny_records_full_path' else 'allow-fake'
        self.root,self.bundle,self.cap,self.c=fixture(self.base,self.pin,decision)
        self.spawn_calls=0;self.wait_calls=0;self.witness=[];self.hidden=[]

    def execute(self,mode='normal'):
        real_spawn=self.c._spawn;real_append=self.c._append;real_fsync=os.fsync;real_close=os.close;real_write=os.write
        real_decide=channel.FakeAdmissionChannel.decide
        injected=[];outer=self
        def spawn(argv,env):
            self.spawn_calls+=1;p=real_spawn(argv,env)
            if mode=='lost-spawn-return':self.hidden.append(p);raise OSError('model lost Popen return after real launch')
            class Child:
                pid=p.pid
                def wait(self):
                    outer.wait_calls+=1;rc=p.wait();outer.witness.append(rc)
                    if mode=='lost-wait-return':raise OSError('model lost wait return after actual reap')
                    return rc
            return Child()
        def append(kind,data):
            if mode=='log-'+kind and not injected:
                injected.append(kind);raise OSError('injected log boundary BEFORE append')
            result=real_append(kind,data)
            if kind=='decision-intent':
                if mode=='lost-intent-return':injected.append(kind);raise OSError('injected lost successful append return')
                if mode=='stop-after-intent':self.c.request_stop()
            if kind=='checks' and mode=='changed-after-checks':
                path=self.root/'parent-artifacts/bundle/offline-only.job';old=path.read_bytes();put(self.base/'job-before.data',old)
                b=bytearray(old);b[100]^=1;path.write_bytes(b)
            return result
        def sync(fd):
            real_fsync(fd)
            if self.c._ledger is not None and self.c._ledger.pending_kind=='decision-intent' and not injected:
                selected=self.c._ledger.descriptor.number if mode=='intent-file-sync-loss' else self.c._root.number
                if mode in ('intent-file-sync-loss','intent-root-sync-loss') and fd==selected:
                    injected.append(mode);raise OSError('injected loss AFTER actual fsync')
        def close(fd):
            real_close(fd)
            if not injected:
                if mode=='decision-close-loss' and self.c._channel is not None and self.c._channel._write_decision is not None and fd==self.c._channel._write_decision.fd:
                    injected.append(mode);raise OSError('injected loss AFTER actual GO writer close')
                if mode=='seal-close-loss' and self.c._stage=='close' and fd==self.c._ledger.descriptor.number:
                    injected.append(mode);raise OSError('injected loss AFTER actual seal close')
        def write(fd,data):
            if self.c._channel is not None and self.c._channel._write_decision is not None and fd==self.c._channel._write_decision.fd:
                if mode=='partial-go':
                    if not injected:injected.append(mode);return real_write(fd,data[:7])
                    raise OSError('injected write failure after prefix')
                if mode=='lost-go-write-return' and not injected:
                    real_write(fd,data);injected.append(mode);raise OSError('injected lost full GO write return')
            return real_write(fd,data)
        def decide(ch,allow):
            if mode=='changed-after-final-check':
                path=self.root/'parent-artifacts/bundle/offline-only.job';old=path.read_bytes();put(self.base/'job-before.data',old)
                b=bytearray(old);b[100]^=1;path.write_bytes(b)
            return real_decide(ch,allow)
        with ExitStack() as s:
            s.enter_context(patch.object(self.c,'_spawn',side_effect=spawn));s.enter_context(patch.object(self.c,'_append',side_effect=append))
            s.enter_context(patch.object(g.os,'fsync',side_effect=sync));s.enter_context(patch.object(g.os,'close',side_effect=close))
            s.enter_context(patch.object(g.os,'write',side_effect=write));s.enter_context(patch.object(channel.FakeAdmissionChannel,'decide',decide))
            result=self.c.run(bundle=self.bundle,build=self.build)
        # Only the test observer knows a deliberately hidden Popen object. Reap
        # it once outside the controller; do NOT upgrade controller uncertainty.
        for child in self.hidden:self.witness.append(child.wait())
        record=dict(mode=mode,result=result,spawn_calls=self.spawn_calls,controller_wait_calls=self.wait_calls,
                    supplemental_test_observer_returns=self.witness,injected_faults=injected,local_fake_only=True)
        put(self.base/'result.json',(json.dumps(record,indent=2)+'\n').encode())
        self.assertEqual(self.spawn_calls,1);self.assertEqual(self.wait_calls,0 if mode=='lost-spawn-return' else 1)
        faults={'log-spawn-returned':'spawn-returned','log-checks':'checks','log-decision-intent':'decision-intent',
                'log-decision-returned':'decision-returned','lost-intent-return':'decision-intent'}
        for name in ('intent-file-sync-loss','intent-root-sync-loss','decision-close-loss','seal-close-loss','partial-go','lost-go-write-return'):
            faults[name]=name
        self.assertEqual(injected,[faults[mode]] if mode in faults else [])
        self.assertEqual(sha(self.build.read_bytes()),self.pin)
        self.assertEqual(result['channel']['pending_known_descriptors'],0)
        self.assertTrue(all(t.close_attempted for t in self.c._descriptors if t.number is not None))
        for k in ('safe_to_retry','global_gate_released','device_print_verified','production_authorized','service_window_checked'):
            self.assertFalse(result[k])
        return result

    def test_normal_full_eleven_record_pipeline(self):
        r=self.execute();self.assertEqual(r['status'],'fake-normal-observed');self.assertEqual(r['child_returncode'],0)
        self.assertEqual(r['acknowledged_parent_records'],11);self.assertEqual(r['receipt_observation']['native_records'],39)
        self.assertEqual([x['kind'] for x in ledger(self.root)['records']],list(g.KINDS))

    def test_explicit_deny_records_full_path(self):
        r=self.execute();self.assertEqual(r['status'],'fake-denied-observed');self.assertEqual(r['child_returncode'],125)
        self.assertEqual(r['acknowledged_parent_records'],11);self.assertEqual(r['native_journal_presence'],'absent')
        self.assertFalse(r['channel']['allow_may_have_been_delivered'])

    def check_before_go(self,mode):
        r=self.execute(mode);self.assertEqual(r['status'],'unknown');self.assertEqual(r['child_returncode'],125)
        self.assertFalse(r['channel']['decision_write_attempted']);self.assertEqual(r['native_journal_presence'],'absent')
        self.assertEqual(r['receipt_observation']['classification'],'fake-gate-denial-reported');return r

    def test_spawn_return_log_loss_still_waits(self):self.check_before_go('log-spawn-returned')
    def test_checks_log_loss_no_go(self):self.check_before_go('log-checks')
    def test_intent_log_loss_no_go(self):self.check_before_go('log-decision-intent')
    def test_stop_after_intent_no_go(self):self.check_before_go('stop-after-intent')
    def test_changed_inputs_after_checks_no_go(self):self.check_before_go('changed-after-checks')

    def test_intent_file_sync_loss_keeps_complete_frame_but_no_go(self):
        r=self.check_before_go('intent-file-sync-loss')
        self.assertFalse(r['decision_intent_checkpoint_returned']);self.assertTrue(r['parent_journal_failed'])
        self.assertTrue(ledger(self.root)['decision_intent_record_present']);self.assertEqual(r['acknowledged_parent_records'],6)

    def test_intent_root_sync_loss_keeps_complete_frame_but_no_go(self):
        r=self.check_before_go('intent-root-sync-loss')
        self.assertFalse(r['decision_intent_checkpoint_returned']);self.assertTrue(r['parent_journal_failed'])
        self.assertTrue(ledger(self.root)['decision_intent_record_present']);self.assertEqual(r['acknowledged_parent_records'],6)

    def test_lost_successful_intent_return_does_not_grant_go(self):
        r=self.check_before_go('lost-intent-return');self.assertFalse(r['decision_intent_checkpoint_returned'])
        self.assertTrue(ledger(self.root)['decision_intent_record_present'])

    def check_after_go(self,mode):
        r=self.execute(mode);self.assertEqual(r['status'],'unknown');self.assertEqual(r['child_returncode'],0)
        self.assertTrue(r['decision_intent_checkpoint_returned']);self.assertTrue(r['channel']['allow_may_have_been_delivered'])
        self.assertEqual(r['receipt_observation']['classification'],'fake-normal-observed')
        self.assertEqual(r['receipt_observation']['confirmed_bytes'],2807);return r

    def test_decision_return_log_loss_preserves_native_completion(self):self.check_after_go('log-decision-returned')
    def test_decision_close_return_loss_preserves_native_completion(self):
        r=self.check_after_go('decision-close-loss');self.assertTrue(r['close_uncertain']);self.assertFalse(r['decision_returned'])
        self.assertFalse(r['channel']['decision_writer_close_returned'])

    def test_full_go_write_return_loss_can_still_complete_native(self):
        r=self.check_after_go('lost-go-write-return');self.assertEqual(r['channel']['accepted_decision_bytes'],0)
        self.assertTrue(r['channel']['decision_write_attempted'])

    def test_partial_go_followed_by_error_remains_unknown(self):
        r=self.execute('partial-go');self.assertEqual(r['status'],'unknown');self.assertEqual(r['child_returncode'],125)
        self.assertEqual(r['channel']['accepted_decision_bytes'],7);self.assertTrue(r['channel']['allow_may_have_been_delivered'])
        self.assertEqual(r['native_journal_presence'],'absent')

    def test_lost_wait_return_does_not_infer_exit_from_files(self):
        r=self.execute('lost-wait-return');self.assertEqual(r['status'],'unknown');self.assertFalse(r['child_exit_observed'])
        self.assertIsNone(r['child_returncode']);self.assertTrue(r['child_may_exist_without_exit_receipt'])
        self.assertIsNone(r['receipt_observation']);self.assertEqual(self.witness,[0])
        self.assertTrue((self.root/(self.cap[168:200].hex()+'.pjt')).exists())

    def test_lost_spawn_return_closes_pipes_without_invented_wait(self):
        r=self.execute('lost-spawn-return');self.assertEqual(r['status'],'unknown');self.assertFalse(r['spawn_returned'])
        self.assertFalse(r['child_exit_observed']);self.assertIsNone(r['child_pid']);self.assertTrue(r['child_may_exist_without_exit_receipt'])
        self.assertEqual(self.witness,[125]);self.assertFalse(r['channel']['decision_write_attempted'])

    def test_lost_seal_close_keeps_end_candidate_but_result_unknown(self):
        r=self.check_after_go('seal-close-loss');self.assertTrue(r['file_close_uncertain']);self.assertTrue(r['parent_journal_failed'])
        self.assertEqual(ledger(self.root)['records'][-1]['data']['status'],'fake-normal-observed')

    def test_original_C_hash_check_survives_post_gate_input_change(self):
        r=self.execute('changed-after-final-check');self.assertEqual(r['status'],'unknown');self.assertEqual(r['child_returncode'],2)
        self.assertEqual(r['native_journal_presence'],'absent');self.assertTrue(r['decision_returned'])
        out=json.loads((self.root/'parent-artifacts/stdout.bin').read_bytes())
        self.assertFalse(out['transport_called']);self.assertEqual(out['stage'],'job');self.assertEqual(out['fake_init_calls'],0)

if __name__=='__main__':unittest.main()
