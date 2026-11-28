"""Device-free C callback/ctypes/packet integration; no live libusb binding."""
import ctypes as C
from contextlib import contextmanager
import gc
import os
from pathlib import Path
import subprocess
import sys
import threading
import unittest
import weakref
from unittest.mock import patch
from driver_reimplementation.scanner_usb_sim import (
    load_library,Script,NativeTransfer,PacketLink,NativeError,retained_transfers,retained_links,
)
from driver_reimplementation.scanner_usb_packets import PacketFault,PacketReservoir
from driver_reimplementation.scanner_wire import Frame,WireHeader,MAGIC
from driver_reimplementation.scanner_transport import BoundedChannel,ClaimResult,ReadResult,CloseResult
from driver_reimplementation.scanner_transport_simulation import ManualClock

LIB=os.environ.get('M1136_USB_SIM_LIB')
if not LIB: raise RuntimeError('Explicit trusted M1136_USB_SIM_LIB required')


def frame(op,payload=b''): return Frame(WireHeader((MAGIC,op,0,0,0,len(payload),0,0)),payload)


@contextmanager
def interrupt(lib,name,after):
    original=lib.functions[name]; used=False
    def wrapped(*args):
        nonlocal used
        if used: return original(*args)
        used=True
        if not after: raise KeyboardInterrupt('before '+name)
        result=original(*args)
        raise KeyboardInterrupt('after '+name)
    lib.functions[name]=wrapped
    try: yield
    finally: lib.functions[name]=original


