"""Injected source only; real PRIVATE regular files, no live Linux interfaces."""
import copy
import errno
import json
import os
from pathlib import Path
import struct
import tempfile
import threading
import unittest
from unittest.mock import patch
from driver_reimplementation.scanner_usbmon_ioctl import IoctlLayout
from driver_reimplementation.scanner_usbmon_reader import InjectedReader,FetchReply
from driver_reimplementation.scanner_usbmon import Stats,CaptureFault
from driver_reimplementation.scanner_capture_store import PrivateJournal,now,retained_journals,verify_bytes
from test_scanner_usbmon import Harness,header,IDENTITY,ABI32
from test_scanner_capture_io import gate,batch,event,PATH


class Provider:
    def __init__(self,items):
        b=batch(items); self.ring=b.ring+b'\0'*(8192-len(b.ring)); self.offsets=b.offsets
        self.calls=[]; self.rc=0; self.flush_result=None
    def fetch(self,maximum,*,nflush):
        self.calls.append(('fetch',maximum,nflush)); return FetchReply(self.rc,self.offsets[:maximum])
    def read_span(self,offset,n):
        self.calls.append(('read',offset,n)); return self.ring[offset:offset+n]
    def flush(self,count):
        self.calls.append(('flush',count)); return count if self.flush_result is None else self.flush_result


class ReaderTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='m1136-reader-fixture-'); self.root=Path(self.temp.name)
        self.fd=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY)
        self.j=PrivateJournal(IDENTITY,ABI32,max_bytes=1048576,deadline_ms=now()+5000); self.j.create(self.fd,'journal')
        self.h=Harness(); self.g=gate(); self.t=[0]; self.w=self.g.confirm(IDENTITY,observed_ms=0,now_ms=0)
        self.p=Provider([(header(),b''),(header('C',length=3,captured=3),b'abc')]); self.r=self.reader()
    def tearDown(self):
        for j in retained_journals(): j.close()
        os.close(self.fd); self.temp.cleanup() # ONLY synthetic temporary fixtures.
    def reader(self):
        return InjectedReader(self.p,self.h.capture,self.g,self.j,ring_size=8192,clock=lambda:self.t[0],deadline_ms=20,max_batches=4)
    def fetch(self,maximum=16): return self.r.fetch(witness=self.w,maximum=maximum)
    def persist(self,ticket): return self.r.persist(ticket,witness=self.w)
    def flush(self,ticket): return self.r.flush(ticket,witness=self.w)
    def data(self): return (self.root/'journal/events.part').read_bytes()
    def test_full_sparse_reader_to_real_private_file(self):
        ticket=self.fetch(); self.assertEqual(self.persist(ticket),2); self.assertEqual(self.flush(ticket),2)
        self.r.finish(witness=self.w,final_stats=Stats(0,0)); self.j.close()
        result=verify_bytes(self.data(),(self.root/'journal/seal.json').read_bytes())
        self.assertTrue(result['file_consistent']); self.assertFalse(result['capture_complete']); self.assertTrue(self.r.facts['finished'])
    def test_fetch_never_combines_flush(self):
        self.fetch(); self.assertEqual(self.p.calls[0],('fetch',16,0)); self.assertFalse(any(x[0]=='flush' for x in self.p.calls))
    def test_foreign_payload_not_copied_or_persisted(self):
        secret=b'FOREIGN-ETHERNET'; self.p=Provider([(header('C',address=8,length=len(secret),captured=len(secret)),secret),
            (header(),b''),(header('C',length=3,captured=3),b'abc')]); self.r=self.reader()
        ticket=self.fetch(); self.persist(ticket); self.flush(ticket)
        self.assertFalse(any(c[0]=='read' and c[1]==64 for c in self.p.calls))
        import base64
        self.assertNotIn(base64.b64encode(secret),self.data()); self.assertEqual(self.r.facts['confirmed_removed_count'],3)
    def test_filler_counts_towards_flush_not_payload(self):
        raw=bytearray(64); raw[8]=ord('@'); struct.pack_into('<I',raw,36,64)
        self.p=Provider([(bytes(raw),b'X'*64),(header(),b''),(header('C',length=3,captured=3),b'abc')]); self.r=self.reader()
        ticket=self.fetch(); self.assertEqual(self.persist(ticket),2); self.assertEqual(self.flush(ticket),3)
        self.assertNotIn(('read',64,64),self.p.calls)
    def test_headers_all_validated_before_payload(self):
        self.p.offsets=(0,1)
        with self.assertRaises(CaptureFault): self.fetch()
        self.assertTrue(all(c[0]!='read' or c[2]==64 for c in self.p.calls)); self.assertIsNotNone(self.r.pending)
    def test_wrong_offset_vector_gap_rejected(self):
        self.p.offsets=(0,128)
        with self.assertRaises(CaptureFault): self.fetch()
    def test_duplicate_offset_rejected(self):
        self.p.offsets=(0,0)
        with self.assertRaises(CaptureFault): self.fetch()
    def test_record_crosses_end_refused_not_wrapped(self):
        self.p.ring=self.p.ring[:-64]+header('C',length=128,captured=128); self.p.offsets=(8128,)
        with self.assertRaises(CaptureFault): self.fetch()
    def test_valid_wrap_keeps_vector_order(self):
        c=header('C',length=3,captured=3)+b'abc'+b'\0'*61
        self.p.ring=c+b'\0'*(8192-128-64)+header(); self.p.offsets=(8128,0)
        ticket=self.fetch(); self.assertEqual(self.persist(ticket),2); self.assertEqual(self.flush(ticket),2)
    def test_empty_fetch_not_eof(self):
        self.p.offsets=()
        with self.assertRaises(CaptureFault): self.fetch()
        self.assertTrue(self.r.facts['failed']); self.assertFalse(self.r.facts['finished'])
    def test_failed_fetch_partial_offsets_not_used(self):
        self.p.rc=-14
        with self.assertRaises(CaptureFault): self.fetch()
        self.assertEqual(len(self.p.calls),1)
    def test_short_header_stops_no_payload(self):
        with patch.object(self.p,'read_span',return_value=b'bad'),self.assertRaises(CaptureFault): self.fetch()
        self.assertFalse(any(c[0]=='flush' for c in self.p.calls))
    def test_short_payload_stops_before_file_append(self):
        ticket=self.fetch(); before=self.data(); real=self.p.read_span
        with patch.object(self.p,'read_span',side_effect=lambda o,n: b'a' if n==3 else real(o,n)),self.assertRaises(CaptureFault): self.persist(ticket)
        self.assertEqual(self.data(),before)
    def test_header_mutation_detected_before_persistence(self):
        ticket=self.fetch(); before=self.data(); raw=bytearray(self.p.ring); raw[0]^=1; self.p.ring=bytes(raw)
        with self.assertRaises(CaptureFault): self.persist(ticket)
        self.assertEqual(self.data(),before)
    def test_copy_identity_change_blocks_file_persistence(self):
        ticket=self.fetch(); before=self.data(); real=self.p.read_span
        def change(o,n):
            if n==3:
                try: self.g.datagram(event(101,PATH),sender_port=0,truncated=False,receive_error=0)
                except CaptureFault: pass
            return real(o,n)
        with patch.object(self.p,'read_span',side_effect=change),self.assertRaises(CaptureFault): self.persist(ticket)
        self.assertEqual(self.data(),before)
    def test_no_flush_before_persistence(self):
        ticket=self.fetch()
        with self.assertRaises(CaptureFault): self.flush(ticket)
        self.assertFalse(any(c[0]=='flush' for c in self.p.calls))
    def test_wrong_ticket_cannot_flush(self):
        ticket=self.fetch(); self.persist(ticket)
        with self.assertRaises(CaptureFault): self.flush(copy.copy(ticket))
        self.assertFalse(any(c[0]=='flush' for c in self.p.calls))
    def test_second_fetch_cannot_replace_held_batch(self):
        ticket=self.fetch()
        with self.assertRaises(CaptureFault): self.fetch()
        self.assertIs(self.r.pending,ticket); self.assertEqual(sum(c[0]=='fetch' for c in self.p.calls),1)
    def test_disk_full_no_flush_or_retry(self):
        ticket=self.fetch()
        with patch('os.write',side_effect=OSError(errno.ENOSPC,'synthetic')),self.assertRaises(OSError): self.persist(ticket)
        with self.assertRaises(CaptureFault): self.flush(ticket)
        self.assertFalse(any(c[0]=='flush' for c in self.p.calls)); self.assertIs(self.r.pending,ticket)
    def test_sync_error_no_flush(self):
        ticket=self.fetch()
        with patch('os.fsync',side_effect=OSError(errno.EIO,'synthetic')),self.assertRaises(OSError): self.persist(ticket)
        with self.assertRaises(CaptureFault): self.flush(ticket)
        self.assertFalse(any(c[0]=='flush' for c in self.p.calls))
    def test_checkpoint_expired_witness_no_flush(self):
        ticket=self.fetch(); real=os.fsync
        def late(fd): real(fd); self.t[0]=11
        with patch('os.fsync',side_effect=late),self.assertRaises(CaptureFault): self.persist(ticket)
        self.assertFalse(self.r.facts['checkpoint_ready'])
    def test_short_flush_preserves_count_no_retry(self):
        ticket=self.fetch(); self.persist(ticket); self.p.flush_result=1
        with self.assertRaises(CaptureFault): self.flush(ticket)
        self.assertEqual(self.r.facts['confirmed_removed_count'],1)
        with self.assertRaises(CaptureFault): self.flush(ticket)
        self.assertEqual(sum(c[0]=='flush' for c in self.p.calls),1)
    def test_zero_flush_is_not_success(self):
        ticket=self.fetch(); self.persist(ticket); self.p.flush_result=0
        with self.assertRaises(CaptureFault): self.flush(ticket)
        self.assertEqual(self.r.facts['confirmed_removed_count'],0); self.assertFalse(self.r.facts['batch_removal_confirmed'])
    def test_error_flush_count_unknown(self):
        ticket=self.fetch(); self.persist(ticket); self.p.flush_result=-14
        with self.assertRaises(CaptureFault): self.flush(ticket)
        self.assertIsNone(self.r.facts['confirmed_removed_count']); self.assertTrue(self.r.facts['flush_returned'])
    def test_invalid_boolean_flush_count_unknown(self):
        ticket=self.fetch(); self.persist(ticket); self.p.flush_result=True
        with self.assertRaises(CaptureFault): self.flush(ticket)
        self.assertIsNone(self.r.facts['confirmed_removed_count'])
    def test_late_successful_flush_retains_removal_not_stream_success(self):
        ticket=self.fetch(); self.persist(ticket); real=self.p.flush
        def late(n): result=real(n); self.t[0]=20; return result
        with patch.object(self.p,'flush',side_effect=late),self.assertRaises(CaptureFault): self.flush(ticket)
        self.assertTrue(self.r.facts['batch_removal_confirmed']); self.assertEqual(self.r.facts['confirmed_removed_count'],2)
        self.assertTrue(self.r.facts['failed']); self.assertIs(self.r.pending,ticket)
    def test_lost_flush_return_no_reissue_or_assumed_zero(self):
        ticket=self.fetch(); self.persist(ticket); real=self.p.flush
        def lost(n): real(n); raise KeyboardInterrupt()
        with patch.object(self.p,'flush',side_effect=lost),self.assertRaises(KeyboardInterrupt): self.flush(ticket)
        self.assertTrue(self.r.facts['provider_boundary_unknown']); self.assertIsNone(self.r.facts['confirmed_removed_count'])
        with self.assertRaises(CaptureFault): self.flush(ticket)
        self.assertEqual(sum(c[0]=='flush' for c in self.p.calls),1)
    def test_interrupted_fetch_retains_pending_unknown(self):
        with patch.object(self.p,'fetch',side_effect=KeyboardInterrupt),self.assertRaises(KeyboardInterrupt): self.fetch()
        self.assertTrue(self.r.facts['provider_boundary_unknown']); self.assertIsNotNone(self.r.pending)
    def test_split_batches_preserve_next_head(self):
        ticket=self.fetch(1); self.persist(ticket); self.flush(ticket)
        self.p.offsets=(64,); ticket=self.fetch(); self.persist(ticket); self.flush(ticket)
        self.r.finish(witness=self.w,final_stats=Stats(0,0)); self.assertTrue(self.r.facts['finished'])
    def test_stale_head_after_flush_rejected(self):
        ticket=self.fetch(); self.persist(ticket); self.flush(ticket)
        with self.assertRaises(CaptureFault): self.fetch()
    def test_finish_refuses_unflushed_batch(self):
        ticket=self.fetch(); self.persist(ticket)
        with self.assertRaises(CaptureFault): self.r.finish(witness=self.w,final_stats=Stats(0,0))
        self.assertFalse((self.root/'journal/seal.json').exists())
    def test_mutable_header_reread_refused(self):
        ticket=self.fetch(); real=self.p.read_span
        with patch.object(self.p,'read_span',side_effect=lambda o,n: bytearray(real(o,n)) if n==64 else real(o,n)),self.assertRaises(CaptureFault):
            self.persist(ticket)
    def test_finish_late_after_seal_not_logical_success(self):
        ticket=self.fetch(); self.persist(ticket); self.flush(ticket); real=self.j.seal
        def late(summary): result=real(summary); self.t[0]=20; return result
        with patch.object(self.j,'seal',side_effect=late),self.assertRaises(CaptureFault):
            self.r.finish(witness=self.w,final_stats=Stats(0,0))
        self.assertTrue(self.r.facts['file_seal_returned']); self.assertTrue(self.r.facts['failed'])
        self.assertTrue(verify_bytes(self.data(),(self.root/'journal/seal.json').read_bytes())['file_consistent'])
    def test_directory_checkpoint_failure_blocks_flush(self):
        import stat
        ticket=self.fetch(); real=os.fsync
        def failure(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode): raise OSError(errno.EIO,'synthetic naming directory sync failure')
            return real(fd)
        with patch('os.fsync',side_effect=failure),self.assertRaises(OSError): self.persist(ticket)
        self.assertFalse(self.r.facts['checkpoint_ready']); self.assertIs(self.r.pending,ticket)
        self.assertFalse(any(c[0]=='flush' for c in self.p.calls))
    def test_facts_are_copies(self):
        facts=self.r.facts; facts['failed']=True; self.assertFalse(self.r.facts['failed'])
    def test_foreign_thread_does_not_enter_provider(self):
        errors=[]
        def call():
            try: self.fetch()
            except CaptureFault: errors.append(True)
        t=threading.Thread(target=call); t.start(); t.join(); self.assertEqual(errors,[True]); self.assertEqual(self.p.calls,[])
    def test_reentrant_provider_call_refused(self):
        real=self.p.fetch
        def reentrant(*a,**k):
            with self.assertRaises(CaptureFault): self.fetch()
            return real(*a,**k)
        with patch.object(self.p,'fetch',side_effect=reentrant): self.fetch()
        self.assertEqual(len([c for c in self.p.calls if c[0]=='fetch']),1)


