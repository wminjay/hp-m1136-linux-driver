"""Native async simulator through unchanged channel/bridge; NO device access."""
from contextlib import contextmanager
import copy
import gc
import os
import subprocess
import sys
import threading
import unittest
import weakref
from unittest.mock import patch
from driver_reimplementation.scanner_usb_sim import load_library,Script,now,retained_transfers,retained_links,NativeTransfer,PacketLink
from driver_reimplementation.scanner_usb_backend import AsyncSimulationBackend,retained_backends
from driver_reimplementation.scanner_transport import BoundedChannel,TransportFault,Policy,Lease
from driver_reimplementation.scanner_completion import CallTicket,RecoveryError
from driver_reimplementation.scanner_bridge import ScanBridge,BridgeFault
from driver_reimplementation.scanner_session import Phase,Ownership,SendResult
from driver_reimplementation.scanner_bridge_demo import SETTINGS,frame
from driver_reimplementation.scanner_usb_bridge_demo import run,Run,end

LIB=os.environ.get('M1136_USB_SIM_LIB')
if not LIB: raise RuntimeError('Explicit M1136_USB_SIM_LIB required')


@contextmanager
def interrupt(lib,name,after):
    fn=lib.functions[name]; fired=False
    def wrapper(*args):
        nonlocal fired
        if fired: return fn(*args)
        fired=True
        if not after: raise KeyboardInterrupt('before '+name)
        fn(*args); raise KeyboardInterrupt('after '+name)
    with patch.dict(lib.functions,{name:wrapper}): yield


