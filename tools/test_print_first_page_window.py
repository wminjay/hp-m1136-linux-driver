"""Actual temp-tree journal/intent I/O; explicit service/process/issuer models.

No root execution, live unit action, formal approval, USB or print is performed.
These tests exercise the actor, not a replacement for physical acceptance.
"""
from contextlib import contextmanager, ExitStack
from copy import deepcopy
import io
import json
import os
import select
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import print_first_page_window as window
from tools.test_print_first_page_issue import fixture as issue_fixture
from tools.test_print_native_receipts import normal_model, wire
from tools import test_print_transport_outcome as host_models


def denial():
    return window.issue.encoded(dict(stage='admission',transport_called=False,transport_result='argument',confirmed_bytes=0,
        bulk_calls=0,audit_callbacks=0,audit_delivered=0,audit_failed=0,release_returned=0,close_returned=0,exit_returned=0,
        journal_created=0,journal_failed=0,journal_finished=0,journal_close_uncertain=0,acknowledged_records=0,
        exit_code_candidate=2,safe_to_retry=False,device_print_verified=False))+b'\n'


@contextmanager
def fixture(*,inactive_path=False):
    with issue_fixture() as f,ExitStack() as stack:
        t=f.tree;t.names=(*t.names,'window.once','admission.intent',f.capsule[168:200].hex()+'.pjt')
        model=SimpleNamespace(exited=False,actions=[],pidfd=None)
        model.rows={name:dict(Id=name,LoadState='loaded',ActiveState='active',SubState=('running' if name.endswith('.service') else
                    'listening' if name.endswith('.socket') else 'waiting'),Job='',Triggers='',TriggeredBy='',
                    UnitFileState='enabled',InvocationID='1'*32) for name in window.UNITS}
        if inactive_path:model.rows['cups.path'].update(ActiveState='inactive',SubState='dead',InvocationID='')
        def pidfd(pid,flags):
            if (pid,flags)!=(333,0):raise AssertionError('wrong child')
            fd,writer=os.pipe();os.close(writer);t.fds[fd]='model-pidfd';model.pidfd=fd;return fd
        def control(verb,name):
            model.actions.append((verb,name));t.event('service:'+verb+':'+name)
            model.rows[name].update(ActiveState='inactive' if verb=='stop' else 'active',
                SubState='dead' if verb=='stop' else 'running' if name.endswith('.service') else 'listening' if name.endswith('.socket') else 'waiting',
                InvocationID='' if verb=='stop' else '2'*32)
            return dict(returncode=0,stdout_bytes=0,stderr_bytes=0)
        def issuer(scope,capsule,grant,ready,pin):
            if (scope,capsule,grant,ready,pin)!=(f.scope,f.capsule,f.grant,f.ready,f.pin):raise AssertionError('issuer inputs')
            leaf=t.anchor/'approval';leaf.write_bytes(grant);leaf.chmod(0o444)
            return dict(issuer_wait=0,receipt=dict(result='approval-publication-calls-returned',grant_sha256=window.issue.sha(grant).hex(),
                scope_sha256=pin,child_pid=333,parent_pid=222,registry_dev=f.candidate['registry'][0],registry_ino=f.candidate['registry'][1]))
        t.getpid=lambda:111;t.pidfd_open=pidfd
        poller=SimpleNamespace(register=lambda fd,flags:None,poll=lambda timeout: [(model.pidfd,select.POLLIN)] if model.exited else [])
        stack.enter_context(patch.object(window,'os',t));stack.enter_context(patch.object(window.select,'poll',return_value=poller))
        stack.enter_context(patch.object(window,'snapshot',side_effect=lambda:deepcopy(model.rows)))
        stack.enter_context(patch.object(window,'control',side_effect=control))
        stack.enter_context(patch.object(window,'issuer_process',side_effect=issuer))
        stack.enter_context(patch.object(window.live,'survey',return_value=dict(queue_coverage='pinned-cups-2.4.2-valid-active-job-list',
            scanner=dict(classification='reported-idle-no-nonterminal-jobs',nonterminal_jobs=0))))
        w=window.Window(f.scope,f.capsule,f.ready,approved_scope_sha256=f.pin)
        f.window=w;f.model=model;t.events.clear()
        try:yield f
        finally:w.close()


def arm(f):
    w=f.window;w.begin();w.publish(f.grant)
    fields=window.issue.PACKET.unpack(f.ready)
    request=window.issue.PACKET.pack(fields[0],2,*fields[2:8],window.issue.sha(f.grant),bytes.fromhex(f.pin))
    leaf=f.tree.anchor/'registry/admission.intent';leaf.write_bytes(request);leaf.chmod(0o600)
    s=leaf.stat();f.tree.owners[(s.st_dev,s.st_ino)]=(1000,1000)
    w.arm()


