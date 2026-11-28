"""Local packaging/lifecycle models. Real files, pipes and B1 DATA; no ARM exec."""
import ast
from contextlib import ExitStack
import dataclasses
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from driver_reimplementation import print_fake_admission as admission
from driver_reimplementation.print_transaction import TransactionFault
from tools import print_pi_ready_observe_once as w

R=Path(__file__).resolve().parents[1];U=R/'analysis/reimplementation/print-usb'

class RunTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);base=Path(self.temp.name).resolve()
        self.root=base/'observe';self.reg=self.root/'registry';self.root.mkdir(mode=0o700);f=self.root/'fixtures';f.mkdir(mode=0o700)
        for n in ('manifest.json','offline-only.job'):
            p=f/n;p.write_bytes((U/'first-paper/20261115-042641/candidate/bundle'/n).read_bytes());p.chmod(0o600)
        s=base/'b1';s.mkdir(mode=0o700);self.src=s/'gate-arm.data';self.src.write_bytes((U/'gate-b1-pi/20261118-134649/gate-arm.data').read_bytes());self.src.chmod(0o400)
        st=ExitStack();self.addCleanup(st.close)
        for k,val in dict(ROOT=self.root,REG=self.reg,SOURCE=self.src).items():st.enter_context(patch.object(w,k,val))
        self.o=w.ObserveOnce();self.calls=self.waits=0;self.reader=None;self.fault=None;self.events=[]
        st.enter_context(patch.object(w,'host'));st.enter_context(patch.object(self.o,'_platform_gate'));st.enter_context(patch.object(self.o,'_preloads'))
        st.enter_context(patch.object(w.resource,'getrlimit',return_value=(0,0)));st.enter_context(patch.object(self.o,'_spawn',side_effect=self.spawn))
        st.enter_context(patch.object(w,'observe_ready_then_stop',side_effect=self.obs));self.addCleanup(self.close_reader)
    def close_reader(self):
        if self.reader is not None:os.close(self.reader);self.reader=None
    def spawn(self,argv,env):
        self.calls+=1;o=self.o;self.assertTrue((self.reg/'parent.once').exists());self.assertEqual(o._ledger.sequence,2)
        self.assertEqual(o._image_ok().stat().st_mode&0o777,0o500);self.assertNotEqual(self.src.stat().st_ino,o._image_ok().stat().st_ino)
        self.assertEqual(tuple(map(int,argv[8:10])),o._ipc);self.assertEqual(set(env),{'PATH','LANG','LC_ALL','TZ'})
        if self.fault=='spawn-unknown':raise OSError('no known Popen')
        ready,decision=o._ipc;self.reader=os.dup(decision);os.set_blocking(self.reader,False)
        os.write(ready,admission._packet(1,32145,bytes.fromhex(w.sha(o.cap))))
        test=self
        class Child:
            pid=32145;returncode=None
            def wait(self):
                test.waits+=1;c=o._channel.status();test.assertEqual(c.pending_known_descriptors,0);test.assertFalse(c.decision_write_attempted)
                test.assertEqual(os.read(test.reader,65),b'');test.close_reader();test.events.append('wait-after-eof')
                if test.fault=='lost-wait':raise OSError('modeled wait loss')
                out=dict(admission_test_only=True,legacy_main_called=False,ready_bytes=64,ready_close_returned=1,
                         complete_decision_eof_observed=0,decision_close_returned=1,pipe_close_uncertain=0,fake_init_calls=0,fake_bulk_calls=0,
                         safe_to_retry=False,device_print_verified=False);os.write(o._stdout.number,w._encoded(out));self.returncode=125;return 125
        return Child()
    def obs(self,owner):
        self.assertEqual(owner._stage,'observe-ready');self.assertEqual(owner._pid,owner._child.pid);self.assertTrue(owner._channel.status().ready_packet_and_eof_observed)
        self.events.append('observe');owner.request_stop()
        if self.fault=='obs-failed':raise TransactionFault('Fixed DSO layout differs')
        if self.fault=='interrupt':owner.external_stop=True
        return dict(model=True,samples=2,decision_permitted=False)
    def test_sample_then_pure_eof(self):
        r=self.o.run();self.assertEqual(r['status'],'observed-then-eof');self.assertEqual(self.events,['observe','wait-after-eof']);self.assertEqual(self.waits,1)
        self.assertEqual(r['ack_records'],5);self.assertEqual(r['native'],'absent');self.assertEqual(r['child_wait'],125);self.assertFalse(r['channel']['decision_write_attempted'])
        with self.assertRaises(TransactionFault):self.o.run()
        self.assertEqual(self.calls,1)
    def test_existing_registry_refused_before_spawn(self):
        self.reg.mkdir(mode=0o700);p=self.reg/'parent.once';p.write_bytes(b'old');r=self.o.run();self.assertEqual(r['status'],'unknown');self.assertEqual(self.calls,0);self.assertEqual(p.read_bytes(),b'old')
    def test_wrong_source_mode_preserves_reservation(self):
        self.src.chmod(0o600);r=self.o.run();self.assertFalse(r['spawn_attempted']);self.assertTrue((self.reg/'parent.once').is_file());self.assertEqual(self.calls,0)
    def test_source_digest_refused(self):
        self.src.chmod(0o600);self.src.write_bytes(b'X'*43824);self.src.chmod(0o400);r=self.o.run();self.assertFalse(r['spawn_attempted']);self.assertEqual(self.calls,0)
    def test_lost_wait_no_output_capture(self):
        self.fault='lost-wait';r=self.o.run();self.assertEqual(self.waits,1);self.assertFalse(r['exit_observed']);self.assertIsNone(r['output']);self.assertEqual(r['status'],'unknown')
    def test_unknown_spawn_no_pid_guess(self):
        self.fault='spawn-unknown';r=self.o.run();self.assertFalse(r['spawn_returned']);self.assertFalse(r['wait_attempted']);self.assertTrue(r['spawn_attempted']);self.assertEqual(r['native'],'unknown')
    def test_observation_failure_wait_not_upgraded(self):
        self.fault='obs-failed';r=self.o.run();self.assertIsNone(r['observation']);self.assertEqual(self.waits,1);self.assertEqual(r['child_wait'],125);self.assertEqual(r['status'],'unknown')
    def test_external_stop_not_success(self):
        self.fault='interrupt';r=self.o.run();self.assertEqual(r['status'],'unknown');self.assertTrue(r['external_stop']);self.assertEqual(self.waits,1)
    def test_log_loss_after_spawn_retains_child_and_waits(self):
        orig=w.Journal.record
        def record(ledger,kind,data,**kw):
            orig(ledger,kind,data,**kw)
            if kind=='spawn-returned':ledger.failed=True;raise OSError('lost return')
        with patch.object(w.Journal,'record',record):r=self.o.run()
        self.assertTrue(r['journal_failed']);self.assertEqual(r['pid'],32145);self.assertEqual(r['status'],'unknown');self.assertEqual(self.events,['wait-after-eof']);self.assertEqual(self.waits,1)
    def test_log_loss_before_spawn_no_child(self):
        with patch.object(w.Journal,'_checkpoint',side_effect=OSError('lost fsync')):r=self.o.run()
        self.assertEqual(r['ack_records'],0);self.assertTrue(r['journal_failed']);self.assertFalse(r['spawn_attempted']);self.assertTrue((self.reg/'parent.once').exists())
    def test_end_log_failure_does_not_erase_wait(self):
        orig=w.Journal.record
        def record(ledger,kind,data,**kw):
            if kind=='end':ledger.failed=True;raise OSError('lost final log')
            return orig(ledger,kind,data,**kw)
        with patch.object(w.Journal,'record',record):r=self.o.run()
        self.assertEqual(r['status'],'unknown');self.assertEqual(r['child_wait'],125);self.assertIsNotNone(r['observation']);self.assertEqual(self.waits,1)

class SurfaceTests(unittest.TestCase):
    def test_wrapper_has_no_decision_or_alternate_run(self):
        tree=ast.parse(Path(w.__file__).read_bytes(),feature_version=(3,11));attrs={n.attr for n in ast.walk(tree) if isinstance(n,ast.Attribute)}
        self.assertTrue(attrs.isdisjoint({'decide','Popen','system','kill','terminate','poll','setattr','execv','execve'}));self.assertNotIn('allow-fake',Path(w.__file__).read_text())
        self.assertIs(w.ObserveOnce._spawn,w.GatedFakeController._spawn);self.assertEqual(dict(w.LINUX_GATE_BUILDS),{})
    def test_fixed_namespace_is_not_b2(self):
        self.assertEqual(w.REG/w.ARTIFACTS/'backend',Path(w.v2.OBSERVER_IMAGE));self.assertNotEqual(w.v2.IMAGE,w.v2.OBSERVER_IMAGE)

if __name__=='__main__':unittest.main()