class AdapterTests(unittest.TestCase):
    def setUp(self): self.lib=load_library(LIB)
    def tearDown(self):
        # Explicit synthetic fixture recovery, NOT automatic runtime teardown.
        for call in retained_transfers():
            if call.id and not call.closed:
                try:
                    if not call.snapshot()[4]: call.ready_for_test(); call.pump(1000)
                except RuntimeError: pass
        for link in retained_links(): link.close()
        for call in retained_transfers(): call.close()
        self.assertEqual(self.lib.call('sb_registry_count'),0)
        self.assertEqual(retained_links(),()); self.assertEqual(retained_transfers(),())

    def call(self,script=Script(b'abc'),read=True,n=32,data=None):
        c=NativeTransfer(self.lib,read,n,512,script,data); c.allocate(); return c
    def link(self): return PacketLink(self.lib,512)
    def completed(self,script=Script(b'abc')):
        c=self.call(script); c.submit(1000); c.pump(1000); return c

    def test_native_packet_roundtrip(self):
        b=self.link(); raw=bytes(range(164)); c=b.begin_read(32,Script(raw),1000); r=b.poll()
        self.assertTrue(r.ok); self.assertEqual(r.data,raw[:32]); self.assertEqual(r.count,164)
        self.assertEqual(b.take(132),raw[32:]); self.assertEqual(r.evidence.words[18],1)
        self.assertTrue(c.forgotten); self.assertEqual(self.lib.call('sb_registry_count'),0)

    def test_no_padding_on_write(self):
        b=self.link(); b.begin_write(b'abc',Script(),1000); r=b.poll()
        self.assertTrue(r.ok); self.assertEqual(r.count,3); self.assertEqual(r.evidence.diagnostic,b'abc')

    def test_short_write_stops_without_replay(self):
        b=self.link(); b.begin_write(b'abc',Script(actual=2),1000); r=b.poll()
        self.assertFalse(r.ok); self.assertEqual(r.count,2)
        with self.assertRaises(RuntimeError): b.begin_write(b'c',Script(),1000)
        self.assertEqual(len(b.history),1)

    def test_zero_read_not_eof(self):
        b=self.link(); b.begin_read(32,Script(),1000); r=b.poll()
        self.assertTrue(r.ok); self.assertEqual(r.data,b''); b.begin_read(32,Script(b'x'),1000); self.assertEqual(b.poll().data,b'x')

    def test_overflow_count_in_range_not_trusted(self):
        b=self.link(); b.begin_read(32,Script(b'xyz',status=6,actual=3),1000); r=b.poll()
        self.assertFalse(r.ok); self.assertIsNone(r.count); self.assertEqual(r.data,b'')
        self.assertEqual(r.evidence.words[8],3); self.assertEqual(r.evidence.diagnostic[:3],b'xyz')

    def test_unknown_count_not_zero(self):
        b=self.link(); b.begin_write(b'abc',Script(actual=-1),1000); r=b.poll()
        self.assertFalse(r.ok); self.assertIsNone(r.count); self.assertEqual(r.evidence.words[8],-1)

    def test_error_preserves_valid_prefix_and_spill(self):
        b=self.link(); b.begin_read(32,Script(b'x'*40,status=2),1000); r=b.poll()
        self.assertFalse(r.ok); self.assertEqual(r.data,b'x'*32); self.assertEqual(b.reservoir.retained_spill,b'x'*8)
        with self.assertRaises(RuntimeError): b.take(8)

    def test_pending_not_freeable(self):
        c=self.call(Script(b'abc',hold=True)); c.submit(1000); c.pump(1000)
        self.assertIsNone(c.collect())
        with self.assertRaises(RuntimeError): c.close()
        self.assertEqual(self.lib.call('sb_registry_count'),1)
        c.ready_for_test(); c.pump(1000); self.assertEqual(c.collect().diagnostic[:3],b'abc'); c.close()

    def test_cancel_does_not_complete(self):
        b=self.link(); c=b.begin_read(32,Script(b'abc',hold=True,status=3),1000)
        self.assertIsNone(b.poll()); self.assertEqual(b.cancel(1000),0)
        self.assertIsNone(b.reap(1000)); self.assertFalse(c.snapshot()[4]); self.assertTrue(b.failed)
        c.ready_for_test(); r=b.reap(1000); self.assertFalse(r.ok); self.assertEqual(r.count,3)

    def test_cancel_not_found_still_needs_callback(self):
        b=self.link(); c=b.begin_write(b'abc',Script(hold=True,cancel_rc=-5),1000)
        self.assertEqual(b.cancel(1000),6); self.assertFalse(c.snapshot()[4]); c.ready_for_test(); r=b.reap(1000)
        self.assertFalse(r.ok); self.assertEqual(r.evidence.words[12],-5); self.assertEqual(r.count,3)

    def test_duplicate_cancel_blocked_before_native(self):
        b=self.link(); c=b.begin_read(32,Script(b'x',hold=True),1000); b.cancel(1000)
        with self.assertRaises(RuntimeError): b.cancel(1000)
        self.assertEqual(c.snapshot()[19],1)

    def test_known_submit_failure(self):
        b=self.link(); b.begin_read(32,Script(b'x',submit_rc=-4),1000); r=b.reap(1000)
        self.assertFalse(r.ok); self.assertEqual(r.count,0); self.assertTrue(r.evidence.words[2]); self.assertFalse(r.evidence.words[3])

    def test_busy_submit_not_zero(self):
        b=self.link(); c=b.begin_read(32,Script(b'x',submit_rc=-6,hold=True),1000)
        self.assertFalse(c.snapshot()[5]); self.assertIsNone(b.reap(1000)); c.ready_for_test(); r=b.reap(1000)
        self.assertEqual(r.count,1); self.assertFalse(r.ok)

    def test_event_error_even_with_completion_is_failure(self):
        b=self.link(); b.begin_read(32,Script(b'x',event_rc=-1),1000); r=b.poll()
        self.assertFalse(r.ok); self.assertEqual(r.data,b'x'); self.assertEqual(r.evidence.words[12],-1)

    def test_pending_event_error_stops_normal_polling(self):
        b=self.link(); c=b.begin_read(32,Script(b'x',event_rc=-1,hold=True),1000)
        self.assertIsNone(b.poll()); self.assertTrue(b.failed)
        with self.assertRaises(RuntimeError): b.poll()
        self.assertEqual(c.snapshot()[18],1)

    def test_preexisting_ack_refuses_write(self):
        b=self.link(); b.begin_read(32,Script(frame(0).to_wire()+frame(7).to_wire()),1000); b.poll()
        with self.assertRaises(PacketFault): b.begin_write(b'next',Script(),1000)
        self.assertTrue(b.failed); self.assertEqual(len(b.reservoir.retained_spill),32); self.assertEqual(self.lib.call('sb_registry_count'),0)

    def test_single_attempt_submit(self):
        c=self.call(); c.submit(1000)
        with self.assertRaises(RuntimeError): c.submit(1000)
        self.assertEqual(c.snapshot()[0],1)

    def test_copy_before_close_and_idempotent_metadata(self):
        c=self.completed(); ev=c.collect(); c.close(); c.close()
        self.assertIs(c.evidence,ev); self.assertEqual(ev.diagnostic[:3],b'abc'); self.assertTrue(c.forgotten)

    def test_native_boundary_interruptions(self):
        for name in ('sb_create','sb_submit','sb_pump','sb_copy','sb_close','sb_forget'):
            for after in (False,True):
                with self.subTest(name=name,after=after):
                    b=self.link()
                    if name not in ('sb_create','sb_submit'): b.begin_read(32,Script(b'abc'),1000)
                    with interrupt(self.lib,name,after),self.assertRaises(KeyboardInterrupt):
                        if name in ('sb_create','sb_submit'): b.begin_read(32,Script(b'abc'),1000)
                        else: b.poll()
                    self.assertTrue(b.failed)
                    r=b.reap(1000); self.assertFalse(r.ok); b.close()
                    self.assertEqual(self.lib.call('sb_registry_count'),0)

    def test_packet_accept_interruption_not_applied_twice(self):
        b=self.link(); b.begin_read(32,Script(b'x'*40),1000); original=b.reservoir.accept
        def fail_after(*args): original(*args); raise KeyboardInterrupt('after accept')
        with patch.object(b.reservoir,'accept',fail_after),self.assertRaises(KeyboardInterrupt): b.poll()
        r=b.reap(1000); self.assertFalse(r.ok); self.assertEqual(r.data,b'x'*32)
        self.assertEqual(b.reservoir.retained_spill,b'x'*8); self.assertEqual(len(b.history),1)

    def test_gc_retains_pending_native_and_stream(self):
        b=self.link(); c=b.begin_read(32,Script(b'x',hold=True),1000); br=weakref.ref(b); cr=weakref.ref(c)
        del b,c; gc.collect(); self.assertIsNotNone(br()); self.assertIn(cr(),retained_transfers())
        cr().ready_for_test(); r=br().reap(1000); self.assertFalse(r.ok); br().close()

    def test_python_thread_object_affinity(self):
        c=self.call(); errors=[]
        def foreign():
            try: c.snapshot()
            except RuntimeError as e: errors.append(str(e))
        t=threading.Thread(target=foreign); t.start(); t.join(); self.assertEqual(len(errors),1)

    def test_native_affinity_cannot_be_bypassed_by_raw_call(self):
        c=self.call(); result=[]
        def foreign(): result.append(self.lib.call('sb_close',c.id))
        t=threading.Thread(target=foreign); t.start(); t.join(); self.assertEqual(result,[2])

    def test_reentry_refused(self):
        c=self.call(); original=self.lib.functions['sb_submit']; errors=[]
        def wrapper(*args):
            try: c.close()
            except RuntimeError as e: errors.append(str(e))
            return original(*args)
        with patch.dict(self.lib.functions,sb_submit=wrapper): c.submit(1000)
        self.assertEqual(len(errors),1); self.assertFalse(c.closed)

    def test_observation_budget_retains_resource(self):
        b=self.link(); c=b.begin_read(32,Script(b'x',hold=True),1000)
        for _ in range(8): self.assertIsNone(b.poll())
        with self.assertRaises(RuntimeError): b.poll()
        self.assertTrue(b.failed); self.assertFalse(c.snapshot()[4])

    def test_recovery_budget_retains_resource(self):
        b=self.link(); c=b.begin_read(32,Script(b'x',hold=True),1000)
        for _ in range(8): self.assertIsNone(b.reap(1000))
        with self.assertRaises(RuntimeError): b.reap(1000)
        self.assertEqual(c.snapshot()[18],8); self.assertFalse(c.snapshot()[4])

    def test_shared_recovery_deadline_cannot_extend(self):
        b=self.link(); c=b.begin_read(32,Script(b'x',hold=True),1000)
        with patch('driver_reimplementation.scanner_usb_sim.now',return_value=100): self.assertIsNone(b.reap(5))
        with patch('driver_reimplementation.scanner_usb_sim.now',return_value=106),self.assertRaises(TimeoutError): b.reap(1000)
        self.assertEqual(b.pending.recovery_deadline,105); self.assertEqual(c.snapshot()[18],1)

    def test_expired_operation_no_native_pump(self):
        b=self.link(); c=b.begin_read(32,Script(b'x'),1000)
        with patch('driver_reimplementation.scanner_usb_sim.now',return_value=b.pending.deadline),self.assertRaises(TimeoutError): b.poll()
        self.assertEqual(c.snapshot()[18],0)

    def test_history_budget_no_eviction(self):
        b=self.link()
        for _ in range(16): b.begin_read(32,Script(b'x'),1000); self.assertTrue(b.poll().ok)
        with self.assertRaises(RuntimeError): b.begin_read(32,Script(b'x'),1000)
        self.assertEqual(len(b.history),16); self.assertEqual(self.lib.call('sb_registry_count'),0)

    def test_invalid_settings_reject_before_allocation(self):
        for script in (Script(b'a',actual=2),Script(b'a'*513)):
            with self.assertRaises(ValueError): NativeTransfer(self.lib,True,32,512,script)
        with self.assertRaises(ValueError): Script(hold=1)
        with self.assertRaises(ValueError): Script(status=True)
        self.assertEqual(self.lib.call('sb_registry_count'),0)

    def test_no_automatic_library_loading_or_compilation(self):
        self.assertIs(load_library(LIB),self.lib)
        with self.assertRaises(FileNotFoundError): load_library('/does-not-exist-m1136-native-simulation')

    def test_close_does_not_implicitly_pump_or_cancel(self):
        b=self.link(); c=b.begin_read(32,Script(b'x',hold=True),1000)
        with self.assertRaises(RuntimeError): b.close()
        w=c.snapshot(); self.assertEqual(w[18],0); self.assertEqual(w[19],0); self.assertFalse(w[4])

    def test_real_sigint_during_ctypes_wait(self):
        code=r'''
import os,signal,threading,time
from driver_reimplementation.scanner_usb_sim import *
b=PacketLink(load_library(os.environ['M1136_USB_SIM_LIB']),512)
c=b.begin_read(32,Script(b'abc',hold=True,wait_ms=100),1000)
def send():
    time.sleep(.02); os.kill(os.getpid(),signal.SIGINT)
t=threading.Thread(target=send); t.start()
try:
    b.poll()
except KeyboardInterrupt:
    pass
else:
    raise AssertionError('No interrupt received in native wait')
t.join()
assert b.failed and c.id and not c.snapshot()[4]
c.ready_for_test(); r=b.reap(1000)
assert not r.ok and r.data==b'abc'
b.close(); assert not retained_transfers() and not retained_links()
print('actual SIGINT retained native slot and late bytes; no device')
'''
        p=subprocess.run([sys.executable,'-c',code],env=os.environ,capture_output=True,text=True,timeout=10)
        self.assertEqual(p.returncode,0,p.stdout+p.stderr); self.assertIn('actual SIGINT',p.stdout)

    def test_late_already_completed_native_transfer_not_success(self):
        b=self.link(); c=b.begin_read(32,Script(b'abc'),1000); c.pump(1000)
        with patch('driver_reimplementation.scanner_usb_sim.now',return_value=b.pending.deadline+1): r=b.poll()
        self.assertFalse(r.ok); self.assertEqual(r.data,b'abc'); self.assertTrue(b.failed)

    def test_unallocated_transfer_can_be_explicitly_closed(self):
        c=NativeTransfer(self.lib,True,32,512,Script(b'abc')); c.close()
        self.assertTrue(c.forgotten); self.assertIsNone(c.evidence.words); self.assertEqual(c.evidence.diagnostic,b'')
        with self.assertRaises(RuntimeError): c.allocate()

    def test_foreign_stream_stop_refused(self):
        b=self.link(); errors=[]
        def foreign():
            try: b.stop()
            except RuntimeError: errors.append(True)
        t=threading.Thread(target=foreign); t.start(); t.join()
        self.assertEqual(errors,[True]); self.assertFalse(b.failed)

    def test_two_frames_native_packet_to_existing_framer(self):
        a=frame(0); b=frame(7,b'x'*100); link=self.link(); script=Script(a.to_wire()+b.to_wire()); reads=[]
        class Backend:
            def claim(self,ms): return ClaimResult(self,True)
            def read(self,handle,n,ms):
                if link.reservoir.pending_bytes: return ReadResult(link.take(n))
                reads.append(n); link.begin_read(n,script,ms); r=link.poll(); return ReadResult(r.data,error=None if r.ok else 'native-error')
            def close(self,handle,ms): link.close(); return CloseResult(True)
        ch=BoundedChannel(Backend(),ManualClock()); ch.claim(1000)
        self.assertEqual(ch.read_frame(1000),a); self.assertEqual(ch.read_frame(1000),b)
        self.assertEqual(reads,[32]); self.assertEqual(link.history[0].evidence.words[15],512); ch.close(1000)


if __name__=='__main__': unittest.main()
