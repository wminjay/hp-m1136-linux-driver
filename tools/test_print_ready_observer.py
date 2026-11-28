# SPDX-License-Identifier: GPL-2.0-or-later
"""Darwin-only evidence scope: modeled Linux syscalls; no live child/proc accesses."""
from contextlib import ExitStack
from dataclasses import replace
import hashlib
import os
from pathlib import Path
import stat
import tempfile
import threading
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from driver_reimplementation import print_ready_observer as a
from driver_reimplementation import print_child_maps_v2 as v
from driver_reimplementation import print_fake_admission as admission
from driver_reimplementation.print_gated_parent import GatedFakeController
from driver_reimplementation.print_transaction import TransactionFault, _identity
from tools import test_print_child_maps_v2 as fixture
from tools.test_print_child_maps import PID, PPID, info, stat_bytes
from tools import test_print_gated_parent as parent_tests

REG = v.OBSERVER_IMAGE.rsplit('/',2)[0]; ART = REG+'/parent-artifacts'; PROC = '/proc/'+str(PID)
RAW = fixture.RAW.replace(fixture.I.encode(),v.OBSERVER_IMAGE.encode())

class IO:
    """Unmodified owner fd bookkeeping and map assessor. File hashes (only) are
    modeled for nominal I/O sequences: historical system bytes aren't local."""
    def __init__(self, fault=None):
        self.fault=fault;self.opened={};self.closed=[];self.borrowed={70:REG,71:ART,72:v.OBSERVER_IMAGE}
        self.positions={};self.hashes=[];self.maps_count=self.stat_count=0
        self.facts=(replace(fixture.FILES[0],path=v.OBSERVER_IMAGE),*fixture.FILES[1:]);self.infos={}
        for i,p in enumerate(('/', '/usr','/usr/lib','/usr/lib/arm-linux-gnueabihf','/etc','/proc',PROC,REG,ART)):
            self.infos[p]=info(100+i,stat.S_IFDIR|(0o700 if p in (REG,ART) else 0o555),1000 if p in (REG,ART,PROC) else 0)
        for f in self.facts:
            s=info(f.inode,f.mode,f.uid,f.size);s.st_dev=os.makedev(f.major,f.minor);self.infos[f.path]=s
        for i,n in enumerate(('stat','maps')):self.infos[PROC+'/'+n]=info(130+i,stat.S_IFREG|0o444)
        self.infos[PROC+'/exe']=self.infos[v.OBSERVER_IMAGE]
        self.o=o=GatedFakeController.__new__(GatedFakeController);o._stop=o._failed=o._close_uncertain=o._acquisition_unknown=False
        o._owner=threading.current_thread();o._stage='observe-ready';o._busy=o._spawn_returned=True;o._exit_observed=False
        o._descriptors=[];o._ledger=None;o._lane='linux';o._child=NS(pid=PID,returncode=None);o._pid=PID
        o._image=NS(number=72);o._artifacts=NS(number=71);o._root=NS(number=70);o._image_identity=_identity(self.infos[v.OBSERVER_IMAGE])
        o._policy=dict(registry_path=REG,build_sha256=self.facts[0].sha256,registry_dev=self.infos[REG].st_dev,registry_ino=self.infos[REG].st_ino)
        self.state=NS(stage='ready',ready_packet_and_eof_observed=True,child_pid_reported_by_caller=PID,failed=False,stop_requested=False,
                      decision_write_attempted=False,acquisition_uncertain=False,close_uncertain=False,decision=None,pending_known_descriptors=1)
        o._channel=NS(status=lambda:self.state,request_stop=lambda:setattr(self.state,'stop_requested',True))
    def path(self,fd):
        if fd in self.closed:raise AssertionError('fd reused after close attempt')
        return self.borrowed[fd] if fd in self.borrowed else self.opened[fd]
    def name(self,n,fd):return n if fd is None else self.path(fd).rstrip('/')+'/'+n
    def open(self,n,flags,*,dir_fd=None):
        p=self.name(n,dir_fd);s=self.infos[p]
        if not (dir_fd is not None or n=='/') or p in self.borrowed.values() or p.endswith('/exe'):raise AssertionError('off-scope open')
        if flags!=(a._FLAGS|(os.O_DIRECTORY if stat.S_ISDIR(s.st_mode) else 0)):raise AssertionError('open flags')
        if self.fault=='denied' and p==v.CONFIG:raise PermissionError('modeled open denial')
        fd=200+len(self.opened);self.opened[fd]=p;self.positions[fd]=0
        if p==PROC+'/maps':self.maps_count+=1
        if p==PROC+'/stat':self.stat_count+=1
        return fd
    def stat(self,name,*,dir_fd=None,follow_symlinks=True):
        p=self.name(name,dir_fd)
        if follow_symlinks!=(p==PROC+'/exe'):raise AssertionError('unexpected link policy')
        s=self.infos[p]
        if self.maps_count>=1 and ((self.fault=='replace' and p==v.CONFIG) or (self.fault=='dir-change' and p=='/usr/lib') or (self.fault=='exe-change' and p==PROC+'/exe')):
            return NS(**(vars(s)|dict(st_ino=s.st_ino+1000)))
        if self.fault=='exit' and self.maps_count==1 and p==PROC+'/exe':raise FileNotFoundError('modeled exit')
        return s
    def read(self,fd,n):
        p=self.path(fd);offset=self.positions[fd]
        if p==PROC+'/maps':
            if self.fault=='read-error':raise OSError('modeled maps read')
            if self.fault=='stop':self.o.request_stop()
            raw=RAW.replace(fixture.A.replace(fixture.I.encode(),v.OBSERVER_IMAGE.encode()),b'') if self.fault=='bad-map' else RAW
            if self.fault=='maps-change' and self.maps_count==2:raw=raw.replace(fixture.H,b'')
            if self.fault=='oversize':raw=b'x'*65537
        elif p==PROC+'/stat':
            raw=stat_bytes(start=900+int(self.fault=='pid-reused' and self.stat_count>=3),state=b'Z' if self.fault=='zombie' and self.stat_count==2 else b'S')
        else:raise AssertionError('read of non-proc file')
        if self.fault=='short-proc':n=1
        block=raw[offset:offset+n];self.positions[fd]+=len(block);return block
    def hash(self,owner,fd,size):
        p=self.path(fd);f=next(x for x in self.facts if x.path==p)
        if size!=f.size:raise AssertionError('wrong hash size')
        self.hashes.append(p)
        if self.fault=='second-pin' and self.hashes.count(p)==2 and p==v.CONFIG:return '0'*64
        return f.sha256
    def close(self,fd):
        p=self.path(fd)
        if fd in self.borrowed:raise AssertionError('closed borrowed handle')
        self.closed.append(fd)
        if self.fault=='close-loss' and p==v.CONFIG:raise OSError('lost final close return')
        if self.fault=='proc-close-loss' and p==PROC+'/maps':raise OSError('lost proc close return')
    def patches(self):
        s=ExitStack();u=NS(sysname='Linux',nodename='printpi',machine='armv6l',release='6.12.109+rpt-rpi-v6')
        for k,fn in dict(uname=lambda:u,geteuid=lambda:1000,getpid=lambda:PPID,sysconf=lambda k:4096,open=self.open,stat=self.stat,
                         fstat=lambda fd:self.infos[self.path(fd)],read=self.read,close=self.close).items():s.enter_context(patch.object(a.os,k,fn))
        s.enter_context(patch.object(a.struct,'calcsize',return_value=4));s.enter_context(patch.object(a,'_hash_fd',side_effect=self.hash))
        s.enter_context(patch.object(a.fcntl,'fcntl',side_effect=lambda fd,cmd:os.O_RDWR if self.fault=='writable' and fd==72 else os.O_RDONLY));return s

