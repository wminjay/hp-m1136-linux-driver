"""Synthetic bridge regressions only; no real devices or native driver calls."""
import unittest
from dataclasses import FrozenInstanceError,replace
from driver_reimplementation.scanner_bridge import ScanBridge,BridgeFault
from driver_reimplementation.scanner_capture import SinglePageCapture,flatbed_settings
from driver_reimplementation.scanner_capture_profile import NAME,RECT
from driver_reimplementation.scanner_session import Phase,Ownership,Outcome,Operation,Limits,ScanSession,SessionError,SendResult
from driver_reimplementation.scanner_settings import ScanJobSettings,ScanRect
from driver_reimplementation.scanner_transport import Policy,Lease,WriteResult,ReadResult,CloseResult,ClaimResult,MAX_TIME
from driver_reimplementation.scanner_transport_simulation import ManualClock,ScriptedBackend,Step
from driver_reimplementation.scanner_wire import Frame,WireHeader,ImageDataHeader,MAGIC
from driver_reimplementation.scanner_rows import RowAssembler,RowSpec
from test_scanner_capture import settings

SETTINGS=ScanJobSettings(tuple(range(25)))


def frame(op,payload=b'',status=0):
    return Frame(WireHeader((MAGIC,op,11,22,status,len(payload),33,44)),payload)


def image(data): return frame(5,ImageDataHeader((6,0,0,1,3,4)).to_wire()+data)


class Host:
    def __init__(self,*,limits=Limits(),policy=Policy(),begin=True,**scripts):
        self.clock=ManualClock()
        self.backend=ScriptedBackend(self.clock,**scripts)
        self.bridge=ScanBridge(SETTINGS,self.backend,self.clock,limits=limits,policy=policy)
        if begin: self.bridge.begin()

    def send(self):
        i=self.bridge.intent
        return self.bridge.send(i,frame(int(i.operation),i.payload).header)

    def receive(self,f):
        self.backend.incoming+=f.to_wire()
        return self.bridge.poll()

    def ack(self):
        op=int(self.bridge.intent.operation)
        self.send(); return self.receive(frame(op))

    def start(self):
        for _ in range(3): self.ack()

    def page(self):
        self.start()
        for f in (frame(9,SETTINGS.to_wire()),frame(10),frame(11)): self.receive(f)

    def end(self):
        for op in (14,13,12): self.receive(frame(op))

    def calls(self,name): return [x for x in self.backend.events if x[0]==name]


