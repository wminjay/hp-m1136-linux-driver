"""LOCAL MODELS ONLY: all Popen calls intercepted; no ARM/Linux exec or Pi.

Uses the fixed first-paper candidate and historical ARM fake bytes as data.
Simulated child receipts are labelled models, not newly executed native traces.
"""
from contextlib import ExitStack,redirect_stdout,redirect_stderr
from copy import deepcopy
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from driver_reimplementation import print_linux_parent as lp
from driver_reimplementation.print_native_plan import NativeTarget,make_plan
from driver_reimplementation.print_transaction import VerifiedJob,TransactionFault
from driver_reimplementation.print_parent_receipts import inspect_parent_journal
from tools.test_print_native_receipts import BASE,fixture,normal_model,wire

ROOT=Path(__file__).resolve().parents[1]
CANDIDATE=ROOT/'analysis/reimplementation/print-usb/first-paper/20261115-042641/candidate/bundle'
NORMAL='5e8014f5ef6c94b7fefa7260567fb42abe9eae9410d9c4797c42360fbf47c753'
FAULT='67d328a59b9c2782e606433ed0a92c73885bf9f1e99973c7c3ceb19f4cc6fcbe'
PRODUCTION='7edabd4e3fa3f63afa34981c3dd70a6e8a4cc7aad9bd7762f01d2965e57410ee'
MODEL_RUNTIME={'model-only':{'actual_library_or_loader_validation':False}}

def digest(data):return hashlib.sha256(data).hexdigest()
def put(path,data):
    with path.open('xb') as f:f.write(data)
    path.chmod(0o600)


class LinuxParentTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='m1136-linux-parent-model-');self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name).resolve()
        self.root=self.base/'registry';self.bundle=self.base/'inputs';self.builds=self.base/'builds'
        for p in (self.root,self.bundle,self.builds):p.mkdir(mode=0o700);p.chmod(0o700)
        self.job=(CANDIDATE/'offline-only.job').read_bytes();self.manifest=(CANDIDATE/'manifest.json').read_bytes()
        self.verified=VerifiedJob(self.manifest,self.job,digest(self.manifest),digest(self.job),len(self.job))
        put(self.bundle/'offline-only.job',self.job);put(self.bundle/'manifest.json',self.manifest)
        self.image=(BASE/'fake-cli').read_bytes();self.assertEqual(digest(self.image),NORMAL)
        self.build=self.builds/'backend.data';put(self.build,self.image)
        self.caps=self.capsule('11');put(self.bundle/'plan.bin',self.caps)
        self.policy=lp.make_policy(self.root,plan_sha256=digest(self.caps),build_sha256=NORMAL)
        self.controller=lp.LinuxOfflineController(self.policy,expected_policy_sha256=digest(self.policy))
        self.calls=[];self.waits=0;self.exit=0;self.wait_error=False;self.spawn_error=False
        self.stdout_change=False;self.stop_after_spawn=False

    def capsule(self,label,*,offline=True,target=None):
        fd=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC)
        try:return make_plan(self.verified,fd,approval=bytes.fromhex(label*32),
                             target=target or NativeTarget(1,7,(1,2),'TEST-M1136',100,1000),offline_test=offline)
        finally:os.close(fd)

    def replace_capsule(self,cap):
        # Model INPUT fixture only; not a reserved attempt or a print retry.
        (self.bundle/'plan.bin').write_bytes(cap);self.caps=cap
        self.policy=lp.make_policy(self.root,plan_sha256=digest(cap),build_sha256=NORMAL)
        self.controller=lp.LinuxOfflineController(self.policy,expected_policy_sha256=digest(self.policy))

    def popen_model(self,args,**kwargs):
        self.calls.append((args,kwargs))
        imagefd=kwargs['pass_fds'][2]
        self.assertEqual(kwargs['executable'],'/proc/self/fd/'+str(imagefd))
        self.assertEqual(kwargs['pass_fds'],(self.controller._root.number,self.controller._bundle.number,self.controller._image.number))
        self.assertTrue(kwargs['close_fds']);self.assertEqual(kwargs['stdin'],lp.subprocess.DEVNULL)
        self.assertEqual(fcntl.fcntl(imagefd,fcntl.F_GETFL)&os.O_ACCMODE,os.O_RDONLY)
        self.assertTrue(fcntl.fcntl(imagefd,fcntl.F_GETFD)&fcntl.FD_CLOEXEC)
        self.assertEqual(os.pread(imagefd,len(self.image)+1,0),self.image)
        self.assertEqual(stat.S_IMODE(os.fstat(imagefd).st_mode),0o500)
        self.assertEqual(set(kwargs['env']),{'PATH','LANG','LC_ALL','TZ'})
        self.assertTrue(all(x.close_attempted for x in self.controller._descriptors if x.number==imagefd and x is not self.controller._image))
        if self.spawn_error:raise OSError('model lost constructor return; no real child created')
        if self.stop_after_spawn:self.controller.request_stop()
        outer=self
        class Child:
            pid=12345
            def wait(self):
                outer.waits+=1
                _,records=normal_model(len(outer.job))
                put(outer.root/(outer.caps[168:200].hex()+'.pjt'),wire(outer.caps,records))
                out=json.loads(fixture('complete')[2]);out['confirmed_bytes']=len(outer.job)
                # Historical complete DATA came from fault-cli, not normal fake-cli.
                if outer.controller._policy['build_sha256']==NORMAL:
                    out={k:v for k,v in out.items() if not k.startswith('test_')}
                if outer.stdout_change:out['confirmed_bytes']-=1
                os.write(kwargs['stdout'],(json.dumps(out)+'\n').encode())
                if outer.wait_error:raise OSError('model lost wait result')
                return outer.exit
        return Child()

    def model(self):
        stack=ExitStack()
        def platform_gate(controller):controller._runtime_observations=deepcopy(MODEL_RUNTIME)
        stack.enter_context(patch.object(lp.LinuxOfflineController,'_platform_gate',platform_gate))
        stack.enter_context(patch.object(lp.LinuxOfflineController,'_runtime_files',return_value=deepcopy(MODEL_RUNTIME)))
        original=os.stat
        def cached_procfd(path,*args,**kwargs):
            s=os.fspath(path)
            if isinstance(s,str) and s.startswith('/proc/self/fd/'):
                return os.fstat(int(s.rsplit('/',1)[1]))  # MODEL, not procfs on Darwin.
            return original(path,*args,**kwargs)
        stack.enter_context(patch.object(lp.os,'stat',side_effect=cached_procfd))
        stack.enter_context(patch.object(lp.resource,'getrlimit',return_value=(0,0)))
        stack.enter_context(patch.object(lp.subprocess,'Popen',side_effect=self.popen_model))
        return stack

    def run_model(self):
        with self.model():return self.controller.run(bundle=self.bundle,build=self.build)

    def test_policy_roundtrip_and_distinct_mac_lane(self):
        p=lp.parse_policy(self.policy,digest(self.policy));self.assertEqual(p['build_sha256'],NORMAL)
        from driver_reimplementation.print_parent_rehearsal import parse_policy as mac_parse
        with self.assertRaises(TransactionFault):mac_parse(self.policy,digest(self.policy))
        p['schema']='m1136-offline-parent-policy-v1';data=lp._encoded(p)
        with self.assertRaises(TransactionFault):lp.parse_policy(data,digest(data))

    def test_production_unknown_macho_and_noncli_pins_rejected_without_io(self):
        for pin in (PRODUCTION,'0'*64,'3c520a98736ca91bdf8e92b33d29686970f5819a380ebd2d6cc4e7ee4d7ce1df',
                    '1501251428c683282bf1b91b2e92d3d4ac316862330fbf180a197c8deab7e9f6'):
            p=json.loads(self.policy);p['build_sha256']=pin;data=lp._encoded(p)
            with patch.object(lp.os,'open',side_effect=AssertionError('no IO')):
                with self.assertRaises(TransactionFault):lp.parse_policy(data,digest(data))

    def test_policy_exact_schema_types_and_fault_limits(self):
        for key,value in (('execution_kind','production'),('registry_dev',True),('registry_path','relative'),('extra',1),('faults',{'FSYNC_AT':1})):
            p=json.loads(self.policy);p[key]=value;data=lp._encoded(p)
            with self.assertRaises(TransactionFault):lp.parse_policy(data,digest(data))
        p=json.loads(self.policy);p['build_sha256']=FAULT;p['faults']={'FSYNC_AT':2}
        data=lp._encoded(p);self.assertEqual(lp.parse_policy(data,digest(data))['faults'],{'FSYNC_AT':2})
        for settings in ({'LD_PRELOAD':'x'},{'FSYNC_AT':True},{'WRITE_STYLE':'unknown'},{'NATIVE_COUNT':65538}):
            p['faults']=settings;data=lp._encoded(p)
            with self.assertRaises(TransactionFault):lp.parse_policy(data,digest(data))

    def test_real_darwin_gate_prevents_reservation_or_spawn(self):
        with patch.object(lp.platform,'system',return_value='Darwin'),patch.object(lp.subprocess,'Popen',side_effect=AssertionError('no spawn')):
            r=self.controller.run(bundle=self.bundle,build=self.build)
        self.assertFalse(r['spawn_attempted']);self.assertFalse((self.root/'parent.once').exists())
        self.assertEqual(r['status'],'unknown')
        with self.assertRaises(TransactionFault):self.controller.run(bundle=self.bundle,build=self.build)

    def test_wrong_linux_architecture_rejected_before_runtime_reads(self):
        with patch.object(lp.platform,'system',return_value='Linux'),patch.object(lp.platform,'machine',return_value='aarch64'),\
             patch.object(self.controller,'_runtime_files',side_effect=AssertionError('must not read')):
            with self.assertRaises(TransactionFault):self.controller._platform_gate()

    def test_normal_model_uses_first_page_and_procfd_spawn_contract(self):
        with patch.dict(os.environ,{'LD_PRELOAD':'ignored','M1136_TEST_FSYNC_AT':'1'}):r=self.run_model()
        self.assertEqual(r['status'],'fake-normal-observed');self.assertEqual(len(self.calls),1);self.assertEqual(self.waits,1)
        self.assertTrue(r['child_exit_observed']);self.assertEqual(r['child_returncode'],0)
        self.assertEqual(r['acknowledged_parent_records'],7);self.assertEqual(r['exec_binding'],lp.EXEC_BINDING)
        for key in ('safe_to_retry','device_print_verified','global_gate_released','running_image_attested','loaded_dependencies_attested'):
            self.assertFalse(r[key])
        ledger=inspect_parent_journal((self.root/'parent.once').read_bytes())
        self.assertTrue(ledger['structurally_complete']);self.assertIsNone(ledger['problem'])
        prepared=ledger['records'][1]['data'];self.assertEqual(prepared['job_bytes'],2807)
        self.assertEqual(prepared['runtime_file_observations'],MODEL_RUNTIME)
        self.assertEqual(stat.S_IMODE(self.build.stat().st_mode),0o600)
        self.assertTrue(all(t.close_attempted for t in self.controller._descriptors if t.number is not None))

    def test_fault_cli_normal_model_keeps_fault_counter_schema(self):
        self.image=(BASE/'fault-cli').read_bytes();self.assertEqual(digest(self.image),FAULT)
        self.build.write_bytes(self.image)
        self.policy=lp.make_policy(self.root,plan_sha256=digest(self.caps),build_sha256=FAULT)
        self.controller=lp.LinuxOfflineController(self.policy,expected_policy_sha256=digest(self.policy))
        r=self.run_model();self.assertEqual(r['status'],'fake-normal-observed');self.assertEqual(self.waits,1)

    def test_same_root_new_id_still_blocked_after_normal_model(self):
        self.assertEqual(self.run_model()['status'],'fake-normal-observed')
        seal=(self.root/'parent.once').read_bytes();self.replace_capsule(self.capsule('22'))
        r=self.run_model();self.assertEqual(r['status'],'unknown');self.assertEqual(len(self.calls),1)
        self.assertTrue(r['seal_exists_refusal_observed'])
        self.assertEqual((self.root/'parent.once').read_bytes(),seal)

    def test_live_lane_or_real_target_never_reaches_spawn(self):
        for cap in (self.capsule('33',offline=False),self.capsule('44',target=NativeTarget(1,7,(1,3),'000000000QHDAGR6PR1a',100,1000))):
            # Independent input-rejection model roots, not retries of printer activity.
            with tempfile.TemporaryDirectory(dir=self.base) as tmp:
                self.root=Path(tmp);self.root.chmod(0o700)
                # Rebind each model's root identity, retaining its lane/target.
                from driver_reimplementation.print_native_plan import parse_plan
                p=parse_plan(cap);self.replace_capsule(self.capsule('55',offline=p['offline_test'],target=p['target']))
                r=self.run_model();self.assertEqual(r['status'],'unknown');self.assertEqual(self.calls,[])
                self.assertTrue((self.root/'parent.once').exists())

    def test_changed_job_is_rejected_after_reservation_before_snapshot(self):
        (self.bundle/'offline-only.job').write_bytes(b'x'*len(self.job))
        r=self.run_model();self.assertEqual(r['status'],'unknown');self.assertEqual(self.calls,[])
        self.assertTrue((self.root/'parent.once').exists());self.assertFalse((self.root/'parent-artifacts').exists())

    def test_changed_build_is_not_promoted_to_executable(self):
        self.build.write_bytes(b'x'*len(self.image))
        r=self.run_model();self.assertFalse(r['spawn_attempted']);self.assertEqual(self.calls,[])
        self.assertFalse((self.root/'parent-artifacts').exists())

    def test_parent_log_failure_after_spawn_still_waits_known_child(self):
        original=self.controller._append
        def append(kind,data):
            if kind=='spawn-returned':raise OSError('model parent log failure')
            return original(kind,data)
        with patch.object(self.controller,'_append',side_effect=append):r=self.run_model()
        self.assertEqual(r['status'],'unknown');self.assertEqual(self.waits,1);self.assertTrue(r['child_exit_observed'])
        self.assertTrue(all(t.close_attempted for t in self.controller._descriptors if t.number is not None))

    def test_log_failure_before_spawn_does_not_create_child(self):
        original=self.controller._append
        def append(kind,data):
            if kind=='spawn-intent':raise OSError('model log failure')
            return original(kind,data)
        with patch.object(self.controller,'_append',side_effect=append):r=self.run_model()
        self.assertEqual(self.calls,[]);self.assertFalse(r['spawn_attempted']);self.assertEqual(self.waits,0)

    def test_lost_constructor_return_stays_unknown_without_second_spawn(self):
        self.spawn_error=True;r=self.run_model()
        self.assertEqual(len(self.calls),1);self.assertEqual(self.waits,0)
        self.assertTrue(r['child_may_exist_without_exit_receipt']);self.assertFalse(r['child_exit_observed'])

    def test_lost_wait_return_not_inferred_from_complete_receipts(self):
        self.wait_error=True;r=self.run_model()
        self.assertEqual(self.waits,1);self.assertFalse(r['child_exit_observed']);self.assertIsNone(r['child_returncode'])
        self.assertEqual(r['status'],'unknown');self.assertTrue((self.root/(self.caps[168:200].hex()+'.pjt')).exists())

    def test_reported_exit_differs_from_stdout_candidate(self):
        self.exit=3;r=self.run_model()
        self.assertEqual(r['child_returncode'],3);self.assertEqual(r['status'],'unknown');self.assertEqual(self.waits,1)

    def test_stdout_counter_mismatch_is_not_success(self):
        self.stdout_change=True;r=self.run_model()
        self.assertEqual(r['status'],'unknown');self.assertTrue(r['child_exit_observed'])

    def test_stop_after_spawn_still_waits(self):
        self.stop_after_spawn=True;r=self.run_model()
        self.assertEqual(r['status'],'unknown');self.assertTrue(r['stop_requested']);self.assertEqual(self.waits,1)

    def test_runtime_change_after_intent_prevents_popen(self):
        with self.model(),patch.object(self.controller,'_runtime_files',return_value={'changed':True}):
            r=self.controller.run(bundle=self.bundle,build=self.build)
        self.assertEqual(self.calls,[]);self.assertEqual(r['status'],'unknown')

    def test_stop_during_preexec_checks_blocks_popen(self):
        def runtime():
            self.controller.request_stop();return deepcopy(MODEL_RUNTIME)
        with self.model(),patch.object(self.controller,'_runtime_files',side_effect=runtime):
            r=self.controller.run(bundle=self.bundle,build=self.build)
        self.assertEqual(self.calls,[]);self.assertTrue(r['stop_requested']);self.assertEqual(r['status'],'unknown')

    def test_procfd_identity_mismatch_prevents_popen(self):
        original=os.stat
        def wrong_procfd(path,*args,**kwargs):
            s=os.fspath(path)
            if isinstance(s,str) and s.startswith('/proc/self/fd/'):
                return os.fstat(self.controller._bundle.number)  # Wrong object, real comparator must reject.
            return original(path,*args,**kwargs)
        with self.model(),patch.object(lp.os,'stat',side_effect=wrong_procfd):
            r=self.controller.run(bundle=self.bundle,build=self.build)
        self.assertEqual(self.calls,[]);self.assertEqual(r['status'],'unknown')

    def test_writer_close_error_prevents_readonly_handoff_and_spawn(self):
        original=os.close;losses=[]
        def close(fd):
            s=os.fstat(fd);mode=fcntl.fcntl(fd,fcntl.F_GETFL)&os.O_ACCMODE
            if stat.S_ISREG(s.st_mode) and stat.S_IMODE(s.st_mode)==0o500 and mode==os.O_RDWR:
                losses.append(fd);original(fd);raise OSError('model writer close return lost')
            return original(fd)
        with self.model(),patch.object(lp.os,'close',side_effect=close):
            r=self.controller.run(bundle=self.bundle,build=self.build)
        self.assertEqual(len(losses),1);self.assertTrue(r['close_uncertain']);self.assertEqual(self.calls,[])
        self.assertIsNone(self.controller._image)

    def runtime_fixture(self,*,owner=0,expected=None):
        path=self.base/'runtime-model.data';raw=b'not an executable or real runtime\n';put(path,raw)
        inode=path.stat().st_ino;original_stat=os.stat;original_fstat=os.fstat
        def adjusted(s):
            if s.st_ino!=inode:return s
            fields={key:getattr(s,key) for key in dir(s) if key.startswith('st_')}
            fields['st_uid']=owner
            return SimpleNamespace(**fields)
        stack=ExitStack()
        stack.enter_context(patch.object(lp,'RUNTIME_FILES',{str(path):(len(raw),expected or digest(raw))}))
        stack.enter_context(patch.object(lp.os,'stat',side_effect=lambda *a,**k:adjusted(original_stat(*a,**k))))
        stack.enter_context(patch.object(lp.os,'fstat',side_effect=lambda *a,**k:adjusted(original_fstat(*a,**k))))
        return path,raw,stack

    def test_runtime_reader_matches_bytes_and_closes_known_descriptor(self):
        path,raw,stack=self.runtime_fixture()
        with stack:observed=self.controller._runtime_files()
        self.assertEqual(observed[str(path)]['sha256'],digest(raw))
        self.assertEqual(observed[str(path)]['bytes'],len(raw))
        self.assertEqual(len(self.controller._descriptors),1)
        self.assertTrue(self.controller._descriptors[0].close_attempted)

    def test_runtime_reader_rejects_digest_mismatch_and_closes(self):
        path,raw,stack=self.runtime_fixture(expected='0'*64)
        with stack:
            with self.assertRaises(TransactionFault):self.controller._runtime_files()
        self.assertTrue(self.controller._descriptors[0].close_attempted)

    def test_runtime_reader_rejects_nonroot_owner_before_open(self):
        path,raw,stack=self.runtime_fixture(owner=12345)
        with stack,patch.object(lp.os,'open',side_effect=AssertionError('must not open')):
            with self.assertRaises(TransactionFault):self.controller._runtime_files()
        self.assertEqual(self.controller._descriptors,[])

    def test_runtime_reader_io_error_still_closes_known_fd(self):
        path,raw,stack=self.runtime_fixture()
        with stack,patch.object(lp.os,'read',side_effect=OSError('model read failure')):
            with self.assertRaises(OSError):self.controller._runtime_files()
        self.assertTrue(self.controller._descriptors[0].close_attempted)

    def run_rehearsal_model(self,*,first_unknown=False,platform_ok=True):
        from tools import rehearse_print_linux_parent as runner
        inputs=self.base/'fixtures';inputs.mkdir(mode=0o700)
        put(inputs/'manifest.json',self.manifest);put(inputs/'offline-only.job',self.job)
        output=self.base/'runner-output';calls=[]
        class StubController:
            def __init__(self,policy,*,expected_policy_sha256):
                self.policy=lp.parse_policy(policy,expected_policy_sha256)
            def request_stop(self):pass
            def run(self,*,bundle,build):
                calls.append(bundle)
                marker=Path(self.policy['registry_path'])/'parent.once'
                if marker.exists():return dict(status='unknown',spawn_attempted=False,spawn_returned=False,
                                               child_exit_observed=False,child_returncode=None,seal_exists_refusal_observed=True)
                put(marker,b'LOCAL ORCHESTRATION MODEL ONLY')
                return dict(status='unknown' if first_unknown else 'fake-normal-observed',spawn_attempted=True,spawn_returned=True,
                            child_exit_observed=not first_unknown,child_returncode=None if first_unknown else 0,seal_exists_refusal_observed=False)
        previous=os.umask(0o077)
        try:
            with patch.object(runner,'ROOT',self.base),patch.object(runner,'linux_platform_ok',return_value=platform_ok),\
                 patch.object(runner,'LinuxOfflineController',StubController),patch.object(runner.signal,'signal'),\
                 patch.object(runner.resource,'setrlimit'),patch.object(runner.sys,'argv',['runner','--execute-offline','--output-dir',str(output),'--build',str(self.build)]),\
                 patch.object(lp.subprocess,'Popen',side_effect=AssertionError('no real spawn')),redirect_stdout(io.StringIO()),redirect_stderr(io.StringIO()):
                code=runner.main()
        finally:os.umask(previous)
        return code,output,calls

    def test_rehearsal_normal_then_prescribed_same_root_refusal_model(self):
        code,output,calls=self.run_rehearsal_model()
        self.assertEqual(code,0);self.assertEqual(len(calls),2)
        report=json.loads((output/'report.json').read_bytes())
        self.assertEqual(report['native_children_observed'],1);self.assertTrue(report['new_id_refused_without_spawn'])
        self.assertFalse(report['device_print_verified'])

    def test_rehearsal_unknown_first_result_never_runs_second_control(self):
        code,output,calls=self.run_rehearsal_model(first_unknown=True)
        self.assertEqual(code,2);self.assertEqual(len(calls),1)
        self.assertTrue((output/'result-1.json').exists());self.assertFalse((output/'input-2').exists())
        self.assertFalse((output/'report.json').exists())

    def test_rehearsal_wrong_platform_creates_no_output(self):
        code,output,calls=self.run_rehearsal_model(platform_ok=False)
        self.assertEqual(code,2);self.assertEqual(calls,[]);self.assertFalse(output.exists())

    def test_rehearsal_default_is_help_without_file_or_process_work(self):
        from tools import rehearse_print_linux_parent as runner
        with patch.object(runner.sys,'argv',['runner']),patch.object(runner,'read_regular',side_effect=AssertionError('no files')),\
             patch.object(lp.subprocess,'Popen',side_effect=AssertionError('no spawn')),redirect_stdout(io.StringIO()):
            self.assertEqual(runner.main(),0)

    def test_cli_default_is_help_only(self):
        from tools import print_linux_parent as cli
        with patch.object(cli.sys,'argv',['print_linux_parent']),patch.object(lp.subprocess,'Popen',side_effect=AssertionError('no spawn')),redirect_stdout(io.StringIO()) as output:
            self.assertEqual(cli.main(),0)
        self.assertIn('--execute-offline',output.getvalue())


if __name__=='__main__':unittest.main()
