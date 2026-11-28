"""Pinned fake child only. Temporary synthetic fault fixtures, no real USB."""
import hashlib
import json
import os
from pathlib import Path
import resource
import struct
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

from driver_reimplementation import print_parent_rehearsal as pp
from driver_reimplementation.print_parent_receipts import inspect_parent_journal, verify_fake_success, PARENT_MAGIC
from driver_reimplementation.print_native_plan import NativeTarget, make_plan, parse_plan
from driver_reimplementation.print_transaction import VerifiedJob, TransactionFault
from driver_reimplementation.print_export import export_bundle
from driver_reimplementation.print_input import prepare_job
from driver_reimplementation.print_render import RenderPlan
from driver_reimplementation.print_zjs import MonoPage


def sha(data): return hashlib.sha256(data).hexdigest()


class ParentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.builds = {}
        for name in ('CLI','FAULTS'):
            key = 'M1136_PARENT_'+name
            path = Path(os.environ.get(key+'_BIN','missing'))
            pin = os.environ.get(key+'_SHA256')
            if not path.is_absolute() or pin not in pp.AUDITED_FAKE_BUILDS or sha(path.read_bytes()) != pin:
                raise RuntimeError('Explicit pinned previously audited fake executable required')
            if pp.AUDITED_FAKE_BUILDS[pin] != (name=='FAULTS'):
                raise RuntimeError('Wrong fake variant')
            cls.builds[name] = (path.read_bytes(),pin)
        if resource.getrlimit(resource.RLIMIT_CORE)[0] != 0:
            raise RuntimeError('Run through validator with core dumps disabled')

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='m1136-parent-test-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.root.chmod(0o700)
        self.counter = 0
        self.prepared = prepare_job((b'P5\n2 2\n255\n\0\x7f\x80\xff',),
                         MonoPage(2,2,600,600,9,7,0,0),RenderPlan(0,False,0,0,'threshold',128,0,0),
                         stripe_height=128,codec='two-line-at16',max_job_bytes=10000)

    def case(self, *, faults=None, registry=None, key='CLI', offline=True):
        self.counter += 1
        directory = self.root/str(self.counter); directory.mkdir(mode=0o700)
        if registry is None:
            registry = directory/'registry'; registry.mkdir(mode=0o700)
        bundle = directory/'source'; export_bundle(self.prepared,bundle)
        manifest = (bundle/'manifest.json').read_bytes()
        data = self.prepared.job
        job = VerifiedJob(manifest,data,sha(manifest),sha(data),len(data))
        rfd = os.open(registry,os.O_RDONLY|os.O_DIRECTORY)
        try:
            plan = make_plan(job,rfd,approval=hashlib.sha256(str(self.counter).encode()).digest(),
                             target=NativeTarget(1,7,(1,2),'TEST-M1136',100,1000),offline_test=offline)
        finally: os.close(rfd)
        (bundle/'plan.bin').write_bytes(plan); (bundle/'plan.bin').chmod(0o600)
        image,pin = self.builds[key]
        build = directory/'candidate-build'; build.write_bytes(image); build.chmod(0o700)
        policy = pp.make_policy(registry,plan_sha256=sha(plan),build_sha256=pin,faults=faults)
        controller = pp.OfflineController(policy,expected_policy_sha256=sha(policy))
        return dict(registry=registry,bundle=bundle,build=build,plan=plan,policy=policy,controller=controller)

    def run_case(self, case):
        result = case['controller'].run(bundle=case['bundle'],build=case['build'])
        self.assertFalse(result['safe_to_retry'] or result['global_gate_released'] or result['device_print_verified'])
        self.assertFalse(result['running_image_attested'])
        return result

    def marker(self, case): return (case['registry']/pp.SEAL).read_bytes()

    def outputs(self, case):
        artifacts = case['registry']/pp.ARTIFACTS
        native = case['registry']/(parse_plan(case['plan'])['approval']+'.pjt')
        return native.read_bytes(),(artifacts/'stdout.bin').read_bytes(),(artifacts/'stderr.bin').read_bytes()

    def test_policy_pin_schema_bounds(self):
        case = self.case()
        with self.assertRaises(TransactionFault): pp.parse_policy(case['policy'],'0'*64)
        for mutate in (lambda p:p.update(execution_kind='production'),lambda p:p.update(build_sha256='0'*64),
                       lambda p:p.update(extra=True),lambda p:p.update(registry_ino=True),
                       lambda p:p.update(faults={'LD_PRELOAD':'anything'})):
            p = json.loads(case['policy']); mutate(p); raw = pp._encoded(p)
            with self.assertRaises(TransactionFault): pp.parse_policy(raw,sha(raw))
        for raw in (case['policy']+b' ',b'{"schema":1,"schema":2}',b'['*5000):
            with self.assertRaises(TransactionFault): pp.parse_policy(raw,sha(raw))

    def test_default_fake_success_and_snapshot_binding(self):
        case = self.case(); result = self.run_case(case)
        self.assertEqual(result['status'],'fake-normal-observed')
        self.assertEqual(result['child_returncode'],0)
        self.assertTrue(result['child_exit_observed'])
        marker = inspect_parent_journal(self.marker(case))
        self.assertTrue(marker['structurally_complete'])
        self.assertEqual([r['kind'] for r in marker['records']],['reserved','prepared','spawn-intent','spawn-returned','child-returned','receipts','end'])
        image = case['registry']/pp.ARTIFACTS/'backend'
        self.assertEqual(sha(image.read_bytes()),json.loads(case['policy'])['build_sha256'])
        self.assertEqual(image.stat().st_mode&0o777,0o500)
        self.assertEqual((case['registry']/pp.SEAL).stat().st_mode&0o777,0o600)

    def test_preexec_checkpoint_and_minimal_environment(self):
        case = self.case(); control=case['controller']; original=control._spawn; seen=[]
        def observed(argv,environment):
            parsed = inspect_parent_journal(self.marker(case))
            self.assertEqual(parsed['records'][-1]['kind'],'spawn-intent')
            self.assertEqual(control._ledger.sequence,3)
            self.assertFalse(control._ledger.failed)
            self.assertNotEqual(Path(argv[0]),case['build'])
            self.assertEqual(sha(Path(argv[0]).read_bytes()),json.loads(case['policy'])['build_sha256'])
            self.assertEqual(set(environment),{'PATH','LANG','LC_ALL','TZ','ASAN_OPTIONS','UBSAN_OPTIONS'})
            seen.append(1)
            return original(argv,environment)
        with patch.object(control,'_spawn',side_effect=observed), patch.dict(os.environ,{'DYLD_INSERT_LIBRARIES':'bad','LIBUSB_DEBUG':'4','M1136_TEST_FSYNC_AT':'1'}):
            result=self.run_case(case)
        self.assertEqual(seen,[1]);self.assertEqual(result['status'],'fake-normal-observed')

    def test_no_shell_pipe_preexec_or_extra_inherited_fds(self):
        case=self.case(); control=case['controller']; real=pp.subprocess.Popen
        def observed(argv,**kwargs):
            self.assertEqual(kwargs['stdin'],subprocess.DEVNULL)
            self.assertEqual(kwargs['stdout'],control._stdout.number)
            self.assertEqual(kwargs['stderr'],control._stderr.number)
            self.assertEqual(kwargs['pass_fds'],(control._root.number,control._bundle.number))
            self.assertTrue(kwargs['close_fds'])
            self.assertNotIn('shell',kwargs);self.assertNotIn('preexec_fn',kwargs)
            return real(argv,**kwargs)
        with patch.object(pp.subprocess,'Popen',side_effect=observed): result=self.run_case(case)
        self.assertEqual(result['status'],'fake-normal-observed')

    def test_source_replacement_after_copy_does_not_change_execution(self):
        case=self.case(); control=case['controller']; real=control._spawn
        def replace_source(argv,environment):
            case['build'].write_bytes(b'no longer an executable')
            (case['bundle']/'offline-only.job').write_bytes(b'changed source')
            return real(argv,environment)
        with patch.object(control,'_spawn',side_effect=replace_source): result=self.run_case(case)
        self.assertEqual(result['status'],'fake-normal-observed')

    def test_global_seal_blocks_different_ids_even_after_success(self):
        first=self.case();self.assertEqual(self.run_case(first)['status'],'fake-normal-observed')
        before=self.marker(first)
        for _ in range(2):
            another=self.case(registry=first['registry'])
            with patch.object(another['controller'],'_spawn') as spawn:
                result=self.run_case(another)
            spawn.assert_not_called();self.assertFalse(result['spawn_attempted'])
            self.assertEqual(self.marker(first),before)

    def test_existing_empty_corrupt_directory_symlink_gate(self):
        for kind in ('empty','corrupt','directory','symlink'):
            case=self.case();path=case['registry']/pp.SEAL
            if kind=='directory': path.mkdir(mode=0o700)
            elif kind=='symlink': path.symlink_to('missing')
            else: path.write_bytes(b'' if kind=='empty' else b'corrupt');path.chmod(0o600)
            with patch.object(case['controller'],'_spawn') as spawn: result=self.run_case(case)
            spawn.assert_not_called();self.assertEqual(result['status'],'unknown')

    def test_root_identity_and_permissions_not_repaired(self):
        for mode in ('identity','permissions'):
            case=self.case();policy=json.loads(case['policy'])
            if mode=='identity': policy['registry_ino']+=1
            else: case['registry'].chmod(0o500)
            raw=pp._encoded(policy);case['controller']=pp.OfflineController(raw,expected_policy_sha256=sha(raw))
            with patch.object(case['controller'],'_spawn') as spawn: self.run_case(case)
            spawn.assert_not_called()
            if mode=='permissions': self.assertEqual(case['registry'].stat().st_mode&0o777,0o500)

    def test_all_parent_checkpoint_failures_and_failure_end(self):
        for kind in ('reserved','prepared','spawn-intent','spawn-returned','child-returned','receipts','end'):
            case=self.case();control=case['controller'];original=pp._Ledger._checkpoint
            def fail_selected(ledger):
                if ledger.pending_kind==kind: raise OSError('synthetic parent sync loss')
                return original(ledger)
            with self.subTest(kind=kind),patch.object(pp._Ledger,'_checkpoint',new=fail_selected):
                result=self.run_case(case)
                self.assertEqual(result['status'],'unknown')
                self.assertTrue(result['parent_journal_failed'])
                after_spawn=kind in ('spawn-returned','child-returned','receipts','end')
                self.assertEqual(result['spawn_returned'],after_spawn)
                self.assertEqual(result['child_exit_observed'],after_spawn)
                parsed=inspect_parent_journal(self.marker(case))
                if kind=='end':
                    self.assertTrue(parsed['structurally_complete'])
                    self.assertEqual(parsed['records'][-1]['data']['status'],'fake-normal-observed')
                if after_spawn:
                    _,out,_=self.outputs(case)
                    self.assertEqual(json.loads(out)['fake_live_resources'],0)

    def test_both_file_and_directory_fsync_required_before_spawn(self):
        for failing in (1,2):
            case=self.case();control=case['controller'];real=os.fsync;count=0
            def sync(fd):
                nonlocal count
                if control._ledger and control._ledger.pending_kind=='spawn-intent':
                    count+=1
                    if count==failing: raise OSError('checkpoint boundary')
                return real(fd)
            with patch.object(pp.os,'fsync',side_effect=sync),patch.object(control,'_spawn') as spawn:
                result=self.run_case(case)
            spawn.assert_not_called();self.assertFalse(result['spawn_attempted'])

    def test_parent_partial_zero_and_oversized_write_effects(self):
        for style in ('partial','zero','over'):
            case=self.case();control=case['controller'];real=os.write
            def write(fd,data):
                if control._ledger and fd==control._ledger.descriptor.number:
                    if style=='partial': real(fd,data[:7]);raise OSError('after effect')
                    return 0 if style=='zero' else len(data)+1
                return real(fd,data)
            with patch.object(pp.os,'write',side_effect=write),patch.object(control,'_spawn') as spawn:
                result=self.run_case(case)
            spawn.assert_not_called();self.assertEqual(result['status'],'unknown')
            self.assertEqual(len(self.marker(case)),7 if style=='partial' else 0)

    def test_parent_positive_short_write_progress_is_bounded(self):
        for width in (31,1):
            case=self.case();control=case['controller'];real=os.write;calls=[]
            def short(fd,data):
                if control._ledger and fd==control._ledger.descriptor.number:
                    calls.append(1);return real(fd,data[:width])
                return real(fd,data)
            with patch.object(pp.os,'write',side_effect=short):result=self.run_case(case)
            self.assertEqual(result['status'],'fake-normal-observed' if width==31 else 'unknown')
            if width==1:
                self.assertEqual(len(calls),64);self.assertFalse(result['spawn_attempted'])

    def test_parent_marker_namespace_replacement_stops_before_spawn(self):
        case=self.case();control=case['controller'];real=pp._Ledger._checkpoint
        def replace(ledger):
            result=real(ledger)
            if ledger.pending_kind=='spawn-intent':
                marker=case['registry']/pp.SEAL;marker.rename(marker.with_name('preserved.once'))
                marker.write_bytes(b'foreign marker');marker.chmod(0o600)
            return result
        with patch.object(pp._Ledger,'_checkpoint',new=replace),patch.object(control,'_spawn') as spawn:
            result=self.run_case(case)
        spawn.assert_not_called();self.assertTrue(result['parent_journal_failed'])

    def test_spawn_failure_or_lost_constructor_return_never_resubmits(self):
        for lost in (False,True):
            case=self.case();control=case['controller'];real=control._spawn;children=[]
            def fail_spawn(argv,environment):
                if lost: children.append(real(argv,environment))
                raise InterruptedError('spawn outcome deliberately lost')
            with patch.object(control,'_spawn',side_effect=fail_spawn) as spawn: result=self.run_case(case)
            self.assertEqual(spawn.call_count,1)
            self.assertTrue(result['child_may_exist_without_exit_receipt'])
            self.assertFalse(result['child_exit_observed'])
            # Test fixture retains the deliberately hidden process; explicit
            # reap here is NOT controller recovery/retry or a second spawn.
            for child in children: self.assertEqual(child.wait(timeout=30),0)
            another=self.case(registry=case['registry'])
            with patch.object(another['controller'],'_spawn') as next_spawn:self.run_case(another)
            next_spawn.assert_not_called()

    def test_wait_exception_does_not_kill_or_retry_wait(self):
        case=self.case();control=case['controller'];real=control._spawn;children=[];waits=[]
        def spawn(argv,environment):
            child=real(argv,environment);children.append((child,child.wait))
            def interrupted(): waits.append(1);raise InterruptedError('wait receipt lost')
            child.wait=interrupted
            child.kill=lambda: self.fail('No forced teardown')
            child.terminate=lambda: self.fail('No forced teardown')
            return child
        with patch.object(control,'_spawn',side_effect=spawn): result=self.run_case(case)
        self.assertEqual(waits,[1]);self.assertFalse(result['child_exit_observed'])
        for child,real_wait in children:
            child.wait=real_wait;self.assertEqual(real_wait(timeout=30),0)

    def test_logger_failure_after_spawn_still_waits_known_child(self):
        case=self.case();control=case['controller'];real=pp._Ledger._checkpoint
        def fail(ledger):
            if ledger.pending_kind=='spawn-returned': raise OSError('lost spawn receipt')
            return real(ledger)
        with patch.object(pp._Ledger,'_checkpoint',new=fail): result=self.run_case(case)
        self.assertTrue(result['child_exit_observed']);self.assertEqual(result['child_returncode'],0)
        self.assertEqual(result['status'],'unknown')

    def test_uncertain_descriptor_acquisition_is_not_reclosed(self):
        case=self.case();control=case['controller'];real=os.open;lost=[]
        def opening(path,*args,**kwargs):
            fd=real(path,*args,**kwargs)
            if path==pp.SEAL: lost.append(fd);raise InterruptedError('open returned then caller lost ownership')
            return fd
        try:
            with patch.object(pp.os,'open',side_effect=opening),patch.object(control,'_spawn') as spawn:
                result=self.run_case(case)
            spawn.assert_not_called();self.assertTrue(result['descriptor_acquisition_uncertain'])
            self.assertEqual(os.fstat(lost[0]).st_size,0)
        finally:
            for fd in lost:os.close(fd)  # Test fixture owns the deliberately hidden descriptor.

    def test_uncertain_close_once_after_native_completion(self):
        case=self.case();control=case['controller'];real=os.close;calls=[]
        def closing(fd):
            result=real(fd)
            if control._ledger and fd==control._ledger.descriptor.number:
                calls.append(fd);raise OSError('close may already have happened')
            return result
        with patch.object(pp.os,'close',side_effect=closing): result=self.run_case(case)
        self.assertEqual(len(calls),1);self.assertTrue(result['close_uncertain'])
        self.assertTrue(result['child_exit_observed']);self.assertEqual(result['status'],'unknown')
        self.assertTrue(inspect_parent_journal(self.marker(case))['structurally_complete'])

    def test_invalid_build_and_production_capsule_consume_without_exec(self):
        for kind in ('build','capsule'):
            case=self.case(offline=kind!='capsule')
            if kind=='build':case['build'].write_bytes(b'not the reviewed build')
            with patch.object(case['controller'],'_spawn') as spawn: result=self.run_case(case)
            spawn.assert_not_called();self.assertEqual(result['status'],'unknown')
            self.assertTrue((case['registry']/pp.SEAL).exists())

    def test_input_symlink_hardlink_fifo_or_mode_rejected(self):
        for kind in ('symlink','hardlink','fifo','mode'):
            case=self.case();path=case['bundle']/'offline-only.job'
            if kind=='mode':path.chmod(0o400)
            else:
                saved=path.with_name('saved.job');path.rename(saved)
                if kind=='symlink':path.symlink_to(saved.name)
                elif kind=='hardlink':os.link(saved,path)
                else:os.mkfifo(path,0o600)
            with patch.object(case['controller'],'_spawn') as spawn:self.run_case(case)
            spawn.assert_not_called()

    def test_execution_snapshot_mutation_before_exec_rejected(self):
        case=self.case();control=case['controller'];real=pp._Ledger._checkpoint
        def mutate(ledger):
            result=real(ledger)
            if ledger.pending_kind=='prepared':
                image=case['registry']/pp.ARTIFACTS/'backend'
                image.chmod(0o700);image.write_bytes(b'changed snapshot')
            return result
        with patch.object(pp._Ledger,'_checkpoint',new=mutate),patch.object(control,'_spawn') as spawn:
            result=self.run_case(case)
        spawn.assert_not_called();self.assertFalse(result['spawn_attempted'])

    def test_stop_before_or_after_spawn(self):
        first=self.case();first['controller'].request_stop()
        with patch.object(first['controller'],'_spawn') as spawn: result=self.run_case(first)
        spawn.assert_not_called();self.assertTrue(result['stop_requested'])
        second=self.case();control=second['controller'];real=pp._Ledger._checkpoint
        def stop(ledger):
            result=real(ledger)
            if ledger.pending_kind=='spawn-returned':control.request_stop()
            return result
        with patch.object(pp._Ledger,'_checkpoint',new=stop): result=self.run_case(second)
        self.assertTrue(result['child_exit_observed']);self.assertTrue(result['stop_requested'])
        self.assertEqual(result['status'],'unknown')

    def test_reentrant_and_wrong_thread_calls(self):
        case=self.case();control=case['controller'];errors=[]
        def other():
            try:self.run_case(case)
            except TransactionFault:errors.append(1)
        thread=threading.Thread(target=other);thread.start();thread.join()
        self.assertEqual(errors,[1]);self.assertFalse(control._attempted)
        real=pp._Ledger._checkpoint
        def reenter(ledger):
            if ledger.pending_kind=='spawn-intent':
                with self.assertRaises(TransactionFault):self.run_case(case)
            return real(ledger)
        with patch.object(pp._Ledger,'_checkpoint',new=reenter),patch.object(control,'_spawn') as spawn:
            result=self.run_case(case)
        spawn.assert_not_called();self.assertEqual(result['status'],'unknown')
        with self.assertRaises(TransactionFault):self.run_case(case)

    def test_child_faults_never_release_global_gate(self):
        for fault in ({'FSYNC_AT':1},{'FSYNC_AT':55},{'FSYNC_AT':79},{'CLOSE_AT':1},
                      {'WRITE_AT':1,'WRITE_STYLE':'partial-error'},{'NATIVE_COUNT':7},{'RELEASE_RC':-1}):
            with self.subTest(fault=fault):
                case=self.case(key='FAULTS',faults=fault);result=self.run_case(case)
                self.assertEqual(result['status'],'unknown');self.assertTrue(result['child_exit_observed'])
                self.assertEqual(json.loads(self.outputs(case)[1])['fake_live_resources'],0)
                another=self.case(registry=case['registry'])
                with patch.object(another['controller'],'_spawn') as spawn:self.run_case(another)
                spawn.assert_not_called()

    def test_successful_short_file_writes_remain_only_fake_observation(self):
        case=self.case(key='FAULTS',faults={'WRITE_STYLE':'short'})
        self.assertEqual(self.run_case(case)['status'],'fake-normal-observed')

    def test_rehashed_native_wrong_order_or_facts_are_not_success(self):
        case=self.case();result=self.run_case(case);raw,out,err=self.outputs(case)
        self.assertEqual(result['status'],'fake-normal-observed')
        def rehash(mutator):
            packets=[];offset=320
            while offset<len(raw):
                sequence,size,_=struct.unpack_from('>II32s',raw,offset)
                value=json.loads(raw[offset+40:offset+40+size]);packets.append(value);offset+=40+size
            mutator(packets)
            rebuilt=raw[:320];chain=raw[288:320]
            for sequence,value in enumerate(packets):
                payload=pp._encoded(value);prefix=struct.pack('>II',sequence,len(payload))
                chain=hashlib.sha256(chain+prefix+payload).digest();rebuilt+=prefix+chain+payload
            return rebuilt
        for mutate in (lambda p:p[2].update(operation=5),lambda p:p[26].update(confirmed_bytes=0),
                       lambda p:p[-1].update(close_returned=0),lambda p:p[1].update(audit_delivered=99)):
            with self.assertRaises(TransactionFault): verify_fake_success(case['plan'],rehash(mutate),out,err,0,fault_build=False)

    def test_stdout_exit_stderr_and_native_crosschecks(self):
        case=self.case();self.run_case(case);raw,out,err=self.outputs(case)
        for stdout,stderr,code in ((out,b'diagnostic',0),(out,err,1),(out+b'extra',err,0),(b'',err,0)):
            with self.assertRaises(TransactionFault):verify_fake_success(case['plan'],raw,stdout,stderr,code,fault_build=False)
        wrong=json.loads(out);wrong['confirmed_bytes']+=1
        with self.assertRaises(TransactionFault):verify_fake_success(case['plan'],raw,pp._encoded(wrong),b'',0,fault_build=False)
        wrong=json.loads(out);wrong['fake_live_resources']=False
        with self.assertRaises(TransactionFault):verify_fake_success(case['plan'],raw,pp._encoded(wrong),b'',0,fault_build=False)

    def test_capture_overflow_is_not_a_write_quota_or_success(self):
        case=self.case();control=case['controller'];real=control._spawn
        def spawn(argv,environment):
            child=real(argv,environment);real_wait=child.wait
            def wait():
                result=real_wait()
                os.write(control._stderr.number,b'x'*(pp.MAX_OUTPUT+1))
                return result
            child.wait=wait;return child
        with patch.object(control,'_spawn',side_effect=spawn):result=self.run_case(case)
        self.assertTrue(result['child_exit_observed']);self.assertEqual(result['status'],'unknown')
        self.assertGreater((case['registry']/pp.ARTIFACTS/'stderr.bin').stat().st_size,pp.MAX_OUTPUT)

    def test_capture_name_replacement_rejects_positive_observation(self):
        case=self.case();control=case['controller'];real=control._spawn
        def spawn(argv,environment):
            child=real(argv,environment);real_wait=child.wait
            def wait():
                result=real_wait()
                path=case['registry']/pp.ARTIFACTS/'stdout.bin';data=path.read_bytes()
                path.rename(path.with_name('original.stdout'))
                path.write_bytes(data);path.chmod(0o600)
                return result
            child.wait=wait;return child
        with patch.object(control,'_spawn',side_effect=spawn):result=self.run_case(case)
        self.assertEqual(result['status'],'unknown');self.assertTrue(result['child_exit_observed'])

    def test_parent_all_truncated_prefixes_and_tampering(self):
        case=self.case();self.run_case(case);raw=self.marker(case)
        for end in range(len(raw)):
            parsed=inspect_parent_journal(raw[:end]);self.assertFalse(parsed['structurally_complete'] or parsed['safe_to_retry'])
        for offset in (0,len(PARENT_MAGIC),len(PARENT_MAGIC)+8,len(raw)-1):
            bad=bytearray(raw);bad[offset]^=1
            self.assertFalse(inspect_parent_journal(bytes(bad))['structurally_complete'])
        self.assertFalse(inspect_parent_journal(raw+b'extra')['structurally_complete'])

    def wrapper_command(self, case):
        policy_path=case['build'].parent/'policy.json'
        policy_path.write_bytes(case['policy']);policy_path.chmod(0o600)
        tool=Path(__file__).resolve().parent/'tools/print_parent_rehearsal.py'
        import sys
        return [sys.executable,'-B',str(tool),'--execute-offline','--policy',str(policy_path),
                '--policy-sha256',sha(case['policy']),'--bundle',str(case['bundle']),'--build',str(case['build'])]

    def test_two_parent_processes_different_ids_one_spawn(self):
        first=self.case();second=self.case(registry=first['registry'])
        children=[subprocess.Popen(self.wrapper_command(c),stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                  for c in (first,second)]
        facts=[]
        for child in children:
            stdout,stderr=child.communicate(timeout=30)
            self.assertEqual(stderr,b'');facts.append(json.loads(stdout))
        self.assertEqual(sorted(f['status'] for f in facts),['fake-normal-observed','unknown'])
        self.assertEqual(sum(f['spawn_attempted'] for f in facts),1)
        self.assertEqual(len(list(first['registry'].glob('*.pjt'))),1)

    def test_wrapper_lost_stdout_never_unseals(self):
        case=self.case();reader,writer=os.pipe();os.close(reader)
        try:
            child=subprocess.Popen(self.wrapper_command(case),stdout=writer,stderr=subprocess.PIPE)
        finally:os.close(writer)
        _,stderr=child.communicate(timeout=30)
        self.assertNotEqual(child.returncode,0)
        self.assertIn(b'no retry',stderr)
        self.assertTrue(inspect_parent_journal(self.marker(case))['structurally_complete'])
        another=self.case(registry=case['registry'])
        with patch.object(another['controller'],'_spawn') as spawn:self.run_case(another)
        spawn.assert_not_called()

    def test_multichunk_native_trace(self):
        pixels=hashlib.shake_256(b'parent-nonsensitive-multichunk').digest(640*1000)
        self.prepared=prepare_job((b'P5\n640 1000\n255\n'+pixels,),MonoPage(640,1000,600,600,9,7,0,0),
                       RenderPlan(0,False,0,0,'threshold',128,0,0),stripe_height=128,codec='two-line-at16',max_job_bytes=1024*1024)
        self.assertGreater(len(self.prepared.job),65536)
        case=self.case();result=self.run_case(case)
        self.assertEqual(result['status'],'fake-normal-observed')
        self.assertGreater(json.loads(self.outputs(case)[1])['bulk_calls'],1)

    def test_ownership_modes_no_payload_in_parent_records(self):
        case=self.case();self.run_case(case)
        raw=self.marker(case)
        self.assertNotIn(self.prepared.job,raw)
        self.assertNotIn((case['bundle']/'manifest.json').read_bytes(),raw)
        for path in case['registry'].rglob('*'):
            self.assertFalse(path.stat().st_mode&0o077)
        self.assertFalse(inspect_parent_journal(raw)['global_gate_released'])


if __name__=='__main__':unittest.main()
