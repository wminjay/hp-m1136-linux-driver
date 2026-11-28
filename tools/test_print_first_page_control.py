"""Parent orchestration with real temp files/pipes and explicit child/root models.

The simulated child never executes an image or opens a device. The simulated
root actor cannot change services or issue a real root-owned grant. A separate
test compiles/loads the actual sealed source graph in an ordinary interpreter,
sends no BEGIN and observes its EOF refusal.
"""
from contextlib import contextmanager, ExitStack
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from tools import print_first_page_control as control
from tools import print_first_page_root_client as client
from tools.test_print_first_page_issue import fixture as issue_fixture
from tools.test_print_first_page_window import denial

ROOT=Path(__file__).resolve().parents[1]


def payload():
    return client.payload_from_sources({name:(ROOT/(name.replace('.','/')+'.py')).read_bytes() for name in client.MODULES})


class Ownership:
    """Only ownership facts are modeled; all file/pipe operations are real."""
    def __getattr__(self,name):return getattr(os,name)
    def info(self,s):
        return SimpleNamespace(**{k:getattr(s,k) for k in ('st_dev','st_ino','st_mode','st_size','st_nlink','st_mtime_ns','st_ctime_ns')},st_uid=1000,st_gid=1000)
    def stat(self,*args,**kw):return self.info(os.stat(*args,**kw))
    def lstat(self,*args,**kw):return self.info(os.lstat(*args,**kw))
    def fstat(self,*args,**kw):return self.info(os.fstat(*args,**kw))


@contextmanager
def fixture():
    with issue_fixture() as f,ExitStack() as stack:
        root=os.open(f.tree.anchor/'registry',os.O_RDONLY|os.O_DIRECTORY)
        stack.callback(os.close,root)
        seal=f.tree.anchor/'registry/parent.once';record=seal.read_bytes();seal.unlink()  # fresh TEST root only
        prepared=control.page._Prepared(root,f.capsule,record)
        @contextmanager
        def prepare(*args,**kw):yield prepared,lambda:None
        parent=f.tree.base.resolve()/'builds';parent.mkdir(mode=0o700)
        state=SimpleNamespace(ready_valid=True,child=None,broker=None,actions=[],decision=None,waits=0,measurements=0)
        class Child:
            pid=333
            def __init__(self,args,**kw):
                self.read=os.dup(int(args[5]));self.stdout=kw['stdout'];self.returncode=None
                packet=control.wire.ready_packet(child_pid=self.pid,parent_pid=os.getpid(),registry_dev=f.candidate['registry'][0],
                    registry_ino=f.candidate['registry'][1],capsule=f.capsule,session=bytes.fromhex(args[6]))
                os.write(int(args[4]),packet if state.ready_valid else packet[:-1]);state.child=self
            def wait(self):
                state.waits+=1
                if self.returncode is None:
                    try:state.decision=os.read(self.read,193)
                    finally:os.close(self.read)
                    self.returncode=2;os.write(self.stdout,denial())
                return self.returncode
        class Broker:
            def __init__(self,*args,**kw):self.phase='new';self.closed=False;state.broker=self
            def request(self,op,**fields):
                state.actions.append(op)
                if op=='begin':self.phase='paused';return dict(result='fixed-window-paused',decision_sent=False)
                if op=='issue':
                    self.phase='issued';grant=bytes.fromhex(fields['grant']);state.grant=grant
                    return dict(issuer_wait=0,receipt=dict(grant_sha256=hashlib.sha256(grant).hexdigest(),scope_sha256=f.pin))
                if op=='arm':self.phase='armed';return dict(result='fixed-go-window-returned',decision_sent=False)
                if op=='finish':
                    if fields['parent_wait']!=2:raise AssertionError('actual known wait required')
                    self.phase='finished';return dict(result='original-active-set-restored',classification='known-admission-denial')
                raise AssertionError('unexpected operation')
            def close(self):self.closed=True;return 0
        def measurement(*args,**kwargs):
            state.measurements+=1;return dict(profile='test-model-no-memory-read',measured_files=0,measured_bytes=0)
        for target,name,value in ((control,'os',Ownership()),(control,'BUILD_PARENT',parent),(control,'platform_check',lambda:None),
            (control,'address',lambda:4),(control.page,'prepare_first_page',prepare),(control,'pinned_file',lambda *a,**kw:(b'x'*control.scope_policy.BACKEND_BYTES,0o500)),
            (control,'runtime_specs',lambda image:('explicit-runtime-model',)),(control.runtime,'observe_child_text',measurement),
            (control.subprocess,'Popen',Child),(control,'RootBroker',Broker)):
            stack.enter_context(patch.object(target,name,value))
        f.controller=control.FirstPageController();f.model=state
        try:yield f
        finally:
            # A leaking known child/read descriptor makes the test fail.
            if state.child is not None and state.child.returncode is None:raise AssertionError('known child not waited')