class BoundaryTests(unittest.TestCase):
    def test_begin_claims_but_does_not_send(self):
        h=Host(); self.assertEqual([e[0] for e in h.backend.events],['claim'])
        self.assertEqual(h.bridge.state.local_lease,Lease.HELD)
        self.assertTrue(h.bridge.state.send_pending)

    def test_begin_once(self):
        h=Host()
        with self.assertRaises(RuntimeError): h.bridge.begin()
        self.assertEqual(len(h.calls('claim')),1)

    def test_foreign_equal_intent_is_rejected(self):
        a=Host(); b=Host(); self.assertEqual(a.bridge.intent,b.bridge.intent)
        with self.assertRaises(ValueError): a.bridge.send(b.bridge.intent,frame(0).header)
        self.assertEqual(a.calls('write'),[])

    def test_copied_intent_is_rejected(self):
        h=Host()
        with self.assertRaises(ValueError): h.bridge.send(replace(h.bridge.intent),frame(0).header)
        self.assertFalse(h.calls('write'))

    def test_duplicate_before_ack_rejected(self):
        h=Host(); i=h.bridge.intent; h.send()
        with self.assertRaises(ValueError): h.bridge.send(i,frame(0).header)
        self.assertEqual(len(h.calls('write')),1)

    def test_stale_after_ack_rejected(self):
        h=Host(); i=h.bridge.intent; h.ack()
        with self.assertRaises(ValueError): h.bridge.send(i,frame(0).header)
        self.assertEqual(len(h.calls('write')),1)

    def test_header_validation_precedes_clock_and_io(self):
        h=Host(); h.clock.value=MAX_TIME
        with self.assertRaises(ValueError): h.bridge.send(h.bridge.intent,frame(7).header)
        self.assertEqual(h.bridge.state.phase,Phase.LOCKING)
        self.assertIsNone(h.bridge.failure); self.assertFalse(h.calls('write'))

    def test_poll_pending_intent_does_not_read(self):
        h=Host()
        with self.assertRaises(RuntimeError): h.bridge.poll()
        self.assertFalse(h.calls('read'))

    def test_no_auto_set_after_lock(self):
        h=Host(); h.ack()
        self.assertEqual(h.bridge.intent.operation,Operation.SET)
        self.assertEqual(len(h.calls('write')),1)

    def test_set_header_and_body_explicit(self):
        h=Host(); h.ack(); h.send()
        self.assertEqual([len(e[1]) for e in h.calls('write')],[32,32,100])
        header=WireHeader.from_wire(h.calls('write')[1][1])
        self.assertEqual(header.words[2:4],(11,22))

    def test_readonly_snapshot(self):
        h=Host(); state=h.bridge.state
        with self.assertRaises(FrozenInstanceError): state.hard_stopped=True
        self.assertFalse(h.bridge.state.hard_stopped)

    def test_not_started_operations_rejected(self):
        h=Host(begin=False)
        for call in (h.bridge.poll,h.bridge.tick,h.bridge.cancel,lambda:h.bridge.close_local(100)):
            with self.assertRaises(RuntimeError): call()
        self.assertEqual(h.backend.events,[])

    def test_close_active_forbidden(self):
        h=Host()
        with self.assertRaises(RuntimeError): h.bridge.close_local(100)
        self.assertFalse(h.calls('close'))

    def test_reentrant_mutation_blocked(self):
        h=Host(); original=h.backend.write
        def write(handle,data,timeout):
            with self.assertRaises(RuntimeError): h.bridge.cancel()
            return original(handle,data,timeout)
        h.backend.write=write
        h.send()
        self.assertFalse(h.bridge.state.send_pending)
        self.assertEqual(len(h.calls('write')),1)

    def test_uncaught_reentrancy_is_uncertain_failure(self):
        h=Host()
        def write(*args): h.bridge.cancel()
        h.backend.write=write
        with self.assertRaises(BridgeFault): h.send()
        self.assertEqual(h.bridge.state.scanner_ownership,Ownership.POSSIBLE)
        self.assertTrue(h.bridge.state.possibly_inflight)