class UsbBackendTests(unittest.TestCase):
    def setUp(self): self.lib=load_library(LIB)
    def tearDown(self):
        # Explicit test-only completion after deliberately exhausted policy.
        # No automatic production gate release, pumping, or channel repair.
        for c in retained_transfers():
            if c.id and not c.closed and not c.snapshot()[4]: c.ready_for_test(); c.pump(1000)
        for b in retained_backends(): self.assertTrue(b.dispose().released)
        for c in retained_transfers(): c.close()
        for link in retained_links(): link.close()
        self.assertEqual(self.lib.call('sb_registry_count'),0); self.assertEqual(retained_backends(),())
        self.assertEqual(retained_transfers(),()); self.assertEqual(retained_links(),())

    def backend(self): return AsyncSimulationBackend(self.lib,packet_size=512)
    def channel(self,b,**kw):
        c=BoundedChannel(b,now,recovery=True,**kw); c.claim(end()); return c
    def held(self,kind='write',**options):
        b=self.backend(); c=self.channel(b)
        data=frame(0).to_wire() if kind=='read' else b''
        b.queue_step(kind,Script(data,hold=True,**options))
        with self.assertRaises(TransportFault):
            if kind=='read': c.read_frame(end())
            else: c.write_segments((b'abcdef',),end())
        self.assertTrue(c.possibly_inflight); self.assertFalse(c.usable)
        return b,c,c.pending_io

    def test_full_native_bridge_demos(self):
        result=run(self.lib)
        n=result['normal']; self.assertEqual(n['commands'],[0,7,2,1]); self.assertEqual(n['native_writes'],5)
        self.assertEqual(n['native_reads'],11); self.assertEqual(n['pixel_hex'],['616263','646566'])
        self.assertEqual(n['source_hex'],b'abcXdefY'.hex()); self.assertEqual(n['scanner_ownership'],'none'); self.assertEqual(n['local_lease'],'none')
        p=result['protocol_cancel']; self.assertEqual(p['commands'],[0,7,2,3,1]); self.assertEqual(p['host_cancel_attempts'],0)
        self.assertEqual(result['host_cancel']['final_count'],7); self.assertEqual(result['host_cancel']['scanner_ownership'],'possible')
        self.assertEqual(result['late_read']['late_bytes'],32); self.assertFalse(result['late_read']['replayed_to_session'])

    def test_two_frames_one_native_read(self):
        a=frame(0); z=frame(7,b'x'*100); b=self.backend(); c=self.channel(b)
        b.queue_step('read',Script(a.to_wire()+z.to_wire()))
        self.assertEqual(c.read_frame(end()),a); self.assertEqual(len(b.retained_spill),132)
        self.assertEqual(c.read_frame(end()),z)
        self.assertEqual([e.source for e in b.history],['native','buffer','buffer']); c.close(end())

    def test_one_byte_logical_reads_share_native_packet(self):
        b=self.backend(); c=self.channel(b,policy=Policy(chunk=1)); expected=frame(0)
        b.queue_step('read',Script(expected.to_wire())); self.assertEqual(c.read_frame(end()),expected)
        self.assertEqual(len(b.history),32); self.assertEqual(sum(e.native is not None for e in b.history),1); c.close(end())

    def test_short_physical_header_fragments(self):
        b=self.backend(); c=self.channel(b); raw=frame(0).to_wire()
        b.queue_step('read',Script(raw[:7])); b.queue_step('read',Script(raw[7:]))
        self.assertEqual(c.read_frame(end()),frame(0)); self.assertEqual(len(b.history),2); c.close(end())

    def test_buffered_ack_blocks_next_command_not_misattributed(self):
        r=Run(self.lib); r.send(); r.backend.queue_step('read',Script(frame(0).to_wire()+frame(7).to_wire())); r.bridge.poll()
        with self.assertRaises(BridgeFault) as caught: r.send()
        self.assertEqual(caught.exception.receipt.outcome,SendResult.NOT_SENT)
        self.assertEqual(r.backend.retained_spill,frame(7).to_wire())
        self.assertEqual(r.bridge.state.scanner_ownership,Ownership.HELD); r.bridge.close_local(end())

    def test_pending_set_body_count_is_not_whole_command_count(self):
        r=Run(self.lib); r.ack()
        r.backend.queue_step('write',Script()); r.backend.queue_step('write',Script(actual=7,status=3,hold=True))
        with self.assertRaises(BridgeFault) as caught: r.send()
        self.assertEqual(caught.exception.receipt.confirmed_bytes,32)
        t=r.bridge.pending_io; self.assertEqual(t.limit,100); self.assertEqual(t.outgoing,SETTINGS.to_wire())
        r.backend.ready_for_test(t); receipt=r.bridge.reap_pending(t,end()); self.assertEqual(receipt.final.count,7)
        writes=[e for e in r.backend.history if e.ticket.kind=='write']
        self.assertEqual([e.native.words[16] for e in writes],[32,32,7])
        self.assertEqual(r.bridge.state.scanner_ownership,Ownership.HELD); r.bridge.close_local(end())

    def test_exact_512_physical_bytes_are_not_512_logical_header_bytes(self):
        b=self.backend(); c=self.channel(b); expected=frame(5,b'x'*480)
        b.queue_step('read',Script(expected.to_wire())); self.assertEqual(c.read_frame(end()),expected)
        self.assertEqual(len(b.history),2); self.assertEqual(b.history[0].native.words[16],512)
        self.assertEqual(len(b.history[0].data),32); self.assertEqual(len(b.history[1].data),480); c.close(end())

    def test_late_packet_prefix_and_spill_are_evidence_not_replayed_frames(self):
        b=self.backend(); c=self.channel(b); b.queue_step('read',Script(frame(0).to_wire()+frame(1).to_wire(),hold=True,status=2))
        with self.assertRaises(TransportFault): c.read_frame(end())
        t=c.pending_io; b.ready_for_test(t); r=c.reap_pending(t,end())
        self.assertEqual(r.final.data,frame(0).to_wire()); self.assertEqual(b.retained_spill,frame(1).to_wire())
        self.assertEqual(b.last_evidence.native.words[16],64); self.assertFalse(c.usable)
        with self.assertRaises(RuntimeError): c.read_frame(end())
        c.close(end())

    def test_unknown_late_count_can_settle_without_becoming_zero(self):
        b,c,t=self.held(actual=-1,status=2); b.ready_for_test(t); r=c.reap_pending(t,end())
        self.assertTrue(r.completed); self.assertIsNone(r.final.count); self.assertFalse(c.possibly_inflight)
        self.assertEqual(b.last_evidence.native.words[8],-1); c.close(end())

    def test_cancel_return_interruption_never_repeats_request(self):
        for after in (False,True):
            b,c,t=self.held(actual=3,status=3); deadline=end()
            with interrupt(self.lib,'sb_cancel',after),self.assertRaises(KeyboardInterrupt): c.request_transfer_cancel(t,deadline)
            with self.assertRaises(RuntimeError): c.request_transfer_cancel(t,deadline)
            self.assertTrue(c.possibly_inflight); b.ready_for_test(t); r=c.reap_pending(t,deadline)
            self.assertEqual(r.final.count,3); self.assertEqual(b.last_evidence.native.words[19],int(after)); c.close(end())

    def test_short_set_header_does_not_send_body(self):
        r=Run(self.lib); r.ack(); r.backend.queue_step('write',Script(actual=2))
        with self.assertRaises(BridgeFault) as caught: r.send()
        self.assertEqual(caught.exception.receipt.confirmed_bytes,2)
        writes=[e for e in r.backend.history if e.ticket.kind=='write']; self.assertEqual(len(writes),2)
        self.assertTrue(all(e.ticket.limit==32 for e in writes)); r.bridge.close_local(end())

    def test_full_error_first_segment_still_no_second(self):
        b=self.backend(); c=self.channel(b); b.queue_step('write',Script(status=2))
        with self.assertRaises(TransportFault) as caught: c.write_segments((b'abcd',b'body'),end())
        self.assertEqual(caught.exception.receipt.confirmed_bytes,4); self.assertEqual(len(b.history),1)
        self.assertIn('status:2',caught.exception.backend_error); c.close(end())

    def test_unknown_write_count_not_zero(self):
        b=self.backend(); c=self.channel(b); b.queue_step('write',Script(actual=-1,status=2))
        with self.assertRaises(TransportFault) as caught: c.write_segments((b'abc',),end())
        self.assertEqual(caught.exception.receipt.outcome,SendResult.UNCERTAIN)
        self.assertEqual(b.last_evidence.native.words[8],-1); self.assertFalse(c.possibly_inflight); c.close(end())

    def test_overflow_count_in_range_not_image_data(self):
        b=self.backend(); c=self.channel(b); b.queue_step('read',Script(frame(0).to_wire(),status=6))
        with self.assertRaises(TransportFault) as caught: c.read_frame(end())
        self.assertEqual(caught.exception.received,b''); self.assertIsNone(caught.exception.completed_frame)
        self.assertEqual(b.last_evidence.native.words[8],32); self.assertEqual(b.last_evidence.native.diagnostic[:32],frame(0).to_wire()); c.close(end())

    def test_zero_read_not_eof(self):
        b=self.backend(); c=self.channel(b); b.queue_step('read',Script()); b.queue_step('read',Script(frame(0).to_wire()))
        self.assertEqual(c.read_frame(end()),frame(0)); self.assertEqual(len(b.history),2); c.close(end())

    def test_script_exhaustion_is_error_not_eof(self):
        b=self.backend(); c=self.channel(b)
        with self.assertRaises(TransportFault) as caught: c.read_frame(end())
        self.assertEqual(caught.exception.backend_error,'script-exhausted-not-EOF'); self.assertFalse(c.possibly_inflight)
        self.assertEqual(self.lib.call('sb_registry_count'),0); c.close(end())

    def test_settled_error_lock_ack_updates_ownership_only(self):
        r=Run(self.lib); r.send(); r.backend.queue_step('read',Script(frame(0).to_wire(),status=2))
        with self.assertRaises(BridgeFault): r.bridge.poll()
        self.assertEqual(r.bridge.state.phase,Phase.FAILED); self.assertEqual(r.bridge.state.scanner_ownership,Ownership.HELD)
        r.bridge.close_local(end()); self.assertEqual(r.bridge.state.scanner_ownership,Ownership.HELD)

    def test_late_reaped_ack_does_not_update_failed_session(self):
        r=Run(self.lib); r.send(); r.backend.queue_step('read',Script(frame(0).to_wire(),hold=True))
        with self.assertRaises(BridgeFault): r.bridge.poll()
        t=r.bridge.pending_io; r.backend.ready_for_test(t); receipt=r.bridge.reap_pending(t,end())
        self.assertEqual(receipt.final.data,frame(0).to_wire()); self.assertEqual(r.bridge.state.scanner_ownership,Ownership.POSSIBLE)
        self.assertEqual(r.bridge.state.phase,Phase.FAILED); r.bridge.close_local(end())

    def test_cancel_acceptance_not_completion(self):
        b,c,t=self.held(actual=3,status=3); deadline=end()
        self.assertTrue(c.request_transfer_cancel(t,deadline).accepted)
        self.assertFalse(c.reap_pending(t,deadline).completed); self.assertEqual(c.retained_write,b'abcdef')
        with self.assertRaises(RuntimeError): c.close(end())
        b.ready_for_test(t); receipt=c.reap_pending(t,deadline); self.assertEqual(receipt.final.count,3)
        self.assertFalse(c.usable); self.assertIsNone(c.retained_write); c.close(end())

    def test_cancel_not_found_is_not_settlement(self):
        b,c,t=self.held(cancel_rc=-5); deadline=end()
        with self.assertRaises(RecoveryError): c.request_transfer_cancel(t,deadline)
        self.assertTrue(c.possibly_inflight); b.ready_for_test(t); self.assertTrue(c.reap_pending(t,deadline).completed); c.close(end())

    def test_reaped_count_cumulative_not_incremented(self):
        b,c,t=self.held(actual=4); deadline=end(); self.assertFalse(c.reap_pending(t,deadline).completed)
        b.ready_for_test(t); r=c.reap_pending(t,deadline); self.assertEqual(r.final.count,4)
        self.assertEqual(len(b.history),1); self.assertEqual(b.last_evidence.native.words[17],1); c.close(end())

    def test_foreign_and_copied_tickets_rejected(self):
        b,c,t=self.held()
        for other in (copy.copy(t),CallTicket(t.kind,t.handle,t.limit,t.outgoing)):
            with self.assertRaises(ValueError): b.reap_call(other,1000)
            with self.assertRaises(ValueError): b.cancel_call(other,1000)
        self.assertTrue(c.possibly_inflight); b.ready_for_test(t); c.reap_pending(t,end()); c.close(end())

    def test_same_ticket_cannot_resubmit_bytes(self):
        b,c,t=self.held()
        with self.assertRaises(ValueError): b.write(t.handle,t.outgoing,1000)
        b.ready_for_test(t); c.reap_pending(t,end()); self.assertEqual(b.last_evidence.native.words[0],1); c.close(end())

    def test_native_boundary_interruptions(self):
        for name in ('sb_create','sb_submit','sb_pump','sb_copy','sb_close','sb_forget'):
            for after in (False,True):
                with self.subTest(name=name,after=after):
                    b=self.backend(); c=self.channel(b); b.queue_step('read',Script(frame(0).to_wire()))
                    with interrupt(self.lib,name,after),self.assertRaises(KeyboardInterrupt): c.read_frame(end())
                    t=c.pending_io; self.assertIsNotNone(t); r=c.reap_pending(t,end()); self.assertTrue(r.completed)
                    self.assertFalse(c.usable); self.assertLessEqual(len(r.final.data),32); c.close(end())
                    self.assertEqual(self.lib.call('sb_registry_count'),0)

    def test_buffer_take_interruption_preserves_prefix_without_retake(self):
        for after in (False,True):
            b=self.backend(); c=self.channel(b); a=frame(0); z=frame(1)
            b.queue_step('read',Script(a.to_wire()+z.to_wire())); self.assertEqual(c.read_frame(end()),a)
            original=b._packets.take; calls=[]
            def broken(n):
                calls.append(n)
                if after: original(n)
                raise KeyboardInterrupt('buffer take')
            with patch.object(b._packets,'take',broken),self.assertRaises(KeyboardInterrupt): c.read_frame(end())
            r=c.reap_pending(c.pending_io,end()); self.assertEqual(r.final.data,z.to_wire()); self.assertEqual(calls,[32])
            self.assertEqual(b.last_evidence.origin,b.history[0].native); c.close(end())

    def test_packet_accept_interrupt_does_not_double_spill(self):
        b=self.backend(); c=self.channel(b); b.queue_step('read',Script(frame(0).to_wire()+b'tail'))
        original=b._packets.accept
        def broken(*args): original(*args); raise KeyboardInterrupt('after packet acceptance')
        with patch.object(b._packets,'accept',broken),self.assertRaises(KeyboardInterrupt): c.read_frame(end())
        r=c.reap_pending(c.pending_io,end()); self.assertEqual(r.final.data,frame(0).to_wire())
        self.assertEqual(b.retained_spill,b'tail'); self.assertEqual(len(b.history),1); c.close(end())

    def test_bind_entered_but_read_never_called_is_reapable(self):
        b=self.backend(); c=self.channel(b); original=b.bind_call
        def broken(t): original(t); raise KeyboardInterrupt('after bind')
        with patch.object(b,'bind_call',broken),self.assertRaises(KeyboardInterrupt): c.write_segments((b'abc',),end())
        r=c.reap_pending(c.pending_io,end()); self.assertEqual(r.final.count,0); self.assertIsNone(b.last_evidence.native); c.close(end())

    def test_interrupt_before_bind_entry_stays_quarantined(self):
        b=self.backend(); c=self.channel(b)
        with patch.object(b,'bind_call',side_effect=KeyboardInterrupt),self.assertRaises(KeyboardInterrupt): c.write_segments((b'x',),end())
        with self.assertRaises(RecoveryError): c.reap_pending(c.pending_io,end())
        b.dispose(); self.assertTrue(c.possibly_inflight); self.assertEqual(c.lease,Lease.HELD)

    def test_full_result_lost_after_backend_return_is_reapable(self):
        b=self.backend(); c=self.channel(b); original=b.write
        def broken(*args): original(*args); raise KeyboardInterrupt('after backend return')
        with patch.object(b,'write',broken),self.assertRaises(KeyboardInterrupt): c.write_segments((b'abc',),end())
        r=c.reap_pending(c.pending_io,end()); self.assertEqual(r.final.count,3); self.assertEqual(len(b.history),1); c.close(end())

    def test_claim_interrupt_local_dispose_not_channel_repair(self):
        b=self.backend(); c=BoundedChannel(b,now,recovery=True); original=b.claim
        def broken(ms): original(ms); raise KeyboardInterrupt('after local claim')
        with patch.object(b,'claim',broken),self.assertRaises(KeyboardInterrupt): c.claim(end())
        b.dispose(); self.assertEqual(c.lease,Lease.UNKNOWN); self.assertTrue(c.possibly_inflight)

    def _old_layer_retention_interrupt(self,kind):
        from driver_reimplementation import scanner_usb_sim as module
        for after in (False,True):
            if kind=='transfer':
                obj=NativeTransfer(self.lib,False,3,512,Script(),b'abc')
                obj.allocate(); obj.submit(1000); obj.pump(1000); name='_LIVE'
            else:
                obj=PacketLink(self.lib,512); name='_LINKS'
            live=getattr(module,name)
            class Once:
                fired=False
                def pop(self,*args):
                    if self.fired: return live.pop(*args)
                    self.fired=True
                    if after: live.pop(*args)
                    raise KeyboardInterrupt('legacy retention removal')
            try:
                with patch.object(module,name,Once()):
                    with self.assertRaises(KeyboardInterrupt): obj.close()
                    self.assertTrue(obj.closed); self.assertEqual(self.lib.call('sb_registry_count'),0)
                    obj.close(); self.assertNotIn(id(obj),live)
            finally:
                # Only already-retired Python metadata; no native resource is
                # forcibly removed, even when exercising the old source.
                live.pop(id(obj),None)

    def test_native_transfer_retention_removal_can_resume(self):
        self._old_layer_retention_interrupt('transfer')

    def test_packet_link_retention_removal_can_resume(self):
        self._old_layer_retention_interrupt('link')

    def test_interrupted_retention_removal_can_finish_on_explicit_dispose(self):
        from driver_reimplementation import scanner_usb_backend as module
        for after in (False,True):
            b=self.backend(); c=self.channel(b); live=module._LIVE
            class Once:
                fired=False
                def pop(self,*args):
                    if self.fired: return live.pop(*args)
                    self.fired=True
                    if after: live.pop(*args)
                    raise KeyboardInterrupt('retention removal')
            try:
                with patch.object(module,'_LIVE',Once()):
                    with self.assertRaises(KeyboardInterrupt): c.close(end())
                    self.assertTrue(b.closed); b.dispose()
                    self.assertNotIn(id(b),live)
                    self.assertEqual(c.lease,Lease.UNKNOWN); self.assertTrue(c.possibly_inflight)
            finally:
                # Only the already-closed pure Python lease is removed in this
                # old-source regression fixture. No native transfer was created.
                live.pop(id(b),None)

    def test_close_interrupt_local_dispose_not_channel_repair(self):
        b=self.backend(); c=self.channel(b); original=b.close
        def broken(*args): original(*args); raise KeyboardInterrupt('after local close')
        with patch.object(b,'close',broken),self.assertRaises(KeyboardInterrupt): c.close(end())
        self.assertTrue(b.closed); b.dispose(); self.assertEqual(c.lease,Lease.UNKNOWN); self.assertTrue(c.possibly_inflight)

    def test_native_event_error_retained_through_pending_recovery(self):
        b,c,t=self.held(event_rc=-1); self.assertEqual(b.pending_words[12],-1)
        b.ready_for_test(t); r=c.reap_pending(t,end()); self.assertIn('backend:-1',r.final.error); c.close(end())

    def test_known_submit_rejection_returns_zero_not_uncertain(self):
        b=self.backend(); c=self.channel(b); b.queue_step('write',Script(submit_rc=-4))
        with self.assertRaises(TransportFault) as caught: c.write_segments((b'abc',),end())
        self.assertEqual(caught.exception.receipt.outcome,SendResult.NOT_SENT); self.assertFalse(c.possibly_inflight); c.close(end())

    def test_pre_submit_interrupt_proves_zero_without_replay(self):
        b=self.backend(); c=self.channel(b)
        with interrupt(self.lib,'sb_submit',False),self.assertRaises(KeyboardInterrupt): c.write_segments((b'abc',),end())
        r=c.reap_pending(c.pending_io,end()); self.assertEqual(r.final.count,0)
        self.assertFalse(b.last_evidence.native.words[0]); c.close(end())

    def test_bound_write_mismatch_no_native_submission(self):
        b=self.backend(); lease=b.claim(1000); t=CallTicket('write',lease.handle,3,b'abc'); b.bind_call(t)
        with self.assertRaises(ValueError): b.write(lease.handle,b'xyz',1000)
        self.assertEqual(b.reap_call(t,1000).result.count,0); self.assertEqual(self.lib.call('sb_registry_count'),0)

    def test_recovery_budget_does_not_release_pending_io(self):
        b,c,t=self.held(); deadline=end()
        for _ in range(8): self.assertFalse(c.reap_pending(t,deadline).completed)
        with self.assertRaises(RecoveryError): c.reap_pending(t,deadline)
        with self.assertRaises(RuntimeError): b.dispose()
        self.assertTrue(c.possibly_inflight); self.assertEqual(self.lib.call('sb_registry_count'),1)

    def test_recovery_deadline_cannot_extend(self):
        b,c,t=self.held(); deadline=end(); c.reap_pending(t,deadline)
        with self.assertRaises(ValueError): c.reap_pending(t,deadline+1)
        b.ready_for_test(t); c.reap_pending(t,deadline); c.close(end())

    def test_budget_refusal_is_settled_and_not_silent_eviction(self):
        b=self.backend(); c=self.channel(b); c.write_segments((b'first',),end())
        with patch('driver_reimplementation.scanner_usb_backend.MAX_CALLS',1),self.assertRaises(TransportFault) as caught:
            c.write_segments((b'second',),end())
        self.assertEqual(caught.exception.receipt.outcome,SendResult.NOT_SENT); self.assertEqual(len(b.history),1)
        self.assertEqual(b.last_evidence.local_fact,'evidence-budget-no-native-submission'); c.close(end())

    def test_gc_retention_preserves_orphaned_backend(self):
        b,c,t=self.held(); ref=weakref.ref(b); del b,c; gc.collect()
        self.assertIn(ref(),retained_backends()); ref().ready_for_test(t)
        self.assertIsNotNone(ref().reap_call(t,1000).result); ref().dispose()

    def test_thread_affinity_and_reentry(self):
        b=self.backend(); errors=[]
        def foreign():
            try: b.claim(1000)
            except RuntimeError: errors.append(True)
        thread=threading.Thread(target=foreign); thread.start(); thread.join(); self.assertEqual(errors,[True])
        c=self.channel(b); fn=self.lib.functions['sb_submit']
        def wrapped(*args):
            with self.assertRaises(RuntimeError): b.dispose()
            return fn(*args)
        with patch.dict(self.lib.functions,sb_submit=wrapped): c.write_segments((b'x',),end())
        c.close(end())

    def test_native_timeout_fact_not_hidden_by_frozen_outer_clock(self):
        b=self.backend(); c=BoundedChannel(b,lambda:0,recovery=True,policy=Policy(call_ms=1)); c.claim(100)
        b.queue_step('read',Script(frame(0).to_wire(),wait_ms=100))
        with self.assertRaises(TransportFault) as caught: c.read_frame(100)
        self.assertIsNotNone(caught.exception.backend_error)
        if c.possibly_inflight:
            b.ready_for_test(c.pending_io); c.reap_pending(c.pending_io,100)
        c.close(100)

    def test_backend_deadline_includes_native_retirement(self):
        b=self.backend(); c=self.channel(b); b.queue_step('read',Script(frame(0).to_wire()))
        clock=[100]; original=self.lib.functions['sb_close']
        def late_close(*args):
            result=original(*args); clock[0]=1000000; return result
        with patch('driver_reimplementation.scanner_usb_backend.now',side_effect=lambda:clock[0]),patch.dict(self.lib.functions,sb_close=late_close):
            with self.assertRaises(TransportFault) as caught: c.read_frame(end())
        self.assertIn('backend-call-deadline',caught.exception.backend_error)
        self.assertEqual(caught.exception.completed_frame,frame(0)); self.assertFalse(c.possibly_inflight)
        self.assertEqual(b.last_evidence.native.words[21],0); c.close(end())

    def test_snapshot_delay_does_not_extend_native_pump_budget(self):
        from driver_reimplementation.scanner_usb_sim import NativeTransfer
        b=self.backend(); c=self.channel(b); b.queue_step('read',Script(frame(0).to_wire()))
        clock=[100]; original=NativeTransfer.collect
        def late_snapshot(call):
            result=original(call)
            if result is None: clock[0]=1000000
            return result
        with patch('driver_reimplementation.scanner_usb_backend.now',side_effect=lambda:clock[0]),patch.object(NativeTransfer,'collect',late_snapshot):
            with self.assertRaises(TransportFault): c.read_frame(end())
        self.assertTrue(c.possibly_inflight); self.assertEqual(b.pending_words[18],0)

    def test_real_sigint_in_native_wait_keeps_bridge_failed(self):
        code=r'''
import os,signal,threading,time
from driver_reimplementation.scanner_usb_sim import *
from driver_reimplementation.scanner_usb_backend import *
from driver_reimplementation.scanner_bridge import ScanBridge
from driver_reimplementation.scanner_bridge_demo import SETTINGS,frame
b=AsyncSimulationBackend(load_library(os.environ['M1136_USB_SIM_LIB']),packet_size=512)
s=ScanBridge(SETTINGS,b,now,recovery=True); s.begin()
b.queue_step('write',Script(hold=True,wait_ms=100))
def signal_self():
    time.sleep(.02); os.kill(os.getpid(),signal.SIGINT)
t=threading.Thread(target=signal_self); t.start()
try: s.send(s.intent,frame(0).header)
except KeyboardInterrupt: pass
else: raise AssertionError('SIGINT was not observed during send')
t.join(); assert s.state.hard_stopped and s.state.possibly_inflight
k=s.pending_io; b.ready_for_test(k); r=s.reap_pending(k,now()+1000)
assert r.completed and r.final.count==32 and s.state.phase.value=='failed'
s.close_local(now()+1000); assert s.state.scanner_ownership.value=='possible'
assert b.library.call('sb_registry_count')==0
print('real SIGINT: bridge stopped, native bytes retained, local close separate')
'''
        p=subprocess.run([sys.executable,'-c',code],capture_output=True,text=True,timeout=10,env=os.environ)
        self.assertEqual(p.returncode,0,p.stdout+p.stderr); self.assertIn('real SIGINT',p.stdout)


if __name__=='__main__': unittest.main()