def invoke(f,**changes):
    options=dict(reviewed_scope_sha256=f.pin,reviewed_payload_sha256=hashlib.sha256(b'model-root-payload').hexdigest())
    options.update(changes)
    from tools.test_print_first_page_inputs import BUNDLE
    return f.controller.run((BUNDLE/'manifest.json').read_bytes(),(BUNDLE/'offline-only.job').read_bytes(),f.scope,b'model-root-payload',**options)


class ParentControl(unittest.TestCase):
    def test_actual_pipe_go_and_owned_wait_connect_all_four_root_steps(self):
        with fixture() as f:
            result=invoke(f)
            self.assertEqual(result['result'],'first-page-host-flow-returned',result)
            self.assertEqual(f.model.actions,['begin','issue','arm','finish'])
            self.assertEqual((f.model.waits,f.model.measurements),(1,2))
            self.assertEqual((result['child_wait'],result['decision_bytes']),(2,192))
            packet=control.wire.PACKET.unpack(f.model.decision)
            self.assertEqual(packet[1],2);self.assertEqual(packet[-2],hashlib.sha256(f.model.grant).digest())
            self.assertEqual((f.tree.anchor/'registry/admission.intent').read_bytes(),f.model.decision)
            frames=[json.loads(line) for line in (f.tree.anchor/'registry/parent.control').read_bytes().splitlines()]
            self.assertEqual([r['event'] for r in frames],['reserved','spawn-intent','spawn-return','ready-measured','maintenance-return',
                'issuer-return','go-intent','go-write-return','child-wait-return','maintenance-finish-return','finished'])
            self.assertTrue(f.model.broker.closed);self.assertFalse(result['paper_verified']);self.assertFalse(result['retry_allowed'])
            self.assertEqual(result['classification'],'known-admission-denial')

    def test_same_root_new_controller_refuses_before_any_new_spawn(self):
        with fixture() as f:
            self.assertEqual(invoke(f)['result'],'first-page-host-flow-returned')
            first=f.model.child;f.controller=control.FirstPageController()
            result=invoke(f)
            self.assertEqual(result['result'],'unknown-no-retry');self.assertIs(f.model.child,first);self.assertEqual(f.model.waits,1)

    def test_bad_scope_or_source_pin_does_not_consume_root(self):
        for change in (dict(reviewed_scope_sha256='0'*64),dict(reviewed_payload_sha256='0'*64)):
            with self.subTest(change=change),fixture() as f:
                self.assertEqual(invoke(f,**change)['result'],'unknown-no-retry')
                self.assertFalse((f.tree.anchor/'registry/parent.once').exists());self.assertIsNone(f.model.child)

    def test_stop_before_work_does_not_consume_or_spawn(self):
        with fixture() as f:
            f.controller.request_stop();result=invoke(f)
            self.assertEqual(result['result'],'unknown-no-retry');self.assertIsNone(f.model.child)
            self.assertFalse((f.tree.anchor/'registry/parent.once').exists())

    def test_changed_dependency_fails_before_formal_reservation_with_reason(self):
        with fixture() as f:
            with patch.object(control,'runtime_specs',side_effect=control.ControlFault('pinned runtime bytes changed')):
                result=invoke(f)
            self.assertEqual(result['errors'][0]['reason'],'pinned runtime bytes changed')
            self.assertFalse((f.tree.anchor/'registry/parent.once').exists());self.assertIsNone(f.model.child)

    def test_interrupted_wait_retains_final_wait_but_cannot_be_success(self):
        c=control.FirstPageController();child=Mock();child.wait.side_effect=[InterruptedError('interrupted'),0];c.child=child
        with self.assertRaises(control.ControlFault):c.cleanup_child()
        self.assertEqual(c.wait_result,0);c.cleanup_child();self.assertEqual(child.wait.call_count,2)

    def test_bad_ready_closes_ipc_and_waits_without_root_or_go(self):
        with fixture() as f:
            f.model.ready_valid=False;result=invoke(f)
            self.assertEqual(result['result'],'unknown-no-retry');self.assertEqual((f.model.waits,f.model.decision),(1,b''))
            self.assertFalse(f.controller.pipes);self.assertFalse(f.model.actions)

    def test_log_failure_at_every_boundary_never_skips_wait_or_replays(self):
        events=['reserved','spawn-intent','spawn-return','ready-measured','maintenance-return','issuer-return','go-intent',
                'go-write-return','child-wait-return','maintenance-finish-return','finished']
        original=control.ParentLedger.append
        for event in events:
            with self.subTest(event=event),fixture() as f:
                def fail(ledger,name,**data):
                    original(ledger,name,**data)
                    if name==event:raise OSError('lost log return')
                with patch.object(control.ParentLedger,'append',fail):result=invoke(f)
                self.assertEqual(result['result'],'unknown-no-retry');self.assertFalse(f.controller.pipes)
                if event in events[:2]:self.assertIsNone(f.model.child)
                else:self.assertEqual(f.model.waits,1)
                if f.model.broker:self.assertTrue(f.model.broker.closed)
                if event in events[:7]:self.assertIn(f.model.decision,(None,b''));self.assertFalse(f.controller.go_attempted)
                else:self.assertEqual(len(f.model.decision),192);self.assertTrue(f.controller.go_attempted)

    def test_lost_close_return_before_ready_still_waits_and_does_not_retry_fd(self):
        with fixture() as f:
            original=f.controller.close_pipe;calls=[]
            def close(name):
                present=name in f.controller.pipes;original(name)
                if present:calls.append(name)
                if present and name=='ready_write':raise OSError('lost close return')
            with patch.object(f.controller,'close_pipe',side_effect=close):result=invoke(f)
            self.assertEqual(result['result'],'unknown-no-retry');self.assertEqual(f.model.waits,1)
            self.assertEqual(calls.count('ready_write'),1);self.assertFalse(f.model.actions)

    def test_runtime_failure_blocks_root_before_first_measurement_or_go_after_second(self):
        for at in (1,2):
            with self.subTest(at=at),fixture() as f:
                count=0
                def measure(*args,**kwargs):
                    nonlocal count;count+=1
                    if count==at:raise control.runtime.RuntimeTextFault('modeled text mismatch')
                    return {'profile':'test-model'}
                with patch.object(control.runtime,'observe_child_text',side_effect=measure):result=invoke(f)
                self.assertEqual(result['result'],'unknown-no-retry');self.assertEqual((f.model.waits,f.model.decision),(1,b''))
                self.assertNotIn('arm',f.model.actions);self.assertNotIn('finish',f.model.actions)

    def test_lost_go_close_can_release_packet_and_is_never_retried(self):
        with fixture() as f:
            original=f.controller.close_pipe
            def close(name):
                present=name in f.controller.pipes;original(name)
                if present and name=='decision_write':raise OSError('unknown close after complete GO')
            with patch.object(f.controller,'close_pipe',side_effect=close):result=invoke(f)
            self.assertEqual(result['result'],'unknown-no-retry');self.assertEqual((f.model.waits,len(f.model.decision)),(1,192))
            self.assertNotIn('finish',f.model.actions);self.assertTrue(result['go_attempted'])