class DeadlineTests(unittest.TestCase):
    def test_full_platen_extends_only_overall_deadline(self):
        for profile,total in ((None,180_000),(NAME,600_000)):
            rect=ScanRect(*(RECT if profile else (0,0,100,100)))
            selected=flatbed_settings(settings(),rect,'RGB8',dpi=600,profile=profile)
            with self.subTest(profile=profile,deadline='command'):
                clock=ManualClock()
                backend=ScriptedBackend(clock)
                capture=SinglePageCapture(selected,backend,clock,profile=profile,
                                          frame_sink=lambda _:None,row_sink=lambda _:None)
                capture.begin()
                self.assertEqual(capture.state.deadline_ms,30_000)
                clock.value=30_000
                with self.assertRaises(BridgeFault) as failure:
                    capture.step()
                self.assertEqual(str(failure.exception.session_error),'Command deadline expired')
                self.assertEqual([event[0] for event in backend.events],['claim'])
            for idle in (True,False):
                with self.subTest(profile=profile,idle=idle):
                    clock=ManualClock()
                    events=[frame(0),frame(7),frame(2),frame(9,selected.to_wire()),frame(10),frame(11)]
                    width,stride=(5100,5120) if profile else (3,4)
                    pixels=ImageDataHeader((10,99,77,1,width,stride)).to_wire()+b'a'*(3*stride)
                    events.extend([frame(5,pixels)]*(total//20_000))
                    backend=ScriptedBackend(clock,incoming=b''.join(f.to_wire() for f in events))
                    capture=SinglePageCapture(selected,backend,clock,profile=profile,
                                              frame_sink=lambda _:None,row_sink=lambda _:None)
                    capture.begin()
                    for _ in range(9):
                        capture.step()
                    self.assertEqual(capture.state.deadline_ms,30_000)
                    if not idle:
                        for at in range(20_000,total,20_000):
                            clock.value=at
                            capture.step()
                        self.assertEqual(capture.state.deadline_ms,total)
                    clock.value=30_000 if idle else total
                    with self.assertRaises(BridgeFault) as failure:
                        capture.step()
                    expected='Event idle deadline expired' if idle else 'Overall deadline expired'
                    self.assertEqual(str(failure.exception.session_error),expected)
                    self.assertEqual(capture.state.scanner_ownership,Ownership.HELD)
                    self.assertEqual(capture.state.cleanup_advice,'external-recovery-required')
                    self.assertTrue(capture.bridge.close_local(clock.value+5000))
                    self.assertEqual(capture.state.local_lease,Lease.NONE)
                    self.assertEqual(capture.state.scanner_ownership,Ownership.HELD)
                    self.assertEqual([c.frame.header.operation for c in capture.commands],[0,7,2])

    def test_claim_uses_minimum_command_total_budget(self):
        h=Host(limits=Limits(command_ms=9,total_ms=4))
        self.assertEqual(h.calls('claim')[0][1],4)
        self.assertEqual(h.bridge.state.deadline_ms,4)

    def test_claim_time_reduces_first_send_budget(self):
        h=Host(begin=False,limits=Limits(command_ms=10))
        h.backend.scripts['claim'].append(Step(ClaimResult(h.backend.handle,True),3))
        h.bridge.begin(); h.send()
        self.assertEqual(h.calls('write')[0][2],7)

    def test_late_claim_no_protocol_send(self):
        h=Host(begin=False,limits=Limits(command_ms=10))
        h.backend.scripts['claim'].append(Step(ClaimResult(h.backend.handle,True),10))
        with self.assertRaises(BridgeFault): h.bridge.begin()
        self.assertEqual(h.bridge.state.local_lease,Lease.HELD)
        self.assertEqual(h.bridge.state.scanner_ownership,Ownership.NONE)
        self.assertTrue(h.bridge.close_local(20)); self.assertFalse(h.calls('write'))

    def test_expired_before_write_has_zero_backend_writes(self):
        h=Host(limits=Limits(command_ms=5)); h.clock.value=5
        with self.assertRaises(BridgeFault): h.send()
        self.assertFalse(h.calls('write'))
        self.assertEqual(h.bridge.state.scanner_ownership,Ownership.NONE)

    def test_command_deadline_before_poll_prevents_read(self):
        h=Host(limits=Limits(command_ms=5)); h.send(); h.clock.value=5
        with self.assertRaises(BridgeFault): h.bridge.poll()
        self.assertFalse(h.calls('read'))
        self.assertEqual(h.bridge.state.scanner_ownership,Ownership.POSSIBLE)

    def test_deadline_expires_between_preflight_and_write(self):
        class Clock(ManualClock):
            readings=[]
            def __call__(self):
                if self.readings: self.value=self.readings.pop(0)
                return self.value
        clock=Clock(); backend=ScriptedBackend(clock)
        bridge=ScanBridge(SETTINGS,backend,clock,limits=Limits(command_ms=5)); bridge.begin()
        clock.readings=[0,5]
        with self.assertRaises(BridgeFault) as e: bridge.send(bridge.intent,frame(0).header)
        self.assertEqual(e.exception.receipt.outcome,SendResult.NOT_SENT)
        self.assertEqual(bridge.state.scanner_ownership,Ownership.NONE)
        self.assertFalse(any(x[0]=='write' for x in backend.events))

    def test_idle_deadline_passed_into_reader(self):
        h=Host(limits=Limits(command_ms=20,idle_ms=7,total_ms=100)); h.start(); h.clock.value=3
        h.receive(frame(9,SETTINGS.to_wire()))
        self.assertEqual(h.calls('read')[3][2],4)  # First event header after three ACK reads.
        self.assertEqual(h.bridge.state.deadline_ms,10)

    def test_overall_deadline_caps_refreshed_idle(self):
        h=Host(limits=Limits(command_ms=20,idle_ms=9,total_ms=10)); h.start(); h.clock.value=8
        h.receive(frame(9,SETTINGS.to_wire()))
        self.assertEqual(h.bridge.state.deadline_ms,10)
        self.assertEqual(h.calls('read')[3][2],1)  # Old idle deadline was 9.
        h.clock.value=9; h.receive(frame(10))
        self.assertEqual(h.calls('read')[-1][2],1)

    def test_cancel_does_not_extend_outstanding_control(self):
        h=Host(limits=Limits(command_ms=10)); h.send(); h.clock.value=4; h.bridge.cancel()
        self.assertEqual(h.bridge.state.deadline_ms,10)
        h.receive(frame(0)); self.assertEqual(h.bridge.intent.operation,Operation.RELEASE)

    def test_tick_no_device_callback(self):
        h=Host(); before=list(h.backend.events); h.clock.value=1; h.bridge.tick()
        self.assertEqual(h.backend.events,before)

    def test_clock_failure_after_full_write_keeps_possible_effects(self):
        h=Host(writes=[Step(WriteResult(32),-1)])
        with self.assertRaises(BridgeFault) as e: h.send()
        self.assertEqual(e.exception.receipt.outcome,SendResult.FULL)
        self.assertEqual(h.bridge.state.scanner_ownership,Ownership.POSSIBLE)
        self.assertTrue(h.bridge.state.hard_stopped)

    def test_clock_backwards_before_io_stops_without_attempt(self):
        h=Host(); h.clock.value=-1
        with self.assertRaises(BridgeFault): h.send()
        self.assertFalse(h.calls('write'))
        self.assertEqual(h.bridge.state.scanner_ownership,Ownership.NONE)

    def test_headroom_checked_before_claim(self):
        h=Host(begin=False); h.clock.value=MAX_TIME
        with self.assertRaises(BridgeFault): h.bridge.begin()
        self.assertFalse(h.calls('claim'))


class FaultTests(unittest.TestCase):
    def test_short_write_no_retry_or_cleanup_send(self):
        h=Host(writes=[WriteResult(7)])
        with self.assertRaises(BridgeFault) as e: h.send()
        self.assertEqual(e.exception.receipt.confirmed_bytes,7)
        self.assertEqual(h.bridge.state.scanner_ownership,Ownership.POSSIBLE)
        with self.assertRaises(RuntimeError): h.bridge.request_cleanup()
        h.bridge.close_local(100)
        self.assertEqual(len(h.calls('write')),1)
        self.assertEqual(h.bridge.state.scanner_ownership,Ownership.POSSIBLE)

    def test_known_not_sent_does_not_create_lock(self):
        h=Host(writes=[WriteResult(0)])
        with self.assertRaises(BridgeFault): h.send()
        self.assertEqual(h.bridge.state.scanner_ownership,Ownership.NONE)
        self.assertTrue(h.bridge.state.hard_stopped)

    def test_known_full_with_error_never_waits_for_ack(self):
        h=Host(writes=[WriteResult(32,error='native')])
        with self.assertRaises(BridgeFault) as e: h.send()
        self.assertEqual(e.exception.transport_fault.backend_error,'native')
        self.assertEqual(h.bridge.state.phase,Phase.FAILED)
        with self.assertRaises(RuntimeError): h.bridge.poll()
        self.assertFalse(h.calls('read'))

    def test_unsettled_write_no_close(self):
        h=Host(writes=[WriteResult(0,settled=False)])
        with self.assertRaises(BridgeFault): h.send()
        with self.assertRaises(BridgeFault): h.bridge.close_local(100)
        self.assertEqual(h.bridge.state.local_lease,Lease.HELD)
        self.assertFalse(h.calls('close'))

    def test_keyboard_interrupt_preserves_uncertainty(self):
        h=Host(writes=[KeyboardInterrupt()])
        with self.assertRaises(KeyboardInterrupt): h.send()
        self.assertEqual(h.bridge.state.scanner_ownership,Ownership.POSSIBLE)
        self.assertEqual(h.bridge.state.phase,Phase.FAILED)
        self.assertTrue(h.bridge.state.possibly_inflight)

    def test_keyboard_interrupt_on_read_stops_without_unlock(self):
        h=Host(); h.start(); h.backend.scripts['read'].append(KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt): h.bridge.poll()
        self.assertEqual(h.bridge.state.scanner_ownership,Ownership.HELD)
        self.assertTrue(h.bridge.state.hard_stopped)

    def test_empty_eof_never_completes_job(self):
        h=Host(); h.start()
        with self.assertRaises(BridgeFault) as e: h.bridge.poll()
        self.assertEqual(e.exception.transport_fault.received,b'')
        self.assertEqual(h.bridge.state.outcome,Outcome.FAILED)
        self.assertEqual(h.bridge.state.scanner_ownership,Ownership.HELD)

    def test_partial_frame_retained(self):
        h=Host(); h.send(); h.backend.incoming=frame(0).to_wire()[:17]
        with self.assertRaises(BridgeFault) as e: h.bridge.poll()
        self.assertEqual(e.exception.transport_fault.received,frame(0).to_wire()[:17])
        self.assertEqual(h.bridge.state.scanner_ownership,Ownership.POSSIBLE)

    def test_late_lock_ack_updates_fact_without_set_offer(self):
        h=Host(limits=Limits(command_ms=10)); h.send()
        h.backend.scripts['read'].append(Step(ReadResult(frame(0).to_wire()),10))
        with self.assertRaises(BridgeFault) as e: h.bridge.poll()
        self.assertEqual(e.exception.frame,frame(0))
        self.assertEqual(h.bridge.state.scanner_ownership,Ownership.HELD)
        self.assertIsNone(h.bridge.intent)
        self.assertEqual(len(h.calls('write')),1)

    def test_error_bearing_lock_ack_is_not_success(self):
        h=Host(); h.send(); h.backend.scripts['read'].append(ReadResult(frame(0).to_wire(),error='native'))
        with self.assertRaises(BridgeFault): h.bridge.poll()
        self.assertEqual(h.bridge.state.scanner_ownership,Ownership.HELD)
        self.assertEqual(h.bridge.state.outcome,Outcome.FAILED)
        self.assertIsNone(h.bridge.intent)

    def test_error_bearing_release_ack_records_none_but_failed(self):
        h=Host(); h.page(); h.end(); h.send()
        h.backend.scripts['read'].append(ReadResult(frame(1).to_wire(),error='native'))
        with self.assertRaises(BridgeFault): h.bridge.poll()
        self.assertEqual(h.bridge.state.scanner_ownership,Ownership.NONE)
        self.assertEqual(h.bridge.state.phase,Phase.FAILED)
        self.assertEqual(h.bridge.state.outcome,Outcome.FAILED)

    def test_error_bearing_wrong_ack_does_not_change_ownership(self):
        h=Host(); h.send(); h.backend.scripts['read'].append(ReadResult(frame(1).to_wire(),error='native'))
        with self.assertRaises(BridgeFault): h.bridge.poll()
        self.assertEqual(h.bridge.state.scanner_ownership,Ownership.POSSIBLE)

    def test_nonzero_error_bearing_ack_not_accepted(self):
        h=Host(); h.send(); h.backend.scripts['read'].append(ReadResult(frame(0,status=9).to_wire(),error='native'))
        with self.assertRaises(BridgeFault): h.bridge.poll()
        self.assertEqual(h.bridge.state.scanner_ownership,Ownership.POSSIBLE)

    def test_nonempty_error_bearing_ack_not_accepted(self):
        h=Host(); h.send(); f=frame(0,b'x')
        h.backend.scripts['read'].extend([ReadResult(f.header.to_wire()),ReadResult(b'x',error='native')])
        with self.assertRaises(BridgeFault): h.bridge.poll()
        self.assertEqual(h.bridge.state.scanner_ownership,Ownership.POSSIBLE)

    def test_unsettled_full_ack_not_confirmation(self):
        h=Host(); h.send(); h.backend.scripts['read'].append(ReadResult(frame(0).to_wire(),settled=False))
        with self.assertRaises(BridgeFault) as e: h.bridge.poll()
        self.assertIsNone(e.exception.frame)
        self.assertEqual(h.bridge.state.scanner_ownership,Ownership.POSSIBLE)

    def test_error_bearing_image_not_delivered_but_preserved(self):
        h=Host(); h.page(); f=image(b'abcX')
        h.backend.scripts['read'].extend([ReadResult(f.header.to_wire()),ReadResult(f.payload,error='native')])
        with self.assertRaises(BridgeFault) as e: h.bridge.poll()
        self.assertEqual(e.exception.frame,f)
        self.assertEqual(e.exception.transport_fault.received,f.to_wire())
        self.assertTrue(h.bridge.state.hard_stopped)

    def test_protocol_rejection_keeps_full_frame(self):
        h=Host(); h.send(); f=frame(123)
        with self.assertRaises(BridgeFault) as e: h.receive(f)
        self.assertEqual(e.exception.frame,f)
        self.assertIsNone(e.exception.transport_fault)
        self.assertEqual(h.bridge.state.outcome,Outcome.FAILED)


class CancellationAndCleanupTests(unittest.TestCase):
    def test_unsent_lock_cancel_withdraws_without_io(self):
        h=Host(); self.assertTrue(h.bridge.cancel())
        self.assertEqual(h.bridge.state.phase,Phase.DONE)
        self.assertEqual(h.bridge.state.outcome,Outcome.CANCELLED)
        self.assertFalse(h.calls('write')); self.assertFalse(h.calls('read'))

    def test_unsent_set_cancel_offers_release_not_set(self):
        h=Host(); h.ack(); h.bridge.cancel()
        self.assertEqual(h.bridge.intent.operation,Operation.RELEASE)
        h.ack(); self.assertEqual(h.bridge.state.scanner_ownership,Ownership.NONE)
        self.assertEqual(len(h.calls('write')),2)

    def test_unsent_start_cancel_offers_release_not_start(self):
        h=Host(); h.ack(); h.ack(); h.bridge.cancel()
        self.assertEqual(h.bridge.intent.operation,Operation.RELEASE)
        h.ack(); self.assertEqual(h.bridge.state.phase,Phase.DONE)

    def test_sent_set_cancel_waits_for_ack(self):
        h=Host(); h.ack(); h.send(); h.bridge.cancel()
        self.assertEqual(h.bridge.intent.operation,Operation.SET)
        h.receive(frame(7)); self.assertEqual(h.bridge.intent.operation,Operation.RELEASE)

    def test_sent_start_cancel_waits_then_offers_cancel(self):
        h=Host(); h.ack(); h.ack(); h.send(); h.bridge.cancel()
        h.receive(frame(2)); self.assertEqual(h.bridge.intent.operation,Operation.CANCEL)

    def test_early_events_do_not_consume_start_ack(self):
        h=Host(); h.ack(); h.ack(); h.send()
        d=h.receive(frame(9,SETTINGS.to_wire()))
        self.assertEqual(d.kind,'event'); self.assertEqual(h.bridge.intent.operation,Operation.START)
        h.receive(frame(2)); self.assertEqual(h.bridge.state.phase,Phase.SCANNING)

    def test_cancel_drain_preserves_partial_and_drained_bytes(self):
        h=Host(); h.page(); rows=RowAssembler(RowSpec('gray8',3,4))
        d=h.receive(image(b'abc')); rows.push_frame(d.frame)
        h.bridge.cancel(); h.send()
        drained=h.receive(image(b'X'))
        self.assertEqual(drained.kind,'drained')
        self.assertEqual(rows.pending_source[6],b'abc')
        self.assertEqual(drained.frame.image().data,b'X')
        h.receive(frame(3)); h.ack()
        self.assertEqual(h.bridge.state.outcome,Outcome.CANCELLED)
        self.assertEqual(h.bridge.state.scanner_ownership,Ownership.NONE)

    def test_cancel_drain_budget_failure_not_hidden(self):
        h=Host(limits=Limits(drain_frames=0)); h.page(); h.bridge.cancel(); h.send()
        f=image(b'X')
        with self.assertRaises(BridgeFault) as e: h.receive(f)
        self.assertEqual(e.exception.frame,f)
        self.assertEqual(h.bridge.state.scanner_ownership,Ownership.HELD)

    def test_explicit_cleanup_after_set_rejection(self):
        h=Host(); h.ack(); h.send()
        with self.assertRaises(BridgeFault): h.receive(frame(7,status=9))
        first=h.bridge.failure; before=len(h.calls('write'))
        i=h.bridge.request_cleanup(); self.assertEqual(i.operation,Operation.RELEASE)
        self.assertEqual(len(h.calls('write')),before)
        h.ack()
        self.assertEqual(h.bridge.state.phase,Phase.DONE)
        self.assertEqual(h.bridge.state.outcome,Outcome.FAILED)
        self.assertIs(h.bridge.failure,first)

    def test_content_failure_cleanup_cancel_then_release(self):
        h=Host(); h.page()
        with self.assertRaises(BridgeFault): h.bridge.content_failed('row geometry')
        self.assertEqual(h.bridge.request_cleanup().operation,Operation.CANCEL)
        h.ack(); self.assertEqual(h.bridge.intent.operation,Operation.RELEASE); h.ack()
        self.assertEqual(h.bridge.state.outcome,Outcome.FAILED)
        self.assertEqual(h.bridge.state.scanner_ownership,Ownership.NONE)

    def test_content_failure_with_pending_start_reply_no_cleanup(self):
        h=Host(); h.ack(); h.ack(); h.send()
        with self.assertRaises(BridgeFault): h.bridge.content_failed('early image rejected')
        with self.assertRaises(RuntimeError): h.bridge.request_cleanup()

    def test_hard_transport_failure_overrides_cleanup_advice(self):
        h=Host(); h.ack(); h.backend.scripts['write'].append(WriteResult(0))
        with self.assertRaises(BridgeFault): h.send()
        self.assertEqual(h.bridge.state.cleanup_advice,'external-recovery-required')
        with self.assertRaises(RuntimeError): h.bridge.request_cleanup()

    def test_cleanup_error_retains_first_and_latest(self):
        h=Host(); h.ack(); h.send()
        with self.assertRaises(BridgeFault): h.receive(frame(7,status=9))
        first=h.bridge.failure; h.bridge.request_cleanup()
        h.backend.scripts['write'].append(WriteResult(7))
        with self.assertRaises(BridgeFault): h.send()
        self.assertIs(h.bridge.failure,first)
        self.assertIsNot(h.bridge.latest_failure,first)
        self.assertEqual(h.bridge.state.scanner_ownership,Ownership.HELD)

    def test_local_close_failure_does_not_rewrite_protocol_success(self):
        h=Host(); h.page(); h.end(); h.ack()
        h.backend.scripts['close'].append(CloseResult(False,error='close'))
        with self.assertRaises(BridgeFault): h.bridge.close_local(100)
        self.assertEqual(h.bridge.state.phase,Phase.DONE)
        self.assertEqual(h.bridge.state.outcome,Outcome.PROTOCOL_COMPLETE)
        self.assertEqual(h.bridge.state.scanner_ownership,Ownership.NONE)
        self.assertEqual(h.bridge.state.local_lease,Lease.HELD)
        self.assertTrue(h.bridge.state.hard_stopped)

    def test_close_done_idempotent_and_no_protocol_send(self):
        h=Host(); h.bridge.cancel()
        self.assertTrue(h.bridge.close_local(100)); self.assertFalse(h.bridge.close_local(100))
        self.assertEqual(len(h.calls('close')),1); self.assertFalse(h.calls('write'))


class SessionBoundaryAPITests(unittest.TestCase):
    def test_inactive_deadlines_none(self):
        s=ScanSession(SETTINGS)
        self.assertIsNone(s.next_deadline_ms); self.assertIsNone(s.last_time_ms)
        self.assertFalse(s.send_pending)
        i=s.begin(0); self.assertTrue(s.send_pending)
        s.request_cancel(0); s.record_send(i.ticket,SendResult.NOT_SENT,0)
        self.assertIsNone(s.next_deadline_ms)

    def test_transport_ack_without_prior_send_not_ownership(self):
        s=ScanSession(SETTINGS); s.begin(0)
        with self.assertRaises(SessionError): s.transport_failed(0,completed_frame=frame(0))
        self.assertEqual(s.ownership,Ownership.NONE)

    def test_invalid_fault_evidence_does_not_mutate(self):
        s=ScanSession(SETTINGS); s.begin(0)
        with self.assertRaises(TypeError): s.transport_failed(0,completed_frame=b'bad')
        self.assertEqual(s.phase,Phase.LOCKING)


class DemoTests(unittest.TestCase):
    def test_normal_pipeline(self):
        from driver_reimplementation.scanner_bridge_demo import normal_demo
        r=normal_demo()
        self.assertEqual(r['mock_commands'],[0,7,2,1])
        self.assertEqual(r['rows'],2)
        self.assertEqual(r['scanner_ownership'],'none')
        self.assertEqual(r['local_lease'],'none')
        self.assertFalse(r['hard_stopped'])

    def test_cancel_pipeline(self):
        from driver_reimplementation.scanner_bridge_demo import cancel_demo
        r=cancel_demo()
        self.assertEqual(r['mock_commands'],[0,7,2,3,1])
        self.assertEqual(r['partial_source_hex'],'616263')
        self.assertEqual(r['drained_image_hex'],'58')
        self.assertFalse(r['image_complete'])

    def test_late_release_pipeline(self):
        from driver_reimplementation.scanner_bridge_demo import late_release_demo
        r=late_release_demo()
        self.assertEqual(r['outcome'],'failed')
        self.assertEqual(r['scanner_ownership'],'none')
        self.assertEqual(r['local_lease'],'none')
        self.assertTrue(r['hard_stopped'])

    def test_seeded_fragmentation_pipeline(self):
        import random
        from driver_reimplementation.scanner_bridge_demo import normal_demo
        expected=normal_demo()['source_sha256']
        for seed in range(25):
            with self.subTest(seed=seed):
                rng=random.Random(seed)
                r=normal_demo([rng.randrange(18) for _ in range(2000)])
                self.assertEqual(r['source_sha256'],expected)
                self.assertEqual(r['pixel_hex'],['616263','646566'])


if __name__=='__main__': unittest.main()