class ObserverTests(unittest.TestCase):
    def cleanup_check(self,x):
        self.assertTrue(x.o._stop and x.state.stop_requested);self.assertEqual(set(x.opened),set(x.closed));self.assertEqual(len(x.opened),len(x.closed))
    def test_two_samples_from_retained_child(self):
        x=IO()
        with x.patches():r=a.observe_ready_then_stop(x.o)
        self.cleanup_check(x);self.assertEqual((r['samples'],r['pid'],r['ppid'],r['start_ticks']),(2,PID,PPID,900));self.assertEqual(x.hashes,[f.path for f in x.facts]*2)
        self.assertEqual([f['path'] for f in r['files']],[f.path for f in x.facts]);self.assertEqual(r['files'][4]['inode'],50)
        self.assertEqual((x.maps_count,x.stat_count),(2,4));self.assertEqual(r['maps_sha256'],hashlib.sha256(RAW).hexdigest());self.assertFalse(r['decision_permitted']);self.assertFalse(r['production_authorized'])
    def check_refused(self,x):
        with x.patches(),self.assertRaises((TransactionFault,OSError,ValueError)):a.observe_ready_then_stop(x.o)
        self.cleanup_check(x)
    def test_new_and_historical_namespaces_disjoint(self):
        x=IO();self.assertNotEqual(v.assess_observer_maps(RAW,x.facts)['profile'],v.assess_fixed_maps(fixture.RAW,fixture.FILES)['profile'])
        with self.assertRaises(TransactionFault):v.assess_fixed_maps(RAW,x.facts)
        with self.assertRaises(TransactionFault):v.assess_observer_maps(fixture.RAW,fixture.FILES)
        x.o._policy['registry_path']=fixture.I.rsplit('/',2)[0];self.check_refused(x);self.assertFalse(x.opened)
    def test_phase_and_ready_required(self):
        for change in (lambda x:setattr(x.o,'_stage','checks'),lambda x:setattr(x.state,'decision_write_attempted',True),lambda x:setattr(x.state,'pending_known_descriptors',2),lambda x:setattr(x.o._child,'returncode',125),lambda x:setattr(x.o,'_pid',1)):
            x=IO();change(x);self.check_refused(x);self.assertFalse(x.opened)
    def test_wrong_thread_does_not_touch_owner(self):
        x=IO();x.o._owner=object()
        with x.patches(),self.assertRaises(TransactionFault):a.observe_ready_then_stop(x.o)
        self.assertFalse(x.opened or x.o._stop)
    def test_read_and_open_faults_stop_work(self):
        for name in ('denied','read-error','oversize','short-proc','bad-map','stop'):
            with self.subTest(name=name):
                x=IO(name);self.check_refused(x);self.assertLessEqual(x.maps_count,1);self.assertEqual(x.o._acquisition_unknown,name=='denied')
    def test_name_or_directory_replacement(self):
        for name in ('replace','dir-change','exe-change'):
            x=IO(name);self.check_refused(x);self.assertEqual(x.maps_count,1)
    def test_config_replacement_between_completed_samples(self):
        x=IO();sample=a._View.sample
        def between(view,*args):
            result=sample(view,*args)
            x.infos[v.CONFIG]=NS(**(vars(x.infos[v.CONFIG])|dict(st_ino=80)))
            return result
        with patch.object(a._View,'sample',between):self.check_refused(x)
        self.assertEqual((len(x.hashes),x.stat_count,x.maps_count),(5,2,1))
    def test_names_and_metadata_alone_cannot_supply_pin(self):
        x=IO();original=a._hash_fd
        with x.patches(),patch.object(a,'_hash_fd',original),patch.object(a.os,'pread',side_effect=lambda fd,n,off:b'x'*min(n,max(43824-off,0))) as rd:
            with self.assertRaisesRegex(TransactionFault,'digest differs'):a.observe_ready_then_stop(x.o)
        self.assertEqual(rd.call_count,2);self.assertEqual(x.maps_count,0);self.cleanup_check(x)
    def test_exit_zombie_or_reused_pid(self):
        for name in ('exit','zombie','pid-reused'):
            x=IO(name);self.check_refused(x)
            self.assertEqual(x.maps_count,1);self.assertEqual(len(x.hashes),5)
    def test_writable_borrowed_handle(self):
        x=IO('writable');self.check_refused(x);self.assertFalse(x.hashes)
    def test_samples_changed(self):
        for name,count in (('second-pin',1),('maps-change',2)):
            x=IO(name);self.check_refused(x);self.assertEqual(x.maps_count,count)
    def test_close_loss_even_after_complete_sampling_is_not_success(self):
        for name,count in (('close-loss',2),('proc-close-loss',1)):
            x=IO(name);self.check_refused(x);self.assertTrue(x.o._close_uncertain);self.assertEqual(x.maps_count,count)