class RootSource(unittest.TestCase):
    def test_actual_isolated_interpreter_loads_all_sealed_modules_then_refuses_eof(self):
        data=payload();pin=hashlib.sha256(data).hexdigest();scope='a'*64
        program=client.bootstrap(len(data),pin,scope)
        result=subprocess.run((sys.executable,'-I','-S','-B','-c',program),input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                              env=client.ENV,cwd='/',close_fds=True)
        self.assertEqual(result.returncode,1,result.stderr.decode())
        self.assertEqual(json.loads(result.stdout),dict(result='sealed-window-loaded',payload_sha256=pin,scope_sha256=scope))
        self.assertIn(b'missing/bounded window request',result.stderr)
        self.assertIn('WindowFault: missing/bounded window request',client.stderr_metadata(result.stderr)['terminal_error'])

    def test_tampered_payload_rejected_before_loading_actor(self):
        data=payload();program=client.bootstrap(len(data),'0'*64,'a'*64)
        result=subprocess.run((sys.executable,'-I','-S','-B','-c',program),input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                              env=client.ENV,cwd='/',close_fds=True)
        self.assertEqual(result.returncode,1);self.assertEqual(result.stdout,b'')

    def test_fixed_source_inventory_and_bootstrap_bounds(self):
        with self.assertRaises(client.BrokerFault):client.payload_from_sources({'arbitrary.root':b'x'})
        for values in ((True,'a'*64,'b'*64),(0,'a'*64,'b'*64),(1,'a'*63,'b'*64),(1,'a'*64,'b";bad')):
            with self.subTest(values=values),self.assertRaises(client.BrokerFault):client.bootstrap(*values)

    def test_invalid_root_pin_never_spawns_sudo(self):
        with patch.object(client.subprocess,'Popen') as popen:
            with self.assertRaises(client.BrokerFault):client.RootBroker(b'x',reviewed_payload_sha256='0'*64,reviewed_scope_sha256='a'*64)
            popen.assert_not_called()

    def test_root_rpc_sequence_reply_failure_does_not_retry(self):
        broker=object.__new__(client.RootBroker)
        broker.closed=False;broker.failed=False;broker.sequence=0;broker.phase='new';broker.child=SimpleNamespace(stdin=io.BytesIO(),
            stdout=io.BytesIO(client.encoded(dict(sequence=1,result={}))+b'\n'))
        with self.assertRaises(client.BrokerFault):broker.request('begin',scope='00',capsule='00',ready='00')
        written=broker.child.stdin.getvalue()
        with self.assertRaises(client.BrokerFault):broker.request('begin')
        self.assertEqual(broker.child.stdin.getvalue(),written)

    def test_root_stream_close_failure_still_waits_owned_process(self):
        broker=object.__new__(client.RootBroker);broker.closed=False;broker.failed=False;broker.wait_result=None;broker.errors=io.BytesIO()
        bad=Mock();bad.close.side_effect=OSError('lost close return')
        broker.child=SimpleNamespace(stdin=bad,stdout=io.BytesIO(),wait=Mock(return_value=1))
        with self.assertRaises(client.BrokerFault):broker.close()
        broker.child.wait.assert_called_once();self.assertTrue(broker.closed)
        broker.close();broker.child.wait.assert_called_once()

    def test_known_terminal_error_survives_close_and_unknown_data_is_not_serialized(self):
        raw=b'Traceback (most recent call last):\n  ignored frame\ntools.print_first_page_window.WindowFault: holder remains\n'
        broker=object.__new__(client.RootBroker);broker.closed=False;broker.failed=False;broker.wait_result=None;broker.errors=io.BytesIO(raw)
        broker.child=SimpleNamespace(stdin=io.BytesIO(),stdout=io.BytesIO(),wait=Mock(return_value=1))
        with self.assertRaisesRegex(client.BrokerFault,'holder remains'):broker.close()
        self.assertEqual(broker.diagnostics['wait_result'],1)
        self.assertEqual(broker.diagnostics['terminal_error'],'tools.print_first_page_window.WindowFault: holder remains')
        self.assertIsNone(client.stderr_metadata(b'untrusted application response, do not serialize\n')['terminal_error'])
        self.assertTrue(client.stderr_metadata(b'x'*4097)['stderr_truncated'])


if __name__=='__main__':unittest.main()
