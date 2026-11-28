"""Real PRIVATE temporary-file tests; synthetic rings/uevents, never a live source."""
import copy
import errno
import hashlib
import json
import os
from pathlib import Path
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
from dataclasses import replace
from unittest.mock import patch
from driver_reimplementation.scanner_usbmon import Stats,CaptureFault
from driver_reimplementation.scanner_capture_store import PrivateJournal,StoreFault,retained_journals,verify_bytes,inspect_directory,now,FRAME,MAGIC
from driver_reimplementation.scanner_capture_boundary import IdentityGate,BatchAdapter,CopiedBatch
from driver_reimplementation.scanner_capture_pipeline import CapturePipeline
from test_scanner_usbmon import Harness,header,IDENTITY,ABI32,LIMITS

PATH='/devices/platform/usb1/1-1.3'


def event(seq,path='/devices/other',action='change',extra=b''):
    return (action+'@'+path+'\0ACTION='+action+'\0DEVPATH='+path+'\0SUBSYSTEM=usb\0SEQNUM='+str(seq)+'\0').encode()+extra


def gate(): return IdentityGate(IDENTITY,devpath=PATH,initial_sequence=100,max_age_ms=10)


def batch(items):
    ring=bytearray(); offsets=[]
    for raw,payload in items:
        offsets.append(len(ring)); ring.extend(raw); ring.extend(payload)
        ring.extend(b'\0'*((-len(ring))%64))
    return CopiedBatch(bytes(ring),tuple(offsets))


class CaptureIOTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='m1136-private-evidence-test-'); self.root=Path(self.temp.name)
        self.parent=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC); self.number=0
    def tearDown(self):
        for j in retained_journals(): j.close()
        self.assertEqual(retained_journals(),()); os.close(self.parent)
        # ONLY synthetic test fixtures are deleted here. Production never deletes
        # partial evidence, and tests using unknown fd outcomes run in children.
        self.temp.cleanup()
    def journal(self,**kw):
        j=PrivateJournal(IDENTITY,ABI32,max_bytes=kw.get('max_bytes',1048576),deadline_ms=now()+5000)
        self.number+=1; name='case-'+str(self.number); j.create(self.parent,name)
        return j,self.root/name
    def records(self):
        h=Harness(); h.pair(b'abc'); h.finish(); return h.capture
    def read(self,p): return (p/'events.part').read_bytes(),(p/'seal.json').read_bytes() if (p/'seal.json').exists() else None
    def seal(self,j,c):
        for r in c.records: j.append(r)
        return j.seal(c.summary())
    def adapter(self):
        h=Harness(); g=gate(); clock=[0]
        a=BatchAdapter(h.capture,g,clock=lambda:clock[0]); w=g.confirm(IDENTITY,observed_ms=0,now_ms=0)
        return h,g,clock,a,w
    def good_batch(self): return batch([(header(),b''),(header('C',length=3,captured=3),b'abc')])

    def test_private_modes_and_complete_file_hash(self):
        j,p=self.journal(); c=self.records(); status=self.seal(j,c)
        self.assertTrue(status['directory_fsync_returned']); j.close()
        self.assertEqual(stat.S_IMODE(p.stat().st_mode),0o700)
        for name in ('events.part','seal.json'): self.assertEqual(stat.S_IMODE((p/name).stat().st_mode),0o600)
        result=verify_bytes(*self.read(p)); self.assertTrue(result['file_consistent']); self.assertFalse(result['capture_complete'])
        self.assertEqual(result['durability'],'not-inferable-from-files')
    def test_readonly_inspection_does_not_modify_original(self):
        j,p=self.journal(); self.seal(j,self.records()); j.close(); before=self.read(p)
        fd=os.open(p,os.O_RDONLY|os.O_DIRECTORY)
        try: self.assertTrue(inspect_directory(fd)['file_consistent'])
        finally: os.close(fd)
        self.assertEqual(self.read(p),before)
    def test_existing_directory_and_unsafe_names_refused(self):
        j,p=self.journal(); old=self.read(p); j.close()
        k=PrivateJournal(IDENTITY,ABI32,max_bytes=16384,deadline_ms=now()+5000)
        with self.assertRaises(FileExistsError): k.create(self.parent,p.name)
        self.assertEqual(self.read(p),old)
        for name in ('../other','a/b','.','', 'a\0b'):
            k=PrivateJournal(IDENTITY,ABI32,max_bytes=16384,deadline_ms=now()+5000)
            with self.assertRaises(ValueError): k.create(self.parent,name)
    def test_nonprivate_parent_rejected_without_chmod(self):
        os.mkdir(self.root/'public',0o755); fd=os.open(self.root/'public',os.O_RDONLY|os.O_DIRECTORY)
        try:
            j=PrivateJournal(IDENTITY,ABI32,max_bytes=16384,deadline_ms=now()+5000)
            with self.assertRaises(StoreFault): j.create(fd,'child')
            self.assertFalse((self.root/'public/child').exists())
        finally: os.close(fd)
    def test_symlink_session_not_followed(self):
        os.mkdir(self.root/'other',0o700); os.symlink(self.root/'other',self.root/'link')
        j=PrivateJournal(IDENTITY,ABI32,max_bytes=16384,deadline_ms=now()+5000)
        with self.assertRaises(FileExistsError): j.create(self.parent,'link')
        self.assertEqual(list((self.root/'other').iterdir()),[])
    def test_symlink_and_hardlink_inspection_refused(self):
        j,p=self.journal(); self.seal(j,self.records()); j.close()
        fd=os.open(p,os.O_RDONLY|os.O_DIRECTORY)
        try:
            os.link(p/'events.part',p/'second-link')
            with self.assertRaises(StoreFault): inspect_directory(fd)
            os.unlink(p/'second-link') # Test fixture only.
            os.rename(p/'events.part',p/'saved'); os.symlink(p/'saved',p/'events.part')
            with self.assertRaises(StoreFault): inspect_directory(fd)
        finally: os.close(fd)
    def test_positive_short_FILE_writes_continue_exact_suffix(self):
        j,p=self.journal(); real=os.write; seen=[]
        def short(fd,data):
            n=min(19,len(data)); seen.append(data[:n]); return real(fd,data[:n])
        with patch('os.write',short): self.seal(j,self.records())
        j.close(); self.assertTrue(verify_bytes(*self.read(p))['file_consistent']); self.assertGreater(len(seen),4)
    def test_zero_write_stops_no_retry(self):
        j,p=self.journal(); c=self.records()
        with patch('os.write',return_value=0) as fn,self.assertRaises(StoreFault): j.append(c.records[0])
        self.assertEqual(fn.call_count,1)
        with self.assertRaises(StoreFault): j.append(c.records[0])
        self.assertFalse(verify_bytes(*self.read(p))['file_consistent'])
    def test_enospc_keeps_original_partial_frame(self):
        j,p=self.journal(); real=os.write; calls=[]
        def full(fd,data):
            calls.append(len(data))
            if len(calls)==1: return real(fd,data[:11])
            raise OSError(errno.ENOSPC,'synthetic disk full')
        with patch('os.write',full),self.assertRaises(OSError): j.append(self.records().records[0])
        before=(p/'events.part').read_bytes(); self.assertEqual(verify_bytes(before)['reason'],'partial-frame-header')
        j.close(); self.assertEqual((p/'events.part').read_bytes(),before); self.assertFalse((p/'seal.json').exists())
    def test_write_return_lost_does_not_replay_full_frame(self):
        for after in (False,True):
            j,p=self.journal(); real=os.write
            def interrupted(fd,data):
                if after: real(fd,data)
                raise KeyboardInterrupt('file write return lost')
            with patch('os.write',interrupted),self.assertRaises(KeyboardInterrupt): j.append(self.records().records[0])
            before=(p/'events.part').read_bytes()
            with self.assertRaises(StoreFault): j.append(self.records().records[0])
            self.assertEqual((p/'events.part').read_bytes(),before); j.close()
    def test_fsync_failure_never_creates_success_marker(self):
        j,p=self.journal(); c=self.records()
        for r in c.records: j.append(r)
        with patch('os.fsync',side_effect=OSError(errno.EIO,'synthetic sync error')),self.assertRaises(OSError): j.seal(c.summary())
        self.assertFalse((p/'seal.json').exists()); self.assertFalse(verify_bytes(*self.read(p))['file_consistent'])
    def test_marker_partial_write_not_success(self):
        j,p=self.journal(); c=self.records(); real=os.write
        for r in c.records: j.append(r)
        def interrupted(fd,data):
            if data.startswith(b'{"bytes"'):
                real(fd,data[:8]); raise OSError(errno.ENOSPC,'synthetic marker failure')
            return real(fd,data)
        with patch('os.write',interrupted),self.assertRaises(OSError): j.seal(c.summary())
        self.assertEqual(verify_bytes(*self.read(p))['reason'],'invalid-seal')
    def test_directory_sync_failure_separate_from_byte_consistency(self):
        j,p=self.journal(); c=self.records(); real=os.fsync
        def broken(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode): raise OSError(errno.EIO,'synthetic directory sync')
            return real(fd)
        with patch('os.fsync',broken),self.assertRaises(OSError): self.seal(j,c)
        self.assertFalse(j.status()['directory_fsync_returned'])
        self.assertTrue(verify_bytes(*self.read(p))['file_consistent'])
    def test_readback_corruption_refuses_seal(self):
        j,p=self.journal(); c=self.records()
        for r in c.records: j.append(r)
        with patch('os.pread',side_effect=lambda fd,n,o:b'X'*n),self.assertRaises(StoreFault): j.seal(c.summary())
        self.assertFalse((p/'seal.json').exists())
    def test_corrupt_reordered_truncated_and_appended_frames_refused(self):
        j,p=self.journal(); self.seal(j,self.records()); data,marker=self.read(p)
        changed=bytearray(data); changed[-3]^=1
        for raw in (bytes(changed),data[:-1],data+b'extra',data[:len(MAGIC)+5]):
            self.assertFalse(verify_bytes(raw,marker)['file_consistent'])
        n,l,_=FRAME.unpack_from(data,len(MAGIC)); end=len(MAGIC)+FRAME.size+l
        self.assertFalse(verify_bytes(data[:len(MAGIC)]+data[end:]+data[len(MAGIC):end],marker)['file_consistent'])
    def test_modified_marker_digest_refused(self):
        j,p=self.journal(); self.seal(j,self.records()); data,marker=self.read(p)
        m=json.loads(marker); m['sha256']='0'*64
        self.assertFalse(verify_bytes(data,json.dumps(m).encode())['file_consistent'])
    def test_non_target_record_refused_before_write(self):
        j,p=self.journal(); r=self.records().records[0]
        bad=replace(r,selection=replace(r.selection,raw_header=header(address=8)))
        before=self.read(p)
        with self.assertRaises(StoreFault): j.append(bad)
        self.assertEqual(self.read(p),before)
    def test_record_repeat_refused(self):
        j,p=self.journal(); r=self.records().records[0]; j.append(r)
        with self.assertRaises(StoreFault): j.append(r)
    def test_summary_record_count_must_match_journal(self):
        j,p=self.journal(); c=self.records(); j.append(c.records[0])
        with self.assertRaises(StoreFault): j.seal(c.summary())
        self.assertFalse((p/'seal.json').exists())
    def test_public_writer_configuration_readonly(self):
        j,p=self.journal()
        for attr,value in (('identity',replace(IDENTITY,address=8)),('abi',replace(ABI32,byteorder='big')),('deadline',now()+999999),('max_bytes',2**40)):
            with self.assertRaises(AttributeError): setattr(j,attr,value)
    def test_large_summary_nan_refused(self):
        j,p=self.journal(); c=self.records()
        for r in c.records: j.append(r)
        summary=c.summary(); summary['extra']=float('nan')
        with self.assertRaises(ValueError): j.seal(summary)
    def test_write_budget_and_expired_deadline(self):
        j,p=self.journal(); real=os.write
        with patch('os.write',side_effect=lambda fd,d:real(fd,d[:1])),self.assertRaises(StoreFault): j.append(self.records().records[0])
        k,p2=self.journal()
        with patch('driver_reimplementation.scanner_capture_store.now',return_value=k.deadline),self.assertRaises(StoreFault): k.append(self.records().records[0])
    def test_thread_affinity_for_files(self):
        j,p=self.journal(); errors=[]
        def foreign():
            try: j.close()
            except StoreFault: errors.append(True)
        t=threading.Thread(target=foreign); t.start(); t.join(); self.assertEqual(errors,[True])
    def test_uevent_foreign_metadata_not_retained(self):
        g=gate(); g.datagram(event(101,extra=b'SERIAL=PRIVATE-FOREIGN\0'),sender_port=0,truncated=False,receive_error=0)
        self.assertEqual(g.sequence,101); self.assertNotIn('PRIVATE-FOREIGN',repr(g.__dict__))
    def test_uevent_target_child_ancestor_invalidate(self):
        for p in (PATH,PATH+'/1-1.3:1.2','/devices/platform/usb1'):
            g=gate()
            with self.assertRaises(CaptureFault): g.datagram(event(101,p),sender_port=0,truncated=False,receive_error=0)
            with self.assertRaises(CaptureFault): g.confirm(IDENTITY,observed_ms=0,now_ms=0)
    def test_uevent_same_prefix_other_device_not_target(self):
        g=gate(); g.datagram(event(101,PATH+'0'),sender_port=0,truncated=False,receive_error=0); self.assertFalse(g.failed)
    def test_uevent_sequence_gap_duplicate_and_reset(self):
        for seq in (99,100,102):
            g=gate()
            with self.assertRaises(CaptureFault): g.datagram(event(seq),sender_port=0,truncated=False,receive_error=0)
    def test_uevent_untrusted_origin_truncation_and_loss(self):
        for port,truncated,loss in ((1,False,0),(0,True,0),(0,False,1),(0,False,None)):
            g=gate()
            with self.assertRaises(CaptureFault): g.datagram(event(101),sender_port=port,truncated=truncated,receive_error=loss)
    def test_uevent_missing_and_duplicate_keys_refused(self):
        for raw in (event(101)+b'SEQNUM=101\0',event(101).replace(b'SEQNUM=',b'OTHER='),event(101)[:-1]):
            g=gate()
            with self.assertRaises(CaptureFault): g.datagram(raw,sender_port=0,truncated=False,receive_error=0)
    def test_gate_public_identity_and_cursor_readonly(self):
        g=gate()
        for name,value in (('identity',replace(IDENTITY,address=8)),('sequence',999),('failed',False),('devpath','/devices/other')):
            with self.assertRaises(AttributeError): setattr(g,name,value)
    def test_witness_freshness_and_exact_identity(self):
        for copied,time_ms in ((False,11),(True,0)):
            g=gate(); w=g.confirm(IDENTITY,observed_ms=0,now_ms=0)
            with self.assertRaises(CaptureFault): g.check(copy.copy(w) if copied else w,time_ms)
    def test_snapshot_same_address_reenumerated_or_changed_config(self):
        for identity in (replace(IDENTITY,generation='new'),replace(IDENTITY,configuration=2)):
            with self.assertRaises(CaptureFault): gate().confirm(identity,observed_ms=0,now_ms=0)
    def test_batch_only_selected_payload_copied(self):
        h,g,clock,a,w=self.adapter(); secret=b'FOREIGN-NETWORK-DATA'
        b=batch([(header('C',address=8,length=len(secret),captured=len(secret)),secret),(header(),b''),(header('C',length=3,captured=3),b'abc')]); calls=[]
        def copier(offset,n): calls.append(offset); return b.ring[offset:offset+n]
        records=a.accept(b,witness=w,copy_payload=copier)
        self.assertEqual(len(records),2); self.assertNotIn(64,calls); a.acknowledge_local(b)
    def test_filler_body_not_copied(self):
        h,g,clock,a,w=self.adapter(); raw=bytearray(64); raw[8]=ord('@'); struct.pack_into('<I',raw,36,64)
        b=batch([(bytes(raw),b'X'*64)])
        a.accept(b,witness=w,copy_payload=lambda *args:self.fail('filler copied')); a.acknowledge_local(b)
    def test_validate_all_ranges_before_target_payload(self):
        for offsets in ((0,0),(0,1),(0,64),(10000,)):
            h,g,clock,a,w=self.adapter(); ring=header('C',length=64,captured=64)+b'X'*64
            b=CopiedBatch(ring,offsets)
            with self.assertRaises((ValueError,CaptureFault)): a.accept(b,witness=w,copy_payload=lambda *args:self.fail('payload copied before validating ranges'))
            self.assertIs(a.pending,b)
    def test_ring_wrap_keeps_offset_vector_order(self):
        h,g,clock,a,w=self.adapter()
        raw_c=header('C',length=3,captured=3)+b'abc'+b'\0'*61
        ring=raw_c+header(); b=CopiedBatch(ring,(128,0))
        a.accept(b,witness=w); self.assertEqual(len(h.capture.pairs),1); a.acknowledge_local(b)
    def test_mutable_ring_or_offset_vector_refused(self):
        with self.assertRaises(ValueError): CopiedBatch(bytearray(64),(0,))
        with self.assertRaises(ValueError): CopiedBatch(b'\0'*64,[0])
    def test_identity_invalidation_during_copy_prevents_commit(self):
        h,g,clock,a,w=self.adapter(); b=batch([(header('C',length=3,captured=3),b'abc')])
        def copy_change(*args):
            try: g.datagram(event(101,PATH),sender_port=0,truncated=False,receive_error=0)
            except CaptureFault: pass
            return b'abc'
        with self.assertRaises(CaptureFault): a.accept(b,witness=w,copy_payload=copy_change)
        self.assertEqual(h.capture.records,()); self.assertIs(a.pending,b)
    def test_copy_elapsed_time_does_not_refresh_witness(self):
        h,g,clock,a,w=self.adapter(); b=batch([(header('C',length=3,captured=3),b'abc')])
        def slow(*args): clock[0]=11; return b'abc'
        with self.assertRaises(CaptureFault): a.accept(b,witness=w,copy_payload=slow)
        self.assertEqual(h.capture.records,())
    def test_short_copy_and_interruption_keep_batch_held(self):
        for interrupted in (False,True):
            h,g,clock,a,w=self.adapter(); b=batch([(header('C',length=3,captured=3),b'abc')])
            def bad(*args):
                if interrupted: raise KeyboardInterrupt()
                return b'a'
            with self.assertRaises((CaptureFault,KeyboardInterrupt)): a.accept(b,witness=w,copy_payload=bad)
            with self.assertRaises(CaptureFault): a.acknowledge_local(b)
            self.assertIs(a.pending,b)
    def test_batch_local_ack_does_not_accept_copied_token(self):
        h,g,clock,a,w=self.adapter(); b=self.good_batch(); a.accept(b,witness=w)
        with self.assertRaises(CaptureFault): a.acknowledge_local(copy.copy(b))
        a.acknowledge_local(b); self.assertIsNone(a.pending)
    def test_full_pipeline_real_private_files_synthetic_input(self):
        h,g,clock,a,w=self.adapter(); j,p=self.journal(); pipeline=CapturePipeline(a,j); b=self.good_batch()
        self.assertEqual(pipeline.process(b,witness=w),2); self.assertIsNone(a.pending)
        pipeline.finish(identity=IDENTITY,at_ms=1,final_stats=Stats(0,0),witness=w); pipeline.close_files()
        self.assertTrue(verify_bytes(*self.read(p))['file_consistent'])
    def test_storage_failure_never_acknowledges_batch(self):
        h,g,clock,a,w=self.adapter(); j,p=self.journal(); pipeline=CapturePipeline(a,j); b=self.good_batch()
        with patch('os.write',side_effect=OSError(errno.ENOSPC,'synthetic disk full')),self.assertRaises(OSError): pipeline.process(b,witness=w)
        self.assertIs(a.pending,b)
        with self.assertRaises(CaptureFault): pipeline.process(b,witness=w)
        pipeline.close_files(); self.assertFalse((p/'seal.json').exists())
    def test_checkpoint_failure_never_acknowledges_batch(self):
        h,g,clock,a,w=self.adapter(); j,p=self.journal(); pipeline=CapturePipeline(a,j); b=self.good_batch()
        with patch('os.fsync',side_effect=OSError(errno.EIO,'synthetic sync')),self.assertRaises(OSError): pipeline.process(b,witness=w)
        self.assertIs(a.pending,b); pipeline.close_files()
    def test_pipeline_foreign_bytes_absent_from_file(self):
        h,g,clock,a,w=self.adapter(); j,p=self.journal(); pipeline=CapturePipeline(a,j)
        secret=b'UNRELATED-ETHERNET-BODY'
        b=batch([(header('C',address=8,length=len(secret),captured=len(secret)),secret),(header(),b''),(header('C',length=3,captured=3),b'abc')])
        pipeline.process(b,witness=w); pipeline.finish(identity=IDENTITY,at_ms=1,final_stats=Stats(0,0),witness=w); pipeline.close_files()
        import base64
        self.assertNotIn(base64.b64encode(secret),(p/'events.part').read_bytes())
    def test_real_child_process_death_leaves_unsealed_original(self):
        code=r'''
import os,signal,sys
from driver_reimplementation.scanner_capture_store import PrivateJournal,now
from test_scanner_usbmon import IDENTITY,ABI32,Harness
fd=os.open(sys.argv[1],os.O_RDONLY|os.O_DIRECTORY)
j=PrivateJournal(IDENTITY,ABI32,max_bytes=1048576,deadline_ms=now()+5000)
j.create(fd,'crash-fixture')
h=Harness(); h.pair(b'child-data'); h.finish()
j.append(h.capture.records[0]); j.checkpoint()
os.kill(os.getpid(),signal.SIGKILL)
'''
        p=subprocess.run([sys.executable,'-c',code,str(self.root)],capture_output=True,text=True,timeout=10)
        self.assertEqual(p.returncode,-9,p.stderr); folder=self.root/'crash-fixture'
        data=(folder/'events.part').read_bytes(); self.assertEqual(verify_bytes(data)['verified_frames'],2)
        self.assertFalse((folder/'seal.json').exists()); self.assertEqual((folder/'events.part').read_bytes(),data)
    def test_interrupted_target_event_invalidates_even_after_sequence_update(self):
        g=gate()
        with patch.object(g,'_target_event',side_effect=KeyboardInterrupt),self.assertRaises(KeyboardInterrupt):
            g.datagram(event(101,PATH),sender_port=0,truncated=False,receive_error=0)
        self.assertTrue(g.failed); self.assertEqual(g.sequence,101)
        with self.assertRaises(CaptureFault): g.confirm(IDENTITY,observed_ms=0,now_ms=0)
    def test_bad_clock_observation_invalidates_gate(self):
        g=gate(); g.confirm(IDENTITY,observed_ms=0,now_ms=0)
        with self.assertRaises(ValueError): g.confirm(IDENTITY,observed_ms=0,now_ms=-1)
        self.assertTrue(g.failed)
    def test_target_event_before_final_seal_cannot_be_ignored(self):
        h,g,clock,a,w=self.adapter(); j,p=self.journal(); pipeline=CapturePipeline(a,j)
        pipeline.process(self.good_batch(),witness=w)
        with self.assertRaises(CaptureFault): g.datagram(event(101,PATH),sender_port=0,truncated=False,receive_error=0)
        with self.assertRaises(CaptureFault): pipeline.finish(identity=IDENTITY,at_ms=1,final_stats=Stats(0,0),witness=w)
        self.assertFalse((p/'seal.json').exists())
    def test_checkpoint_elapsed_time_cannot_acknowledge_batch(self):
        h,g,clock,a,w=self.adapter(); j,p=self.journal(); pipeline=CapturePipeline(a,j); b=self.good_batch(); real=os.fsync
        def late(fd): real(fd); clock[0]=11
        with patch('os.fsync',late),self.assertRaises(CaptureFault): pipeline.process(b,witness=w)
        self.assertIs(a.pending,b); self.assertFalse((p/'seal.json').exists())
    def test_seal_return_lost_preserves_byte_facts_but_not_runtime_success(self):
        j,p=self.journal(); c=self.records()
        with patch.object(j,'status',side_effect=KeyboardInterrupt),self.assertRaises(KeyboardInterrupt): self.seal(j,c)
        self.assertTrue(j.status()['failed']); self.assertTrue(verify_bytes(*self.read(p))['file_consistent'])
        with self.assertRaises(StoreFault): j.seal(c.summary())
    def test_inspection_detects_observed_concurrent_metadata_change(self):
        j,p=self.journal(); self.seal(j,self.records()); j.close(); real=os.pread
        fd=os.open(p,os.O_RDONLY|os.O_DIRECTORY)
        def changed(*args):
            data=real(*args); s=(p/'events.part').stat(); os.utime(p/'events.part',ns=(s.st_atime_ns,s.st_mtime_ns+1000000)); return data
        try:
            with patch('os.pread',changed),self.assertRaises(StoreFault): inspect_directory(fd)
        finally: os.close(fd)
    def test_inspector_rejects_duplicate_and_nonfinite_json(self):
        from driver_reimplementation.scanner_capture_store import strict_json
        for raw in (b'{"x":1,"x":2}',b'{"x":NaN}',b'{"x":1e9999}'):
            with self.assertRaises(ValueError): strict_json(raw)
    def test_lost_open_return_requires_process_scope_cleanup(self):
        code=r'''
import os,sys
from unittest.mock import patch
from driver_reimplementation.scanner_capture_store import *
from test_scanner_usbmon import IDENTITY,ABI32
parent=os.open(sys.argv[1],os.O_RDONLY|os.O_DIRECTORY)
j=PrivateJournal(IDENTITY,ABI32,max_bytes=16384,deadline_ms=now()+5000)
real=os.open; lost=[]
def interrupted(*a,**k):
    lost.append(real(*a,**k)); raise KeyboardInterrupt()
with patch('os.open',interrupted):
    try: j.create(parent,'open-fixture')
    except KeyboardInterrupt: pass
    else: raise AssertionError()
assert j.status()['descriptor_acquisition_uncertain']
try: j.close()
except StoreFault: pass
else: raise AssertionError('unreturned fd incorrectly declared closed')
os.fstat(lost[0]); assert not j.status()['closed']
print('lost open retained as UNKNOWN; child exit owns final fd cleanup')
'''
        p=subprocess.run([sys.executable,'-c',code,str(self.root)],capture_output=True,text=True,timeout=10)
        self.assertEqual(p.returncode,0,p.stdout+p.stderr)
    def test_noncanonical_path_and_unknown_action_refused(self):
        for p,action in ((PATH+'/.','change'),(PATH.replace('/usb1/','/usb1//'),'change'),('/devices/other','future-action')):
            g=gate()
            with self.assertRaises(CaptureFault): g.datagram(event(101,p,action),sender_port=0,truncated=False,receive_error=0)
    def test_uevent_loss_signal_does_not_refresh_identity(self):
        g=gate(); w=g.confirm(IDENTITY,observed_ms=0,now_ms=0)
        with self.assertRaises(CaptureFault): g.lost()
        with self.assertRaises(CaptureFault): g.check(w,0)
    def test_unknown_close_is_never_retried_after_fd_reuse(self):
        code=r'''
import os,sys
from unittest.mock import patch
from driver_reimplementation.scanner_capture_store import *
from test_scanner_usbmon import IDENTITY,ABI32
parent=os.open(sys.argv[1],os.O_RDONLY|os.O_DIRECTORY)
j=PrivateJournal(IDENTITY,ABI32,max_bytes=16384,deadline_ms=now()+5000); j.create(parent,'close-fixture')
real=os.close; reused=[]
def lost(fd):
    real(fd); reused.append(os.open(sys.argv[1]+'/unrelated',os.O_WRONLY|os.O_CREAT,0o600)); raise KeyboardInterrupt()
with patch('os.close',lost):
    try: j.close()
    except KeyboardInterrupt: pass
    else: raise AssertionError()
try: j.close()
except StoreFault: pass
else: raise AssertionError('uncertain close repeated')
os.fstat(reused[0]); assert j.status()['uncertain_closes']==1
print('unknown close retained; reused fd untouched; child exit cleans descriptors')
'''
        p=subprocess.run([sys.executable,'-c',code,str(self.root)],capture_output=True,text=True,timeout=10)
        self.assertEqual(p.returncode,0,p.stdout+p.stderr)


if __name__=='__main__': unittest.main()
