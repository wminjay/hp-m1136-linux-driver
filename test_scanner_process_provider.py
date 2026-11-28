"""Real exec/pipe/child-only anonymous mmap, exclusively synthetic source data."""
import errno
import os
from pathlib import Path
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from driver_reimplementation import scanner_process_worker as worker
from driver_reimplementation.scanner_process_provider import ProcessSimulationProvider,ProcessFault,retained_processes,now
from driver_reimplementation.scanner_usbmon_reader import InjectedReader
from driver_reimplementation.scanner_usbmon import SelectiveCapture,Stats,CaptureFault
from driver_reimplementation.scanner_capture_boundary import IdentityGate
from driver_reimplementation.scanner_capture_store import PrivateJournal,verify_bytes,retained_journals
from test_scanner_usbmon import IDENTITY,ABI32,LIMITS

WORKER=Path(worker.__file__).resolve()


def launch(profile='normal',call_ms=300,buffered=False):
    # Test fixture launcher, not a production launch/permission/identity API.
    process=subprocess.Popen([sys.executable,'-I',str(WORKER),profile],stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=-1 if buffered else 0)
    proxy=ProcessSimulationProvider(process,IDENTITY,ABI32,deadline_ms=now()+10000,call_ms=call_ms)
    return proxy,process


def cleanup(proxy):
    if not proxy.facts['stop_attempted']: proxy.request_stop()
    for _ in range(100):
        if proxy.observe_exit(): break
        time.sleep(.005)
    else: raise AssertionError('Fixture child not reaped; no forced kill')
    if proxy.facts['pending'] is not None:
        try: proxy.collect_late(deadline_ms=now()+1000)
        except (ProcessFault,ValueError): pass
    proxy.dispose()


