"""Local model-only tests. The B1 image is copied as DATA; Popen is simulated."""
from contextlib import ExitStack
from dataclasses import replace
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from driver_reimplementation import print_gated_parent as g
from driver_reimplementation.print_transaction import TransactionFault
from tools import print_pi_fixed_normal as n
from tools import test_print_gated_parent as parent
from tools import test_print_child_maps_v2 as fixture
from tools import test_print_ready_observer as observer

FILES=(replace(fixture.FILES[0],path=n.SPEC[0][0]),*fixture.FILES[1:]);RAW=fixture.RAW.replace(fixture.I.encode(),FILES[0].path.encode())

def modeled_pair():
    return ((RAW,FILES,dict(pid=12345,ppid=42,start_ticks=900,threads=1),n._NormalView._assess(RAW,FILES)),(('dir',1),('file',1)))

class BindingTests(unittest.TestCase):
    def test_only_new_namespace(self):
        self.assertEqual(n._NormalView._assess(RAW,FILES)['profile'],n.PROFILE)
        for assessor in (n.maps.assess_fixed_maps,n.maps.assess_observer_maps):
            with self.assertRaises(TransactionFault):assessor(RAW,FILES)
        for path in (n.maps.OBSERVER_IMAGE,n.maps.IMAGE):
            files=(replace(FILES[0],path=path),*FILES[1:])
            with self.assertRaises(TransactionFault):n._NormalView._assess(RAW.replace(FILES[0].path.encode(),path.encode()),files)
        self.assertEqual(dict(n.LINUX_GATE_BUILDS),{})
    def test_fixed_normal_view_io_model(self):
        io=observer.IO();old=observer.REG;new=str(n.REG)
        io.borrowed={k:p.replace(old,new) for k,p in io.borrowed.items()};io.infos={p.replace(old,new):s for p,s in io.infos.items()}
        io.o._policy['registry_path']=new;io.facts=FILES
        read=io.read
        def via(fd,size):
            if io.path(fd)!=observer.PROC+'/maps':return read(fd,size)
            off=io.positions[fd];block=RAW[off:off+size];io.positions[fd]+=len(block);return block
        io.read=via
        with io.patches():
            before=n.FixedNormal._sample_pair(io.o,None);after=n.FixedNormal._sample_pair(io.o,before[0][2])
        self.assertEqual(before,after);self.assertEqual(io.maps_count,4);self.assertEqual(io.stat_count,8);self.assertEqual(len(io.hashes),20)
        self.assertEqual(set(io.closed),set(io.opened));self.assertFalse(io.o._stop);self.assertEqual(after[0][3]['profile'],n.PROFILE)

class Integration(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);base=Path(self.tmp.name).resolve();st=ExitStack();self.addCleanup(st.close)
        h=self.h=parent.ModelTests('runTest');h.root,h.bundle,h.cap,_=parent.fixture(base,label=bytes.fromhex(n.LABEL));h.build=base/'b1.data';parent.put(h.build,(parent.ROOT/'analysis/reimplementation/print-usb/gate-b1-pi/20261118-134649/gate-arm.data').read_bytes());h.build.chmod(0o400)
        h.spawns=h.waits=0;h.model_reads=[];h.linux=True
        for k,val in dict(ROOT=base,REG=h.root,BUNDLE=h.bundle,SOURCE=h.build).items():st.enter_context(patch.object(n,k,val))
        h.c=self.c=n.FixedNormal(h.cap);bound=self.c._child_mapping_observation
        st.enter_context(h.model());st.enter_context(patch.object(h.c,'_child_mapping_observation',bound));st.enter_context(patch.object(h.c,'_check_preloads'))
        self.calls=[];self.mode=None
        def measure(life):
            self.calls.append((self.c._stage,self.c._decision_checkpoint_returned,life));pair=modeled_pair()
            if self.mode=='first' or self.mode=='second' and life:raise TransactionFault('model inaccessible')
            if life and self.mode=='stamp':return pair[0],('replacement',)
            if life and self.mode=='bytes':return (pair[0][0]+b' ',*pair[0][1:]),pair[1]
            return pair
        st.enter_context(patch.object(h.c,'_sample_pair',side_effect=measure))
    def run_one(self):
        r=self.c.run();self.assertEqual((self.h.spawns,self.h.waits),(1,1));self.assertFalse(r['channel']['pending_known_descriptors']);self.assertIsNone(self.c._before);return r
    def test_normal_only_after_returned_intent(self):
        r=self.run_one();self.assertEqual(r['status'],'fake-normal-observed');self.assertEqual(r['channel']['accepted_decision_bytes'],64);self.assertEqual(self.c.pairs_returned,2)
        self.assertEqual(self.calls[0],('checks',False,None));self.assertEqual(self.calls[1],('decision',True,modeled_pair()[0][2]));self.assertEqual(len(parent.ledger(self.h.root)['records']),11)
        with self.assertRaises(TransactionFault):self.c.run()
    def refused(self):
        r=self.run_one();self.assertEqual(r['status'],'unknown');self.assertEqual(r['child_returncode'],125);self.assertFalse(r['channel']['decision_write_attempted']);self.assertFalse(r['channel']['allow_may_have_been_delivered']);return r
    def test_first_fault(self):
        self.mode='first';self.assertFalse(self.refused()['decision_intent_checkpoint_returned']);self.assertEqual(len(self.calls),1)
    def test_second_fault(self):
        self.mode='second';self.assertTrue(self.refused()['decision_intent_checkpoint_returned'])
    def test_changed_metadata_across_intent(self):
        self.mode='stamp';self.assertTrue(self.refused()['decision_intent_checkpoint_returned'])
    def test_changed_raw_even_when_summary_equal(self):
        self.mode='bytes';self.assertTrue(self.refused()['decision_intent_checkpoint_returned'])
    def fsync_loss(self,which):
        sync=os.fsync
        def inject(fd):
            sync(fd);l=self.c._ledger
            if l and l.pending_kind=='decision-intent' and fd==(self.c._root.number if which=='root' else l.descriptor.number):raise OSError('lost sync return')
        with patch.object(os,'fsync',inject):r=self.refused()
        self.assertFalse(r['decision_intent_checkpoint_returned']);self.assertEqual(r['acknowledged_parent_records'],6);self.assertEqual(len(self.calls),1)
        self.assertTrue(parent.ledger(self.h.root)['decision_intent_record_present'])
    def test_file_sync_loss_no_go(self):self.fsync_loss('file')
    def test_root_sync_loss_no_go(self):self.fsync_loss('root')
    def test_generic_policy_rejects_same_build(self):
        p=dict(self.c._policy);p['schema']=g.POLICY_SCHEMA;p.pop('faults',None);data=g._encoded(p)
        with self.assertRaises(TransactionFault):g.parse_policy(data,n.sha(data))
    def test_prior_label_not_valid(self):
        wrong=bytearray(self.h.cap);wrong[168:200]=b'x'*32
        with self.assertRaises(TransactionFault):n.fixed_policy(bytes(wrong),self.h.root.lstat())

if __name__=='__main__':unittest.main()