class IoctlTests(unittest.TestCase):
    def test_explicit_profile_not_host_inference(self):
        for bits,order,profile in ((True,'little','asm-generic-14bit'),(32,'native','asm-generic-14bit'),(64,'little','darwin')):
            with self.assertRaises(ValueError): IoctlLayout(bits,order,profile)
    def test_known_sizes_and_commands(self):
        for bits,size_get,size_fetch,getx,mfetch in ((32,12,12,0x400c920a,0xc00c9207),(64,24,16,0x4018920a,0xc0109207)):
            a=IoctlLayout(bits,'little','asm-generic-14bit')
            self.assertEqual((a.get.size,a.mfetch.size),(size_get,size_fetch)); self.assertEqual(a.commands['getx'],getx)
            self.assertEqual(a.commands['mfetch'],mfetch); self.assertEqual(a.commands['mflush'],0x9208)
    def test_endian_and_word_roundtrip(self):
        for bits in (32,64):
            for order in ('little','big'):
                a=IoctlLayout(bits,order,'asm-generic-14bit'); request=a.pack_fetch(0x1234,16)
                self.assertEqual(a.mfetch.unpack(request),(0x1234,16,0))
                self.assertEqual(a.unpack_fetch(a.mfetch.pack(0x1234,3,0),vector=0x1234,maximum=16),3)
                self.assertEqual(a.unpack_offsets(struct.pack(a.order+'II',0,64),2),(0,64))
    def test_pointer_overflow_and_null_rejected(self):
        a=IoctlLayout(32,'little','asm-generic-14bit')
        for p in (0,2**32,-1,True):
            with self.assertRaises(ValueError): a.pack_fetch(p,1)
    def test_malformed_fetch_reply_rejected(self):
        a=IoctlLayout(32,'little','asm-generic-14bit')
        for data in (b'',a.mfetch.pack(1,0,0),a.mfetch.pack(2,1,0),a.mfetch.pack(1,1,1),a.mfetch.pack(1,257,0)):
            with self.assertRaises(ValueError): a.unpack_fetch(data,vector=1,maximum=256)
    def test_getx_zero_capacity_codec_is_not_peek(self):
        a=IoctlLayout(32,'little','asm-generic-14bit'); self.assertEqual(a.get.unpack(a.pack_getx(1,0,0)),(1,0,0))
        with self.assertRaises(ValueError): a.pack_getx(1,0,1)
        with self.assertRaises(ValueError): a.pack_getx(1,1,0x10000001)
    def test_exact_vector_length_no_tail_or_padding(self):
        a=IoctlLayout(64,'little','asm-generic-14bit')
        for raw in (b'',b'\0'*7,b'\0'*9):
            with self.assertRaises(ValueError): a.unpack_offsets(raw,2)


if __name__=='__main__': unittest.main()