class ProcessProviderTests(unittest.TestCase):
    def tearDown(self):
        for proxy in retained_processes(): cleanup(proxy)
        for journal in retained_journals(): journal.close()
        self.assertEqual(retained_processes(),())
    def make(self,profile='normal'):
        p,process=launch(profile); p.ready(); return p,process
    def pipeline(self,proxy):
        start=now(); capture=SelectiveCapture(IDENTITY,ABI32,LIMITS,started_ms=start,initial_stats=Stats(0,0))
        gate=IdentityGate(IDENTITY,devpath='/devices/platform/usb1/1-1.3',initial_sequence=100,max_age_ms=30000)
        witness=gate.confirm(IDENTITY,observed_ms=start,now_ms=start)
        temp=tempfile.TemporaryDirectory(prefix='m1136-process-evidence-'); self.addCleanup(temp.cleanup)
        directory=Path(temp.name); fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY)
        journal=PrivateJournal(IDENTITY,ABI32,max_bytes=1048576,deadline_ms=start+10000)
        try: journal.create(fd,'journal')
        finally: os.close(fd)
        reader=InjectedReader(proxy,capture,gate,journal,ring_size=8192,clock=now,deadline_ms=start+10000,max_batches=4)
        return reader,journal,witness,directory/'journal'
    def test_full_worker_reader_private_file_and_original_bytes(self):
        p,process=self.make(); reader,j,w,path=self.pipeline(p)
        ticket=reader.fetch(witness=w,maximum=16); self.assertEqual(reader.persist(ticket,witness=w),2)
        self.assertEqual(reader.flush(ticket,witness=w),3); reader.finish(witness=w,final_stats=Stats(0,0)); j.close()
        result=verify_bytes((path/'events.part').read_bytes(),(path/'seal.json').read_bytes())
        self.assertTrue(result['file_consistent']); self.assertFalse(result['capture_complete'])
        import base64
        self.assertNotIn(base64.b64encode(b'FOREIGN-SYNTHETIC-NETWORK'),(path/'events.part').read_bytes())
        cleanup(p); self.assertEqual(process.returncode,0)
    def test_fragmented_ipc_no_padding_or_reassembly_guess(self):
        p,_=self.make('fragmented'); self.assertEqual(p.fetch(16,nflush=0).offsets,(0,128,192))
        self.assertEqual(p.read_span(256,3),b'abc'); self.assertEqual(p.flush(3),3)
    def test_foreign_payload_refused_even_directly_requested(self):
        p,_=self.make(); p.fetch(16,nflush=0)
        with self.assertRaises(ProcessFault): p.read_span(64,10)
        self.assertEqual(p.last_reply.status,-13); self.assertEqual(p.last_reply.data,b'')
    def test_no_source_mapping_in_parent(self):
        with patch.object(worker.mmap,'mmap',side_effect=AssertionError('parent mapped source')):
            p,_=self.make(); p.fetch(16,nflush=0); self.assertEqual(p.read_span(256,3),b'abc')
    def test_fetch_flush_combination_refused_before_ipc(self):
        p,_=self.make()
        with patch('os.write') as write,self.assertRaises(ProcessFault): p.fetch(16,nflush=1)
        write.assert_not_called()
    def test_short_flush_preserves_count_and_stops(self):
        p,_=self.make('short-flush'); reader,j,w,_=self.pipeline(p)
        ticket=reader.fetch(witness=w,maximum=16); reader.persist(ticket,witness=w)
        with self.assertRaises(CaptureFault): reader.flush(ticket,witness=w)
        self.assertEqual(reader.facts['confirmed_removed_count'],2); self.assertTrue(p.facts['failed'])
        with self.assertRaises(ProcessFault): p.flush(1)
    def test_lost_flush_reply_is_unknown_not_zero(self):
        p,_=self.make('drop-flush'); reader,j,w,_=self.pipeline(p)
        ticket=reader.fetch(witness=w,maximum=16); reader.persist(ticket,witness=w)
        with self.assertRaises(ProcessFault): reader.flush(ticket,witness=w)
        self.assertIsNone(reader.facts['confirmed_removed_count']); self.assertTrue(reader.facts['provider_boundary_unknown'])
    def test_deadline_leaves_child_and_pending_retained(self):
        p,_=self.make('hold-fetch')
        with self.assertRaises(ProcessFault): p.fetch(16,nflush=0)
        self.assertFalse(p.observe_exit()); self.assertIsNotNone(p.facts['pending']); self.assertIn(p,retained_processes())
    def test_late_reply_is_diagnostic_not_reader_recovery(self):
        p,_=self.make('hold-flush'); reader,j,w,_=self.pipeline(p)
        ticket=reader.fetch(witness=w,maximum=16); reader.persist(ticket,witness=w)
        with self.assertRaises(ProcessFault): reader.flush(ticket,witness=w)
        p.release_for_test(deadline_ms=now()+1000); late=p.collect_late(deadline_ms=now()+1000)
        self.assertEqual(struct.unpack('>I',late.data),(3,)); self.assertTrue(reader.facts['failed'])
        self.assertIsNone(reader.facts['confirmed_removed_count'])
        with self.assertRaises(CaptureFault): reader.fetch(witness=w,maximum=1)
    def test_gate_control_does_not_change_original_request_count(self):
        p,_=self.make('hold-fetch')
        with self.assertRaises(ProcessFault): p.fetch(16,nflush=0)
        count=p.facts['request_bytes_confirmed_lower_bound']; p.release_for_test(deadline_ms=now()+1000)
        self.assertEqual(p.facts['request_bytes_confirmed_lower_bound'],count)
        p.collect_late(deadline_ms=now()+1000)
    def test_request_stop_is_not_reap_receipt(self):
        p,_=self.make(); p.request_stop()
        self.assertFalse(p.facts['child_reaped'])
        with self.assertRaises(ProcessFault): p.dispose()
    def test_output_eof_does_not_prove_process_exit(self):
        p,_=self.make('eof-alive')
        with self.assertRaises(ProcessFault): p.fetch(16,nflush=0)
        self.assertFalse(p.observe_exit()); self.assertFalse(p.facts['child_reaped'])
    def test_wrong_sequence_op_status_and_vector_poison(self):
        for profile in ('bad-sequence','bad-op','negative','bad-vector'):
            with self.subTest(profile=profile):
                p,_=self.make(profile)
                with self.assertRaises(ProcessFault): p.fetch(16,nflush=0)
                with self.assertRaises(ProcessFault): p.fetch(16,nflush=0)
                cleanup(p)
    def test_oversized_frame_rejected_before_body_read(self):
        p,_=self.make('oversize')
        with self.assertRaises(ValueError): p.fetch(16,nflush=0)
        self.assertEqual(len(p.diagnostic_prefix),worker.WIRE.size)
    def test_partial_reply_preserved_without_zero_padding(self):
        for profile,n in (('short-header',9),('short-body',worker.WIRE.size+1)):
            p,_=self.make(profile)
            with self.assertRaises(ProcessFault): p.fetch(16,nflush=0)
            self.assertEqual(len(p.diagnostic_prefix),n); cleanup(p)
    def test_preexisting_reply_blocks_next_request(self):
        p,_=self.make('extra'); p.fetch(16,nflush=0); time.sleep(.03)
        with patch('os.write') as write,self.assertRaises(ProcessFault): p.read_span(128,64)
        write.assert_not_called()
    def test_positive_short_ipc_write_sends_exact_suffix(self):
        p,_=self.make(); real=os.write
        with patch('os.write',side_effect=lambda fd,b: real(fd,b[:3])):
            self.assertEqual(p.fetch(16,nflush=0).offsets,(0,128,192))
    def test_lost_write_return_never_replays_request(self):
        p,_=self.make(); real=os.write
        def lost(fd,b): real(fd,b); raise KeyboardInterrupt()
        with patch('os.write',side_effect=lost),self.assertRaises(KeyboardInterrupt): p.fetch(16,nflush=0)
        self.assertTrue(p.facts['write_outcome_unknown'])
        with self.assertRaises(ProcessFault): p.fetch(16,nflush=0)
        late=p.collect_late(deadline_ms=now()+1000); self.assertEqual(late.sequence,1)
    def test_storage_error_leaves_source_batch_unflushed(self):
        p,_=self.make(); reader,j,w,_=self.pipeline(p); ticket=reader.fetch(witness=w,maximum=16)
        import stat
        real=os.write
        def full(fd,data):
            if stat.S_ISREG(os.fstat(fd).st_mode): raise OSError(errno.ENOSPC,'synthetic evidence disk full')
            return real(fd,data)
        with patch('os.write',side_effect=full),self.assertRaises(OSError): reader.persist(ticket,witness=w)
        self.assertFalse(reader.facts['flush_attempted']); self.assertIs(reader.pending,ticket)
    def test_exit_by_signal_is_not_clean_worker_success(self):
        p,process=self.make(); os.kill(process.pid,signal.SIGKILL)
        for _ in range(100):
            if p.observe_exit(): break
            time.sleep(.005)
        self.assertEqual(process.returncode,-signal.SIGKILL); p.dispose()
    def test_wrong_thread_cannot_read_or_stop(self):
        p,_=self.make(); errors=[]
        def foreign():
            try: p.request_stop()
            except ProcessFault: errors.append(True)
        t=threading.Thread(target=foreign); t.start(); t.join(); self.assertEqual(errors,[True]); self.assertFalse(p.facts['stop_attempted'])
    def test_facts_are_not_mutable_internal_state(self):
        p,_=self.make(); facts=p.facts; facts['failed']=True; self.assertFalse(p.facts['failed'])
    def test_repeat_dispose_completes_interrupted_registry_removal(self):
        from driver_reimplementation import scanner_process_provider as module
        p,_=self.make(); p.request_stop()
        for _ in range(100):
            if p.observe_exit(): break
            time.sleep(.005)
        else: self.fail('No exit receipt')
        original=module._LIVE
        class PopFault:
            first=True
            def pop(self,*args):
                value=original.pop(*args)
                if self.first: self.first=False; raise KeyboardInterrupt()
                return value
        with patch.object(module,'_LIVE',PopFault()),patch.object(p,'_close',wraps=p._close) as close:
            with self.assertRaises(KeyboardInterrupt): p.dispose()
            self.assertTrue(p.facts['closed']); count=close.call_count
            p.dispose(); self.assertEqual(close.call_count,count)
        self.assertNotIn(p,retained_processes())
    def test_real_sigint_isolated_driver_process(self):
        code='''
import os,signal,threading,time
from test_scanner_process_provider import launch,cleanup
p,process=launch('hold-fetch',call_ms=2000); p.ready()
def interrupt():
 time.sleep(.08); os.kill(os.getpid(),signal.SIGINT)
t=threading.Thread(target=interrupt); t.start()
try: p.fetch(16,nflush=0)
except KeyboardInterrupt: pass
else: raise AssertionError('signal did not interrupt')
t.join(); assert p.facts['failed'] and p.facts['pending']; cleanup(p)
assert process.returncode==0
print('SIGINT retained pending; explicit EOF/reap/close completed')
'''
        r=subprocess.run([sys.executable,'-c',code],capture_output=True,text=True,timeout=10)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
    def test_gate_does_not_erase_unknown_original_write(self):
        p,_=self.make('hold-fetch'); real=os.write
        def lost(fd,b): real(fd,b); raise KeyboardInterrupt()
        with patch('os.write',side_effect=lost),self.assertRaises(KeyboardInterrupt): p.fetch(16,nflush=0)
        p.release_for_test(deadline_ms=now()+1000)
        self.assertTrue(p.facts['write_outcome_unknown']); self.assertEqual(p.facts['request_bytes_confirmed_lower_bound'],0)
        self.assertEqual(p.facts['control_bytes_confirmed_lower_bound'],worker.WIRE.size)
        p.collect_late(deadline_ms=now()+1000)
    def test_buffered_pipes_refused(self):
        process=subprocess.Popen([sys.executable,'-I',str(WORKER),'normal'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        try:
            with self.assertRaises(ValueError): ProcessSimulationProvider(process,IDENTITY,ABI32,deadline_ms=now()+1000,call_ms=100)
        finally:
            process.stdin.close(); pid,status=os.waitpid(process.pid,0); process.returncode=os.waitstatus_to_exitcode(status); process.stdout.close()
    def test_gate_single_attempt(self):
        p,_=self.make('hold-fetch')
        with self.assertRaises(ProcessFault): p.fetch(16,nflush=0)
        p.release_for_test(deadline_ms=now()+1000)
        with self.assertRaises(ProcessFault): p.release_for_test(deadline_ms=now()+2000)
        p.collect_late(deadline_ms=now()+1000)
    def test_live_worker_cannot_be_disposed_by_gc_or_deadline(self):
        import gc
        p,_=self.make(); identity=id(p); del p; gc.collect()
        p=next(x for x in retained_processes() if id(x)==identity)
        self.assertFalse(p.observe_exit())
        with self.assertRaises(ProcessFault): p.dispose()
    def test_lost_wait_return_is_not_retried(self):
        code='''
import os,time
from unittest.mock import patch
from test_scanner_process_provider import launch
from driver_reimplementation.scanner_process_provider import ProcessFault
p,process=launch(); p.ready(); p.request_stop(); real=os.waitpid; observed=[]
def lost(pid,flags):
 result=real(pid,flags)
 if result[0]: observed.append(result); raise KeyboardInterrupt()
 return result
with patch('os.waitpid',side_effect=lost):
 for _ in range(100):
  try: p.observe_exit()
  except KeyboardInterrupt: break
  time.sleep(.005)
 else: raise AssertionError('no exit observed')
assert p.facts['wait_outcome_unknown'] and not p.facts['child_reaped']
try: p.observe_exit()
except ProcessFault: pass
else: raise AssertionError('wait was retried')
process.returncode=os.waitstatus_to_exitcode(observed[0][1]) # Test-only finalizer protection, not provider reconciliation.
print('lost wait quarantined')
'''
        r=subprocess.run([sys.executable,'-c',code],capture_output=True,text=True,timeout=10)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
    def test_lost_close_never_closes_reused_fd(self):
        code='''
import os,time
from unittest.mock import patch
from test_scanner_process_provider import launch
from driver_reimplementation.scanner_process_provider import ProcessFault
p,process=launch(); p.ready(); original=process.stdin.fileno(); real=process.stdin.close
def lost(): real(); raise KeyboardInterrupt()
with patch.object(process.stdin,'close',side_effect=lost):
 try: p.request_stop()
 except KeyboardInterrupt: pass
 else: raise AssertionError()
for _ in range(100):
 if p.observe_exit(): break
 time.sleep(.005)
else: raise AssertionError('worker not reaped')
a,b=os.pipe(); extra=False
if original not in (a,b): os.dup2(a,original); extra=True
try: p.dispose()
except ProcessFault: pass
else: raise AssertionError('unknown close repeated')
os.fstat(original)
if extra: os.close(original)
os.close(a); os.close(b)
print('unknown close kept; reused fd untouched; test process exit closes remaining handles')
'''
        r=subprocess.run([sys.executable,'-c',code],capture_output=True,text=True,timeout=10)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
    def test_stolen_wait_receipt_is_quarantined_in_test_child(self):
        code='''
import os,time
from test_scanner_process_provider import launch
from driver_reimplementation.scanner_process_provider import ProcessFault,retained_processes
p,process=launch(); p.ready(); p.request_stop()
pid,status=os.waitpid(process.pid,0); assert pid==process.pid
try: p.observe_exit()
except ChildProcessError: pass
else: raise AssertionError('ECHILD invented receipt')
assert p.facts['wait_outcome_unknown'] and not p.facts['child_reaped']
try: p.dispose()
except ProcessFault: pass
else: raise AssertionError('unknown owner disposed')
process.returncode=os.waitstatus_to_exitcode(status) # TEST ONLY: keep Popen finalizer from reaping; provider remains quarantined.
assert p in retained_processes()
print('missing receipt retained until test driver exit; owned worker was separately reaped')
'''
        r=subprocess.run([sys.executable,'-c',code],capture_output=True,text=True,timeout=10)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)


if __name__=='__main__': unittest.main()