class DigestTests(unittest.TestCase):
    def test_real_pread_on_returned_arm_data_keeps_shared_offset(self):
        p=Path(__file__).resolve().parents[1]/'analysis/reimplementation/print-usb/gate-b1-pi/20261118-134649/gate-arm.data'
        with p.open('rb',buffering=0) as f:
            f.seek(73);self.assertEqual(a._hash_fd(NS(_active=lambda:None),f.fileno(),43824),fixture.FILES[0].sha256);self.assertEqual(f.tell(),73)
    def test_bytes_not_facts(self):
        with tempfile.TemporaryFile() as f:
            f.write(b'y'*54);f.flush();h=a._hash_fd(NS(_active=lambda:None),f.fileno(),54);self.assertNotEqual(h,fixture.FILES[4].sha256)
            for size in (53,55):
                with self.assertRaises(TransactionFault):a._hash_fd(NS(_active=lambda:None),f.fileno(),size)
    def test_short_preads_have_a_call_bound(self):
        with patch.object(a.os,'pread',return_value=b'x') as p,self.assertRaises(ValueError):a._hash_fd(NS(_active=lambda:None),5,9512)
        self.assertEqual(p.call_count,64)

class ParentBoundaryTests(unittest.TestCase):
    def test_observation_handoff_closes_real_pipe_before_modeled_wait(self):
        # Actual packet/pipe/EOF, simulated Linux proc/files and child wait.
        cap=(Path(__file__).resolve().parents[1]/'analysis/reimplementation/print-usb/gate-b2-pi/20261119-011948/decoded-data/input/plan.bin').read_bytes()
        for fault in (None,'exit','close-loss'):
            with self.subTest(fault=fault):
                x=IO(fault);ch=x.o._channel=admission.FakeAdmissionChannel(cap);events=[]
                ch.prepare();ready,decision=ch.mark_spawn_attempted();reader=os.dup(decision)
                try:
                    os.set_blocking(reader,False)
                    os.write(ready,admission._packet(1,PID,hashlib.sha256(cap).digest()));ch.child_started(PID);ch.receive_ready()
                    def wait():
                        self.assertEqual(ch.status().pending_known_descriptors,0);self.assertEqual(os.read(reader,65),b'');events.append('wait');return 125
                    x.o._child.wait=wait
                    try:
                        with x.patches():
                            if fault:
                                with self.assertRaises(OSError):a.observe_ready_then_stop(x.o)
                            else:self.assertEqual(a.observe_ready_then_stop(x.o)['samples'],2)
                    finally:
                        x.o._close_channel();events.append('ipc-closed');self.assertEqual(x.o._child.wait(),125)
                    self.assertEqual(events,['ipc-closed','wait']);self.assertTrue(ch.status().stop_requested)
                    self.assertFalse(ch.status().decision_write_attempted);self.assertEqual(set(x.closed),set(x.opened))
                finally:
                    ch.abort();os.close(reader)
    def test_miswiring_into_normal_checks_fails_closed_before_wait(self):
        # Real anonymous pipes, modeled Popen/wait. Wrong stage must stop BEFORE I/O.
        h=parent_tests.ModelTests('runTest');h.setUp();self.addCleanup(h.doCleanups);h.use_linux_model()
        with h.model(),patch.object(h.c,'_child_mapping_observation',side_effect=lambda:a.observe_ready_then_stop(h.c)):
            r=h.c.run(bundle=h.bundle,build=h.build)
        self.assertEqual((h.spawns,h.waits,r['child_returncode']),(1,1,125));self.assertEqual(r['status'],'unknown');self.assertTrue(r['stop_requested'])
        self.assertFalse(r['channel']['decision_write_attempted']);self.assertFalse(r['decision_intent_checkpoint_returned']);self.assertEqual(r['channel']['pending_known_descriptors'],0)

if __name__=='__main__':unittest.main()
