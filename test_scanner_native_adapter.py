"""Requires explicitly built OUR native memory library; no device/USB tests."""
import dataclasses
import gc
import os
import signal
import threading
import unittest
import weakref
from unittest.mock import patch
from driver_reimplementation.scanner_native_memory import (
    NativeMemoryBackend,NativeStep,NativeError,load_memory_library,retained_backends,monotonic_ms)
from driver_reimplementation.scanner_transport import BoundedChannel,TransportFault,Policy,Lease
from driver_reimplementation.scanner_completion import CallTicket,RecoveryError
from driver_reimplementation.scanner_bridge_demo import frame
from driver_reimplementation.scanner_native_demo import normal_demo,cancelled_write_demo,late_read_demo


def end(ms=5000): return monotonic_ms()+ms


class NativeAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path=os.environ.get('M1136_NATIVE_MEMORY_LIB')
        if not path: raise RuntimeError('Build own library, set M1136_NATIVE_MEMORY_LIB, or use tools/validate_native_adapter.py')
        cls.lib=load_memory_library(path)

    def tearDown(self):
        # Explicit TEST fixture teardown only; production has no automatic gate
        # release, hidden retry, destructor cleanup, or device recovery.
        for b in retained_backends():
            if b.library is not self.lib: continue
            if not b.closed and b._pending and not b._pending.retired:
                try: b.unblock_for_test(b.pending_ticket)
                except NativeError: pass # No native work was admitted.
                self.assertIsNotNone(b.reap_call(b.pending_ticket,5000).result)
            self.assertTrue(b.dispose().released)
        self.lib.wait_empty(); self.assertEqual(self.lib.registered_owners,0)

    def backend(self,**kw): return NativeMemoryBackend(self.lib,**kw)
    def channel(self,b,**kw):
        c=BoundedChannel(b,monotonic_ms,recovery=True,**kw); c.claim(end()); return c

    def held(self,kind='write',**options):
        b=self.backend(); c=self.channel(b)
        step=NativeStep(hold=True,**options); b.queue_step(kind,step)
        with self.assertRaises(TransportFault):
            if kind=='write': c.write_segments((b'abcdef',),end(20))
            else: c.read_frame(end(20))
        self.assertTrue(c.possibly_inflight)
        return b,c,c.pending_io

    def test_normal_bridge_rows(self):
        r=normal_demo(self.lib)
        self.assertEqual(r['commands'],[0,7,2,1]); self.assertEqual(r['pixel_hex'],['616263','646566'])
        self.assertEqual(r['source_hex'],b'abcXdefY'.hex()); self.assertEqual(r['phase'],'done')
        self.assertEqual(r['native_stats']['writes'],5); self.assertEqual(r['local_lease'],'none')

    def test_bridge_cancelled_write(self):
        r=cancelled_write_demo(self.lib)
        self.assertEqual(r['phase'],'failed'); self.assertEqual(r['scanner_ownership'],'possible')
        self.assertEqual(r['native_stats']['submissions'],1); self.assertEqual(r['final_count'],7)

    def test_bridge_late_read_not_replayed(self):
        r=late_read_demo(self.lib)
        self.assertEqual(r['late_bytes'],32); self.assertEqual(r['phase'],'failed')
        self.assertEqual(r['scanner_ownership'],'possible'); self.assertFalse(r['replayed_to_failed_session'])

    def test_write_two_segments(self):
        b=self.backend(); c=self.channel(b); r=c.write_segments((b'head',b'body'),end())
        self.assertEqual(r.confirmed_bytes,8); self.assertEqual(b.stats['writes'],2)
        c.close(end()); self.assertTrue(b.closed)

    def test_partial_write_no_suffix_or_second_segment(self):
        b=self.backend(); c=self.channel(b); b.queue_step('write',NativeStep(count=2))
        with self.assertRaises(TransportFault) as cm: c.write_segments((b'abcd',b'efgh'),end())
        self.assertEqual(cm.exception.receipt.confirmed_bytes,2); self.assertEqual(b.stats['submissions'],1)
        self.assertFalse(c.possibly_inflight); c.close(end())

    def test_full_write_with_error_is_not_success(self):
        b=self.backend(); c=self.channel(b); b.queue_step('write',NativeStep(status=9))
        with self.assertRaises(TransportFault) as cm: c.write_segments((b'abcd',),end())
        self.assertEqual(cm.exception.receipt.confirmed_bytes,4)
        self.assertEqual(cm.exception.backend_error,'native-status:9'); c.close(end())

    def test_zero_write_known_not_sent(self):
        b=self.backend(); c=self.channel(b); b.queue_step('write',NativeStep(count=0))
        with self.assertRaises(TransportFault) as cm: c.write_segments((b'abcd',),end())
        self.assertEqual(cm.exception.receipt.confirmed_bytes,0); self.assertEqual(b.history[-1].words[7],0)
        c.close(end())

    def test_frame_header_and_payload_not_read_ahead(self):
        first=frame(7,b'x'*100); second=frame(1)
        b=self.backend(incoming=first.to_wire()+second.to_wire()); c=self.channel(b)
        self.assertEqual(c.read_frame(end()),first); self.assertEqual(b.stats['reads'],2)
        self.assertEqual(c.read_frame(end()),second); c.close(end())

    def test_single_byte_native_fragmentation(self):
        expected=frame(7,b'data'); b=self.backend(); c=self.channel(b)
        for byte in expected.to_wire(): b.queue_step('read',NativeStep(data=bytes([byte])))
        self.assertEqual(c.read_frame(end()),expected)
        self.assertEqual(b.stats['reads'],len(expected.to_wire())); c.close(end())

    def test_complete_ack_with_native_error_preserves_lock_fact(self):
        from driver_reimplementation.scanner_bridge import ScanBridge,BridgeFault
        from driver_reimplementation.scanner_bridge_demo import SETTINGS
        from driver_reimplementation.scanner_session import Ownership,Phase
        b=self.backend(); bridge=ScanBridge(SETTINGS,b,monotonic_ms,recovery=True)
        bridge.begin(); bridge.send(bridge.intent,frame(0).header)
        b.queue_step('read',NativeStep(data=frame(0).to_wire(),status=9))
        with self.assertRaises(BridgeFault): bridge.poll()
        self.assertEqual(bridge.state.scanner_ownership,Ownership.HELD)
        self.assertEqual(bridge.state.phase,Phase.FAILED); bridge.close_local(end())
        self.assertEqual(bridge.state.scanner_ownership,Ownership.HELD)

    def test_protocol_cancel_does_not_request_host_cancel(self):
        from driver_reimplementation.scanner_bridge import ScanBridge
        from driver_reimplementation.scanner_bridge_demo import SETTINGS
        b=self.backend(); bridge=ScanBridge(SETTINGS,b,monotonic_ms,recovery=True)
        bridge.begin(); operations=[]
        def ack():
            intent=bridge.intent; operations.append(int(intent.operation))
            bridge.send(intent,frame(int(intent.operation),intent.payload).header)
            b.feed(frame(int(intent.operation)).to_wire()); bridge.poll()
        for _ in range(3): ack()
        bridge.cancel(); ack(); ack(); bridge.close_local(end())
        self.assertEqual(operations,[0,7,2,3,1]); self.assertEqual(b.stats['cancel_requests'],0)
        self.assertEqual(bridge.state.outcome.value,'cancelled')

    def test_explicit_zero_read_not_eof(self):
        b=self.backend(incoming=frame(0).to_wire()); b.queue_step('read',NativeStep(data=b''))
        c=self.channel(b); self.assertEqual(c.read_frame(end()),frame(0)); self.assertEqual(b.stats['reads'],2); c.close(end())

    def test_explicit_stream_eof(self):
        b=self.backend(); c=self.channel(b)
        with self.assertRaises(TransportFault): c.read_frame(end())
        self.assertFalse(c.possibly_inflight); c.close(end())

    def test_cancel_then_native_completion(self):
        b,c,t=self.held(count=3); budget=end()
        self.assertTrue(c.request_transfer_cancel(t,budget).accepted)
        r=c.reap_pending(t,budget); self.assertTrue(r.completed); self.assertEqual(r.final.count,3)
        self.assertEqual(r.final.error,'native-status:77'); self.assertFalse(c.usable)
        c.close(end()); self.assertEqual(b.stats['cancel_requests'],1)

    def test_cancel_ignored_cannot_close(self):
        b,c,t=self.held(honor_cancel=False); budget=end()
        c.request_transfer_cancel(t,budget)
        self.assertIsNone(b.reap_call(t,10).result)
        with self.assertRaises(RuntimeError): c.close(end())
        self.assertEqual(c.retained_write,b'abcdef')
        b.unblock_for_test(t); self.assertTrue(c.reap_pending(t,budget).completed); c.close(end())

    def test_read_partial_bytes_preserved_after_cancel(self):
        b,c,t=self.held('read',data=b'abc',count=3); budget=end()
        c.request_transfer_cancel(t,budget); r=c.reap_pending(t,budget)
        self.assertEqual(r.final.data,b'abc'); self.assertEqual(b.history[-1].data,b'abc'); c.close(end())

    def test_invalid_read_count_keeps_raw_evidence_not_uninitialized_bytes(self):
        b=self.backend(); c=self.channel(b); b.queue_step('read',NativeStep(data=b'abc',count=33))
        with self.assertRaises(TransportFault): c.read_frame(end())
        self.assertFalse(c.possibly_inflight); self.assertEqual(b.history[-1].data,b'')
        self.assertEqual(b.history[-1].words[7],33); self.assertIn('invalid',b._pending.final.error); c.close(end())

    def test_native_deadline_fact_not_hidden_by_outer_clock(self):
        b=self.backend(); c=self.channel(b); original=b._invoke
        def invoke(name,*args):
            code=original(name,*args)
            if name=='nb_observe' and code==0: args[-2][4]=1 # Synthetic native deadline fact.
            return code
        with patch.object(b,'_invoke',side_effect=invoke),self.assertRaises(TransportFault) as cm:
            c.write_segments((b'abc',),end())
        self.assertEqual(cm.exception.backend_error,'native-observation-deadline')
        self.assertEqual(cm.exception.receipt.confirmed_bytes,3); c.close(end())

    def test_native_error_survives_invalid_count(self):
        b=self.backend(); c=self.channel(b); b.queue_step('write',NativeStep(count=5,status=9))
        with self.assertRaises(TransportFault) as cm: c.write_segments((b'abcd',),end())
        self.assertIn('native-status:9',cm.exception.backend_error)
        self.assertIn('invalid-or-unknown-count',cm.exception.backend_error)
        self.assertEqual(b.history[-1].words[9],9); c.close(end())

    def test_unknown_write_count_not_zero(self):
        b=self.backend(); c=self.channel(b); b.queue_step('write',NativeStep(count=None))
        with self.assertRaises(TransportFault) as cm: c.write_segments((b'abcd',),end())
        self.assertNotEqual(cm.exception.receipt.outcome.value,'not-sent')
        self.assertIsNone(b._pending.final.count); self.assertFalse(c.possibly_inflight); c.close(end())

    def test_oversized_native_count_does_not_confirm_bytes(self):
        b=self.backend(); c=self.channel(b); b.queue_step('write',NativeStep(count=5))
        with self.assertRaises(TransportFault) as cm: c.write_segments((b'abcd',),end())
        self.assertEqual(cm.exception.receipt.confirmed_bytes,0); self.assertEqual(b.history[-1].words[7],5); c.close(end())

    def test_foreign_ticket_before_native_call(self):
        b,c,t=self.held(honor_cancel=False); n=b.stats.copy()
        with self.assertRaises(ValueError): b.reap_call(dataclasses.replace(t),5000)
        with self.assertRaises(ValueError): b.cancel_call(dataclasses.replace(t),5000)
        self.assertEqual(b.stats,n)

    def test_recovery_deadline_cannot_extend(self):
        b,c,t=self.held(honor_cancel=False); budget=end()
        c.request_transfer_cancel(t,budget)
        with self.assertRaises(ValueError): c.reap_pending(t,budget+1)
        self.assertTrue(c.possibly_inflight)

    def test_reap_budget_does_not_resubmit(self):
        b=self.backend(); c=self.channel(b,policy=Policy(reap_calls=1)); b.queue_step('write',NativeStep(hold=True,honor_cancel=False))
        with self.assertRaises(TransportFault): c.write_segments((b'abc',),end(20))
        t=c.pending_io
        # A short callback observation can remain pending under the channel's
        # larger fixed recovery deadline. Subsequent observation is forbidden.
        original=b._collect
        budget=end()
        with patch.object(b,'_collect',side_effect=lambda p,ms: original(p,min(ms,10))):
            self.assertFalse(c.reap_pending(t,budget).completed)
        with self.assertRaises(RecoveryError): c.reap_pending(t,budget)
        self.assertEqual(b.stats['submissions'],1)

    def test_repeated_send_rejected_by_native_binding(self):
        b=self.backend(); result=b.claim(5000); t=CallTicket('write',result.handle,3,b'abc'); b.bind_call(t)
        self.assertTrue(b.write(result.handle,b'abc',5000).settled)
        with self.assertRaises(ValueError): b.write(result.handle,b'abc',5000)
        self.assertEqual(b.stats['writes'],1)

    def test_default_channel_missing_opt_in_does_not_submit(self):
        b=self.backend(); c=BoundedChannel(b,monotonic_ms); c.claim(end())
        with self.assertRaises(TransportFault): c.write_segments((b'abc',),end())
        self.assertEqual(b.stats['submissions'],0)

    def test_gc_does_not_destroy_pending_native_owner(self):
        b,c,t=self.held(honor_cancel=False); ref=weakref.ref(b); del c,b; gc.collect()
        self.assertIsNotNone(ref()); self.assertIn(ref(),retained_backends())
        ref().unblock_for_test(t); self.assertIsNotNone(ref().reap_call(t,5000).result)
        ref().dispose(); gc.collect(); self.assertIsNone(ref())

    def test_controller_uses_thread_object_not_recyclable_numeric_id(self):
        b=self.backend()
        self.assertIs(b._thread,threading.current_thread())
        visible=[]
        thread=threading.Thread(target=lambda: visible.extend(retained_backends()))
        thread.start(); thread.join(); self.assertNotIn(b,visible)

    def test_other_thread_refused(self):
        b=self.backend(); errors=[]
        def wrong():
            try: b.dispose()
            except RuntimeError as e: errors.append(str(e))
        t=threading.Thread(target=wrong); t.start(); t.join()
        self.assertIn('controlling thread',errors[0]); self.assertFalse(b.closed)

    def test_reentry_refused(self):
        b=self.backend(); c=self.channel(b); original=b._invoke
        def invoke(name,*args):
            if name=='nb_start':
                with self.assertRaisesRegex(RuntimeError,'Reentrant'): b.dispose()
            return original(name,*args)
        with patch.object(b,'_invoke',side_effect=invoke): c.write_segments((b'abc',),end())
        c.close(end())

    def test_interrupt_before_and_after_binding(self):
        for after in (False,True):
            with self.subTest(after=after):
                b=self.backend(); c=self.channel(b); original=b._invoke; fired=False
                def invoke(name,*args):
                    nonlocal fired
                    if name=='nb_bind' and not fired:
                        fired=True
                        if after: original(name,*args)
                        raise KeyboardInterrupt()
                    return original(name,*args)
                with patch.object(b,'_invoke',side_effect=invoke),self.assertRaises(KeyboardInterrupt):
                    c.write_segments((b'abc',),end())
                r=c.reap_pending(c.pending_io,end()); self.assertTrue(r.completed)
                self.assertEqual(r.final.count,0); self.assertEqual(b.stats['submissions'],0); c.close(end())

    def test_interrupt_after_submit_observe_and_retire(self):
        for target in ('nb_start','nb_observe','nb_finish'):
            with self.subTest(target=target):
                b=self.backend(); c=self.channel(b); original=b._invoke; fired=False
                def invoke(name,*args):
                    nonlocal fired
                    result=original(name,*args)
                    if name==target and not fired: fired=True; raise KeyboardInterrupt()
                    return result
                with patch.object(b,'_invoke',side_effect=invoke),self.assertRaises(KeyboardInterrupt):
                    c.write_segments((b'abc',),end())
                r=c.reap_pending(c.pending_io,end()); self.assertEqual(r.final.count,3)
                self.assertEqual(b.stats['submissions'],1); self.assertEqual(len(b.history),1); c.close(end())

    def test_interrupt_after_read_copy(self):
        b=self.backend(incoming=frame(0).to_wire()); c=self.channel(b); original=b._invoke; fired=False
        def invoke(name,*args):
            nonlocal fired
            result=original(name,*args)
            if name=='nb_copy' and not fired: fired=True; raise KeyboardInterrupt()
            return result
        with patch.object(b,'_invoke',side_effect=invoke),self.assertRaises(KeyboardInterrupt): c.read_frame(end())
        r=c.reap_pending(c.pending_io,end()); self.assertEqual(r.final.data,frame(0).to_wire())
        self.assertEqual(b.stats['reads'],1); c.close(end())

    def test_interrupt_after_claim_close_forget(self):
        for target in ('nb_claim','nb_close','nb_forget'):
            with self.subTest(target=target):
                b=self.backend(); original=b._invoke; fired=False
                if target!='nb_claim': b.claim(5000)
                def invoke(name,*args):
                    nonlocal fired
                    result=original(name,*args)
                    if name==target and not fired: fired=True; raise KeyboardInterrupt()
                    return result
                with patch.object(b,'_invoke',side_effect=invoke),self.assertRaises(KeyboardInterrupt):
                    if target=='nb_claim': b.claim(5000)
                    else: b.dispose()
                self.assertTrue(b.dispose().released)

    def test_interrupt_after_create_preserves_owner_access(self):
        original=NativeMemoryBackend._invoke
        def invoke(b,name,*args):
            result=original(b,name,*args)
            if name=='nb_create': raise KeyboardInterrupt()
            return result
        with patch.object(NativeMemoryBackend,'_invoke',invoke),self.assertRaises(KeyboardInterrupt): self.backend()
        self.assertEqual(len(retained_backends()),1); self.assertEqual(self.lib.registered_owners,1)

    def test_actual_sigint_during_ctypes_wait(self):
        b=self.backend(); c=self.channel(b); b.queue_step('write',NativeStep(hold=True,honor_cancel=False))
        original=b._invoke; timers=[]
        def invoke(name,*args):
            if name=='nb_observe' and not timers:
                timer=threading.Timer(0.02,lambda: os.kill(os.getpid(),signal.SIGINT)); timers.append(timer); timer.start()
            return original(name,*args)
        try:
            with patch.object(b,'_invoke',side_effect=invoke),self.assertRaises(KeyboardInterrupt):
                c.write_segments((b'abc',),end(200))
        finally:
            for timer in timers: timer.join()
        self.assertTrue(c.possibly_inflight); b.unblock_for_test(c.pending_io)
        self.assertTrue(c.reap_pending(c.pending_io,end()).completed); c.close(end())

    def test_bad_configuration_and_timeout(self):
        for kwargs in ({'count':True},{'hold':1},{'status':-1},{'data':bytearray(b'a')}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError): NativeStep(**kwargs)
        b=self.backend()
        for t in (0,-1,True,1.5):
            with self.subTest(timeout=t),self.assertRaises(ValueError): b.claim(t)
        self.assertEqual(b.stats['submissions'],0)

    def test_evidence_reservation_prevents_unbounded_native_work(self):
        b=self.backend(); handle=b.claim(5000).handle; b._reserved=4*1024*1024
        with self.assertRaisesRegex(RuntimeError,'Evidence budget'): b.bind_call(CallTicket('write',handle,1,b'x'))
        self.assertEqual(b.stats['submissions'],0)

    def test_script_payload_cannot_claim_uninitialized_read_bytes(self):
        b=self.backend(); c=self.channel(b); b.queue_step('read',NativeStep(data=b'ab',count=3))
        with self.assertRaises(TransportFault): c.read_frame(end())
        r=c.reap_pending(c.pending_io,end()); self.assertEqual(r.final.data,b'')
        self.assertEqual(b.stats['submissions'],0); c.close(end())


if __name__=='__main__': unittest.main()