def normal(f):
    _,events=normal_model(2807)
    for record in events:
        if (record['operation'],record['edge'])==(8,1):record['native_result']=42
    leaf=f.tree.anchor/'registry'/(f.capsule[168:200].hex()+'.pjt')
    leaf.write_bytes(wire(f.capsule,events));leaf.chmod(0o600)
    s=leaf.stat();f.tree.owners[(s.st_dev,s.st_ino)]=(1000,1000)
    host=host_models.HostReports();host.setUp();return json.dumps(host.out).encode()


class MaintenanceActor(unittest.TestCase):
    def test_public_snapshot_accepts_running_activation_units_and_requires_active_identity(self):
        rows={n:dict(Id=n,ActiveState='active',SubState='running',UnitFileState='enabled',InvocationID='1'*32) for n in window.UNITS}
        with patch.object(window.issue,'unit_states',return_value=rows):
            self.assertEqual(window.snapshot(),rows)
            rows['cups.socket'].pop('InvocationID')
            with self.assertRaises(window.WindowFault):window.snapshot()
            rows['cups.socket'].update(ActiveState='inactive',SubState='dead')
            self.assertNotIn('InvocationID',window.snapshot()['cups.socket'])
            rows['cups.service']['SubState']='listening'
            with self.assertRaises(window.WindowFault):window.snapshot()

    def test_pauses_in_fixed_order_and_logs_before_every_action(self):
        with fixture() as f:
            result=f.window.begin();self.assertEqual(result['result'],'fixed-window-paused')
            self.assertEqual(f.model.actions,[('stop',n) for n in window.UNITS])
            frames=[json.loads(line) for line in (f.tree.anchor/'window.once').read_bytes().splitlines()]
            self.assertEqual([r['event'] for r in frames],['window-begin']+['stop-intent','stop-return']*4+['window-paused'])
            previous=bytes(32)
            for seq,frame in enumerate(frames):
                self.assertEqual((frame['sequence'],frame['previous_sha256']),(seq,previous.hex()))
                previous=window.issue.sha(window.issue.encoded(frame))
            for i,event in enumerate(f.tree.events):
                if event.startswith('service:'):
                    self.assertEqual(f.tree.events[i-2:i],['sync:window.once','sync:m1136-first-page'])
            self.assertFalse((f.tree.anchor/'approval').exists())

    def test_full_known_host_return_restores_original_active_set(self):
        with fixture(inactive_path=True) as f:
            arm(f);out=normal(f);f.model.exited=True
            result=f.window.finish(out,b'',0)
            self.assertEqual(result['classification'],'matching-host-return-reports-only')
            self.assertFalse(result['paper_verified']);self.assertFalse(result['retry_allowed'])
            starts=[n for verb,n in f.model.actions if verb=='start']
            self.assertEqual(starts,['airsaned.service','cups.service','cups.socket'])
            self.assertEqual(f.model.rows['cups.path']['ActiveState'],'inactive')
            self.assertEqual(f.window.phase,'finished')
            with self.assertRaises(window.WindowFault):f.window.finish(out,b'',0)

    def test_known_ready_denial_restores_without_issuing_or_sending(self):
        with fixture() as f:
            f.window.begin();f.model.exited=True
            result=f.window.finish(denial(),b'',2)
            self.assertEqual(result['classification'],'known-admission-denial')
            self.assertFalse((f.tree.anchor/'approval').exists())
            self.assertEqual([n for verb,n in f.model.actions if verb=='start'],list(window.START_ORDER))

    def test_dependency_stops_are_observed_and_original_active_set_still_restored(self):
        with fixture() as f:
            def propagated(event):
                if event=='service:stop:cups.socket':
                    for name in ('cups.path','cups.service'):
                        f.model.rows[name].update(ActiveState='inactive',SubState='dead',InvocationID='')
            f.tree.after=propagated;f.window.begin();f.model.exited=True
            self.assertEqual(f.model.actions,[('stop','cups.socket'),('stop','airsaned.service')])
            f.window.finish(denial(),b'',2)
            self.assertEqual([n for verb,n in f.model.actions if verb=='start'],list(window.START_ORDER))

    def test_existing_partial_or_symlink_window_is_never_adopted(self):
        for kind in ('partial','link'):
            with self.subTest(kind=kind),fixture() as f:
                leaf=f.tree.anchor/'window.once'
                if kind=='partial':leaf.write_bytes(b'lost prior return')
                else:leaf.symlink_to('registry.id')
                initial=leaf.lstat()
                with self.assertRaises(FileExistsError):f.window.begin()
                self.assertEqual(leaf.lstat().st_ctime_ns,initial.st_ctime_ns);self.assertFalse(f.model.actions)

    def test_failure_before_initial_durable_record_never_stops_a_unit(self):
        for label in ('write:window.once','sync:window.once','sync:m1136-first-page'):
            with self.subTest(label=label),fixture() as f:
                def fail(event):
                    if event==label:raise OSError('lost return')
                f.tree.after=fail
                with self.assertRaises(OSError):f.window.begin()
                self.assertFalse(f.model.actions);f.tree.after=lambda _:None
                with self.assertRaises(window.WindowFault):f.window.begin()

    def test_unknown_stop_return_never_retries_or_restores(self):
        with fixture() as f:
            def fail(event):
                if event=='service:stop:cups.service':raise OSError('unknown systemctl result')
            f.tree.after=fail
            with self.assertRaises(OSError):f.window.begin()
            f.tree.after=lambda _:None;f.model.exited=True
            with self.assertRaises(window.WindowFault):f.window.finish(denial(),b'',2)
            self.assertEqual(f.model.actions,[('stop',n) for n in window.UNITS[:3]])

    def test_failure_after_each_begin_record_leaves_no_further_service_action(self):
        with fixture() as f:f.window.begin();order=f.tree.events.copy()
        for index,event in enumerate(order):
            if not event.startswith(('write:window.once','sync:window.once','sync:m1136-first-page')):continue
            with self.subTest(index=index,event=event),fixture() as f:
                def fail(label):
                    if len(f.tree.events)==index+1:raise OSError('lost durable return')
                f.tree.after=fail
                with self.assertRaises(OSError):f.window.begin()
                self.assertTrue(all(not e.startswith('service:') for e in f.tree.events[index+1:]));f.tree.after=lambda _:None

    def test_reactivation_new_lifetime_and_configuration_change_block_pause(self):
        for case in ('reactivation','lifetime','config'):
            with self.subTest(case=case),fixture() as f:
                def tamper(event):
                    if event=='service:stop:cups.path':
                        row=f.model.rows['cups.socket' if case=='reactivation' else 'cups.service']
                        if case=='reactivation':row.update(ActiveState='active',SubState='listening')
                        elif case=='lifetime':row['InvocationID']='3'*32
                        else:row['UnitFileState']='disabled'
                f.tree.after=tamper
                with self.assertRaises(window.WindowFault):f.window.begin()
                self.assertFalse(any(v=='start' for v,n in f.model.actions))

    def test_issuer_failure_or_changed_receipt_prevents_arm(self):
        for case in ('wait','binding'):
            with self.subTest(case=case),fixture() as f:
                f.window.begin()
                with patch.object(window,'issuer_process',side_effect=OSError('unknown issuer')) if case=='wait' else \
                     patch.object(window,'issuer_process',return_value=dict(issuer_wait=0,receipt={})):
                    with self.assertRaises((OSError,window.WindowFault)):f.window.publish(f.grant)
                with self.assertRaises(window.WindowFault):f.window.arm()
                self.assertFalse(any(v=='start' for v,n in f.model.actions))

    def test_arm_requires_exact_durable_parent_intent(self):
        with fixture() as f:
            f.window.begin();f.window.publish(f.grant)
            with self.assertRaises(FileNotFoundError):f.window.arm()
            self.assertEqual(f.window.phase,'failed')

    def test_holder_or_expired_grant_prevents_go_window(self):
        for case in ('holder','time'):
            with self.subTest(case=case),fixture() as f:
                arm(f)
                f.window.phase='issued'
                if case=='holder':f.census.side_effect=window.issue.IssueFault('holder')
                else:
                    time_patch=patch.object(window.issue.time,'clock_gettime_ns',return_value=1_000_000_000)
                    time_patch.start();self.addCleanup(time_patch.stop)
                with self.assertRaises((window.WindowFault,window.issue.IssueFault)):f.window.arm()
                self.assertFalse(any(v=='start' for v,n in f.model.actions))

    def test_live_original_child_required_even_with_supplied_wait(self):
        with fixture() as f:
            f.window.begin()
            with self.assertRaisesRegex(window.WindowFault,'exit not observed'):f.window.finish(denial(),b'',2)
            self.assertFalse(any(v=='start' for v,n in f.model.actions))

    def test_unknown_transport_or_bad_process_receipts_never_restore(self):
        for case in ('short','stderr','wait','boolean','denial-extra','denial-journal'):
            with self.subTest(case=case),fixture() as f:
                arm(f);out=normal(f);f.model.exited=True;err=b'';rc=0
                if case=='short':
                    leaf=f.tree.anchor/'registry'/(f.capsule[168:200].hex()+'.pjt');leaf.write_bytes(leaf.read_bytes()[:-1])
                elif case=='stderr':err=b'unexpected'
                elif case=='wait':rc=-9
                elif case=='boolean':rc=False
                elif case=='denial-extra':out=denial().replace(b'"confirmed_bytes":0',b'"confirmed_bytes":true');rc=2
                else:out=denial();rc=2
                with self.assertRaises(window.WindowFault):f.window.finish(out,err,rc)
                self.assertFalse(any(v=='start' for v,n in f.model.actions))

    def test_remaining_device_holder_prevents_restore_after_normal_return(self):
        with fixture() as f:
            arm(f);out=normal(f);f.model.exited=True;f.census.side_effect=window.issue.IssueFault('holder remains')
            with self.assertRaises(window.issue.IssueFault):f.window.finish(out,b'',0)
            self.assertFalse(any(v=='start' for v,n in f.model.actions))

    def test_failed_restore_is_not_retried_and_does_not_start_next_unit(self):
        with fixture() as f:
            f.window.begin();f.model.exited=True
            with patch.object(window,'control',return_value=dict(returncode=1,stdout_bytes=0,stderr_bytes=1)):
                with self.assertRaises(window.WindowFault):f.window.finish(denial(),b'',2)
            self.assertEqual(f.window.restored,{'airsaned.service'})
            self.assertEqual(f.window.phase,'failed')

    def test_close_does_not_restore_and_cannot_be_reentered(self):
        with fixture() as f:
            f.window.begin();f.window.close();f.window.close()
            self.assertFalse(f.tree.fds);self.assertFalse(any(v=='start' for v,n in f.model.actions))
            with self.assertRaises(window.WindowFault):f.window.publish(f.grant)

    def test_rpc_eof_closes_actor_without_automatic_restore(self):
        with fixture() as f:
            request=window.issue.encoded(dict(sequence=0,op='begin',scope=f.scope.hex(),capsule=f.capsule.hex(),ready=f.ready.hex()))+b'\n'
            out=io.BytesIO()
            with patch.object(window,'Window',return_value=f.window):
                with self.assertRaises(window.WindowFault):window.serve(io.BytesIO(request),out,approved_scope_sha256=f.pin)
            self.assertFalse(f.window.active);self.assertFalse(any(v=='start' for v,n in f.model.actions))
            self.assertEqual(json.loads(out.getvalue())['result']['result'],'fixed-window-paused')

    def test_rpc_full_sequence_reaches_real_actor_finish_and_closes_all_borrows(self):
        with fixture() as f:
            fields=window.issue.PACKET.unpack(f.ready)
            request=window.issue.PACKET.pack(fields[0],2,*fields[2:8],window.issue.sha(f.grant),bytes.fromhex(f.pin))
            intent=f.tree.anchor/'registry/admission.intent';intent.write_bytes(request);intent.chmod(0o600)
            s=intent.stat();f.tree.owners[(s.st_dev,s.st_ino)]=(1000,1000)
            rows=[dict(sequence=0,op='begin',scope=f.scope.hex(),capsule=f.capsule.hex(),ready=f.ready.hex()),
                  dict(sequence=1,op='issue',grant=f.grant.hex()),dict(sequence=2,op='arm'),
                  dict(sequence=3,op='finish',stdout=denial().hex(),stderr='',parent_wait=2)]
            original=f.window.finish
            def finish(*args):f.model.exited=True;return original(*args)
            out=io.BytesIO()
            with patch.object(window,'Window',return_value=f.window),patch.object(f.window,'finish',side_effect=finish):
                window.serve(io.BytesIO(b''.join(window.issue.encoded(r)+b'\n' for r in rows)),out,approved_scope_sha256=f.pin)
            replies=[json.loads(line) for line in out.getvalue().splitlines()]
            self.assertEqual([r['sequence'] for r in replies],[0,1,2,3])
            self.assertEqual(replies[-1]['result']['result'],'original-active-set-restored')
            self.assertEqual(f.window.phase,'finished');self.assertFalse(f.tree.fds)

    def test_fixed_commands_reject_arbitrary_unit_or_verb(self):
        for verb,name in (('restart','cups.service'),('start','ssh.service'),('stop','../cups.service')):
            with self.subTest(verb=verb,name=name),self.assertRaises(window.WindowFault):window.control(verb,name)

    def test_wait_interruption_still_reaps_owned_child_and_still_fails(self):
        from unittest.mock import Mock
        child=Mock();child.wait.side_effect=[InterruptedError('lost wait return'),0]
        with self.assertRaises(InterruptedError):window.wait_owned(child)
        self.assertEqual(child.wait.call_count,2)

    def test_working_tree_issuer_cannot_be_executed_as_root(self):
        with self.assertRaisesRegex(window.WindowFault,'sealed issuer source'):
            window.issuer_process(b'',b'',b'',b'','0'*64)


if __name__=='__main__':unittest.main()
