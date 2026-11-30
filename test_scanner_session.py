"""Synthetic transaction observations only; no native code or device I/O."""
import unittest
from dataclasses import FrozenInstanceError
from driver_reimplementation.scanner_settings import ScanJobSettings
from driver_reimplementation.scanner_wire import MAGIC, Frame, WireHeader, ImageDataHeader
from driver_reimplementation.scanner_session import (
    ScanSession,Limits,Operation,Phase,Ownership,Outcome,SendResult,SessionError,
)

SETTINGS=ScanJobSettings(tuple(range(25)))  # NOT device defaults or a valid hardware request.


def frame(op,payload=b'',status=0):
    return Frame(WireHeader((MAGIC,op,123,456,status,len(payload),789,1000)),payload)


def event(op):
    if op==9: return frame(9,SETTINGS.to_wire())
    if op==5: return frame(5,ImageDataHeader((6,0,0,1,3,4)).to_wire()+b'abcX')
    return frame(op)


def sent(s,now=0):
    s.record_send(s.intent.ticket,SendResult.FULL,now)


def ack(s,op,now=0):
    assert s.intent.operation==op
    sent(s,now)
    return s.receive(frame(op),now)


def active(limits=Limits()):
    s=ScanSession(SETTINGS,limits=limits); s.begin(0)
    for op in (0,7,2): ack(s,op)
    return s


def ending(s,now=0):
    for op in (9,10,11,5,14,13,12): s.receive(event(op),now)


class ConstructionTests(unittest.TestCase):
    def test_explicit_template_required(self):
        for obj in (None,b'\0'*100,tuple(range(25))):
            with self.subTest(obj=type(obj)),self.assertRaises(TypeError): ScanSession(obj)

    def test_limits_type(self):
        with self.assertRaises(TypeError): ScanSession(SETTINGS,limits={})

    def test_time_limit_bounds(self):
        for name in ('command_ms','idle_ms','total_ms'):
            for value in (True,0,-1,1.0,3_600_001):
                with self.subTest(name=name,value=value),self.assertRaises(ValueError): Limits(**{name:value})

    def test_budget_bounds(self):
        for name,value in (('frames',0),('frames',1_000_001),('payload_bytes',-1),
                           ('payload_bytes',1024**3+1),('drain_frames',-1),('drain_bytes',-1)):
            with self.subTest(name=name),self.assertRaises(ValueError): Limits(**{name:value})

    def test_limit_immutable(self):
        p=Limits()
        with self.assertRaises(FrozenInstanceError): p.frames=0

    def test_initial_no_actions(self):
        s=ScanSession(SETTINGS)
        self.assertEqual(s.phase,Phase.NEW); self.assertIsNone(s.intent)
        self.assertEqual(s.ownership,Ownership.NONE); self.assertIsNone(s.outcome)

    def test_begin_only_once(self):
        s=ScanSession(SETTINGS); s.begin(0)
        with self.assertRaises(RuntimeError): s.begin(1)

    def test_deadline_headroom_and_last_valid_timestamp(self):
        s=ScanSession(SETTINGS,limits=Limits(total_ms=2))
        with self.assertRaises(ValueError): s.begin(2**63-2)
        self.assertEqual(s.phase,Phase.NEW); self.assertIsNone(s.intent)
        s.begin(2**63-3)
        self.assertEqual(s.intent.deadline_ms,2**63-1)
        with self.assertRaises(SessionError): s.tick(2**63-1)

    def test_invalid_clock_types(self):
        for value in (True,-1,1.5,2**63):
            s=ScanSession(SETTINGS)
            with self.subTest(value=value),self.assertRaises(ValueError): s.begin(value)
            self.assertEqual(s.phase,Phase.NEW)


class NormalFlowTests(unittest.TestCase):
    def test_first_image_window_starts_at_page_event_before_start_ack(self):
        s=ScanSession(SETTINGS,limits=Limits(first_image_ms=90_000))
        s.begin(0)
        ack(s,0); ack(s,7); sent(s)
        for op in (9,10,11):
            s.receive(event(op),10_000)
        self.assertEqual(s.next_deadline_ms,30_000)
        self.assertIsNone(s.first_image_read_ms)
        s.receive(frame(2),20_000)
        self.assertEqual(s.next_deadline_ms,100_000)
        self.assertEqual(s.first_image_read_ms,90_000)
        s.receive(event(5),60_000)
        self.assertEqual(s.next_deadline_ms,90_000)
        self.assertIsNone(s.first_image_read_ms)

    def test_command_sequence_and_template(self):
        s=ScanSession(SETTINGS); original=SETTINGS.to_wire(); s.begin(0)
        self.assertEqual((s.intent.operation,s.intent.payload),(Operation.LOCK,b''))
        ack(s,0)
        self.assertEqual(s.intent.payload,original)
        self.assertEqual(s.ownership,Ownership.HELD)
        ack(s,7); ack(s,2)
        self.assertEqual(s.phase,Phase.SCANNING); self.assertIsNone(s.intent)
        ending(s); self.assertEqual(s.intent.operation,Operation.RELEASE)
        self.assertEqual(s.ownership,Ownership.HELD)
        ack(s,1)
        self.assertEqual((s.phase,s.outcome,s.ownership),(Phase.DONE,Outcome.PROTOCOL_COMPLETE,Ownership.NONE))
        self.assertEqual(SETTINGS.to_wire(),original)

    def test_reading_intent_does_not_resend_or_change_ticket(self):
        s=ScanSession(SETTINGS); first=s.begin(0)
        for _ in range(100): self.assertIs(s.intent,first)
        self.assertEqual(s.intent.ticket,1)

    def test_ticket_is_not_wire_id(self):
        s=ScanSession(SETTINGS); s.begin(0); sent(s)
        # Nonzero opaque header words are preserved, not compared with local ticket.
        f=frame(0); d=s.receive(f,0)
        self.assertIs(d.frame,f); self.assertEqual(d.frame.header.words[2],123)
        self.assertEqual(s.intent.ticket,2)

    def test_events_before_start_ack(self):
        s=ScanSession(SETTINGS); s.begin(0); ack(s,0); ack(s,7); sent(s)
        ending(s)
        self.assertEqual(s.phase,Phase.STARTING)
        self.assertEqual(s.intent.operation,Operation.START)
        s.receive(frame(2),0)
        self.assertEqual(s.intent.operation,Operation.RELEASE)
        ack(s,1)

    def test_job_settings_returned_separately(self):
        s=active(); other=ScanJobSettings(tuple(reversed(range(25))))
        s.receive(frame(9,other.to_wire()),0)
        self.assertEqual(s.reported_settings,other)
        self.assertNotEqual(s.reported_settings,SETTINGS)

    def test_image_delivery_keeps_original_frame(self):
        s=active()
        for op in (9,10,11): s.receive(event(op),0)
        f=event(5); result=s.receive(f,0)
        self.assertEqual(result.kind,'image'); self.assertIs(result.frame,f)

    def test_no_image_does_not_claim_pixel_validation(self):
        s=active()
        for op in (9,10,11,14,13,12): s.receive(event(op),0)
        ack(s,1)
        self.assertEqual(s.outcome,Outcome.PROTOCOL_COMPLETE)
        self.assertIn('not-pixel-validation',s.outcome.value)

    def test_end_page_is_not_end_job(self):
        s=active()
        for op in (9,10,11,5,14): s.receive(event(op),0)
        self.assertIsNone(s.outcome); self.assertIsNone(s.intent)
        self.assertEqual(s.phase,Phase.SCANNING)
        with self.assertRaises(SessionError): s.transport_failed(1)
        self.assertEqual(s.ownership,Ownership.HELD)

    def test_end_job_is_not_release_ack(self):
        s=active(); ending(s)
        self.assertEqual(s.phase,Phase.RELEASING)
        self.assertNotEqual(s.ownership,Ownership.NONE)

    def test_done_session_not_reusable(self):
        s=active(); ending(s); ack(s,1)
        for call in (lambda:s.begin(1),lambda:s.receive(frame(1),1),lambda:s.tick(1),lambda:s.request_cancel(1)):
            with self.assertRaises(RuntimeError): call()

    def test_second_sheet_rejected(self):
        s=active()
        for op in (9,10,11,14,13): s.receive(event(op),0)
        with self.assertRaises(SessionError): s.receive(event(10),0)

    def test_order_violation_does_not_advance_native_style(self):
        s=active(); s.receive(event(9),0)
        with self.assertRaises(SessionError): s.receive(event(11),0)
        self.assertEqual(s.event_stage,'job')
        self.assertEqual(s.phase,Phase.FAILED)

    def test_duplicate_job_start_rejected(self):
        s=active(); s.receive(event(9),0)
        with self.assertRaises(SessionError): s.receive(event(9),0)

    def test_empty_job_outside_selected_profile(self):
        s=active(); s.receive(event(9),0)
        with self.assertRaises(SessionError): s.receive(event(12),0)


class CancellationTests(unittest.TestCase):
    def test_cancel_then_separate_release(self):
        s=active(); s.request_cancel(1)
        self.assertEqual(s.intent.operation,Operation.CANCEL)
        ack(s,3,1)
        self.assertEqual(s.ownership,Ownership.HELD)
        self.assertEqual(s.intent.operation,Operation.RELEASE)
        ack(s,1,1)
        self.assertEqual((s.outcome,s.ownership),(Outcome.CANCELLED,Ownership.NONE))

    def test_abort_alternative_cancel_confirmation(self):
        s=active(); s.request_cancel(0); sent(s)
        self.assertEqual(s.receive(event(4),0).kind,'abort')
        self.assertEqual(s.intent.operation,Operation.RELEASE)
        ack(s,1); self.assertEqual(s.outcome,Outcome.CANCELLED)

    def test_unsolicited_abort_not_success(self):
        s=active(); s.receive(event(4),0); ack(s,1)
        self.assertEqual(s.outcome,Outcome.ABORTED)

    def test_abort_before_start_ack_is_deferred(self):
        s=ScanSession(SETTINGS); s.begin(0); ack(s,0); ack(s,7); sent(s)
        s.receive(event(4),0)
        self.assertEqual(s.intent.operation,Operation.START)
        self.assertEqual(s.outcome,Outcome.ABORTED)
        s.receive(frame(2),0); ack(s,1)
        self.assertEqual(s.outcome,Outcome.ABORTED)

    def test_cancel_while_lock_pending_does_not_set_settings(self):
        s=ScanSession(SETTINGS); s.begin(0); sent(s); s.request_cancel(0)
        s.receive(frame(0),0)
        self.assertEqual(s.intent.operation,Operation.RELEASE)
        ack(s,1); self.assertEqual(s.outcome,Outcome.CANCELLED)

    def test_cancel_while_set_pending_does_not_start(self):
        s=ScanSession(SETTINGS); s.begin(0); ack(s,0); sent(s); s.request_cancel(0)
        s.receive(frame(7),0)
        self.assertEqual(s.intent.operation,Operation.RELEASE)

    def test_cancel_while_start_pending_waits_for_ack(self):
        s=ScanSession(SETTINGS); s.begin(0); ack(s,0); ack(s,7); sent(s); ticket=s.intent.ticket
        s.request_cancel(0); self.assertEqual(s.intent.ticket,ticket)
        s.receive(frame(2),0)
        self.assertEqual(s.intent.operation,Operation.CANCEL)

    def test_withdraw_confirmed_unsent_lock(self):
        s=ScanSession(SETTINGS); s.begin(0); s.request_cancel(0)
        s.record_send(s.intent.ticket,SendResult.NOT_SENT,0)
        self.assertEqual((s.phase,s.outcome,s.ownership),(Phase.DONE,Outcome.CANCELLED,Ownership.NONE))
        self.assertIsNone(s.intent); self.assertIsNone(s.failure)

    def test_withdraw_confirmed_unsent_set_or_start(self):
        for op in (7,2):
            with self.subTest(op=op):
                s=ScanSession(SETTINGS); s.begin(0); ack(s,0)
                if op==2: ack(s,7)
                s.request_cancel(0); s.record_send(s.intent.ticket,SendResult.NOT_SENT,0)
                self.assertEqual(s.intent.operation,Operation.RELEASE)
                ack(s,1); self.assertEqual(s.outcome,Outcome.CANCELLED)

    def test_repeated_cancel_does_not_extend_deadline(self):
        s=active(); self.assertTrue(s.request_cancel(1)); intent=s.intent
        self.assertFalse(s.request_cancel(2)); self.assertIs(s.intent,intent)

    def test_cancel_after_end_job_too_late(self):
        s=active(); ending(s)
        self.assertFalse(s.request_cancel(1))
        self.assertEqual(s.outcome,Outcome.PROTOCOL_COMPLETE)

    def test_cancel_after_early_end_job_does_not_override_outcome(self):
        s=ScanSession(SETTINGS); s.begin(0); ack(s,0); ack(s,7); sent(s); ending(s)
        self.assertFalse(s.request_cancel(1))
        s.receive(frame(2),1); ack(s,1,1)
        self.assertEqual(s.outcome,Outcome.PROTOCOL_COMPLETE)

    def test_inflight_image_preserved_but_not_delivered_as_success(self):
        s=active(); s.request_cancel(0); sent(s); f=event(5)
        d=s.receive(f,0)
        self.assertEqual(d.kind,'drained'); self.assertIs(d.frame,f)
        self.assertEqual(s.counters['drain_bytes'],28)
        ack_frame=frame(3); s.receive(ack_frame,0); ack(s,1)

    def test_end_job_during_cancel_not_cancel_ack(self):
        s=active(); s.request_cancel(0); sent(s)
        s.receive(event(12),0)
        self.assertEqual(s.phase,Phase.CANCELLING)
        self.assertEqual(s.intent.operation,Operation.CANCEL)
        s.receive(frame(3),0); ack(s,1)
        self.assertEqual(s.outcome,Outcome.CANCELLED)

    def test_cancel_nonzero_status_not_silently_ignored(self):
        s=active(); s.request_cancel(0); sent(s)
        with self.assertRaises(SessionError): s.receive(frame(3,status=7),0)
        self.assertEqual(s.failure.status,7)
        self.assertEqual(s.cleanup_advice,'external-recovery-required')

    def test_cancel_drain_frame_limit(self):
        s=active(Limits(drain_frames=1)); s.request_cancel(0); sent(s)
        s.receive(event(10),0)
        with self.assertRaises(SessionError): s.receive(event(11),0)
        self.assertEqual(s.counters['drain_frames'],1)
        self.assertEqual(s.ownership,Ownership.HELD)

    def test_cancel_drain_byte_limit(self):
        s=active(Limits(drain_bytes=27)); s.request_cancel(0); sent(s)
        with self.assertRaises(SessionError): s.receive(event(5),0)
        self.assertEqual(s.counters['drain_bytes'],0)

    def test_cancel_drain_validates_subheader(self):
        s=active(); s.request_cancel(0); sent(s)
        with self.assertRaises(SessionError): s.receive(frame(5,b'bad'),0)


class FailureAndTimeTests(unittest.TestCase):
    def test_confirmed_unsent_lock_not_owned(self):
        s=ScanSession(SETTINGS); s.begin(0)
        with self.assertRaises(SessionError): s.record_send(s.intent.ticket,'not-sent',0)
        self.assertEqual(s.ownership,Ownership.NONE)
        with self.assertRaises(RuntimeError): s.request_cleanup(0)

    def test_uncertain_lock_no_blind_release(self):
        s=ScanSession(SETTINGS); s.begin(0)
        with self.assertRaises(SessionError): s.record_send(s.intent.ticket,'uncertain-or-partial',0)
        self.assertEqual(s.ownership,Ownership.POSSIBLE)
        self.assertEqual(s.cleanup_advice,'ownership-uncertain-no-blind-release')
        with self.assertRaises(RuntimeError): s.request_cleanup(0)

    def test_lock_rejection_does_not_guess_status_semantics(self):
        s=ScanSession(SETTINGS); s.begin(0); sent(s)
        with self.assertRaises(SessionError): s.receive(frame(0,status=0xffffffff),0)
        self.assertEqual(s.ownership,Ownership.POSSIBLE)
        self.assertEqual(s.failure.status,0xffffffff)

    def test_set_rejection_explicit_release(self):
        s=ScanSession(SETTINGS); s.begin(0); ack(s,0); sent(s)
        with self.assertRaises(SessionError): s.receive(frame(7,status=23),0)
        self.assertIsNone(s.intent); self.assertEqual(s.cleanup_advice,'explicit-release')
        first=s.failure; s.request_cleanup(0); ack(s,1)
        self.assertEqual(s.outcome,Outcome.FAILED); self.assertEqual(s.ownership,Ownership.NONE)
        self.assertIs(s.failure,first)

    def test_start_rejection_keeps_possible_job_until_cancel(self):
        s=ScanSession(SETTINGS); s.begin(0); ack(s,0); ack(s,7); sent(s)
        with self.assertRaises(SessionError): s.receive(frame(2,status=42),0)
        self.assertEqual(s.cleanup_advice,'explicit-cancel-then-release')
        s.request_cleanup(0); ack(s,3); ack(s,1)
        self.assertEqual((s.outcome,s.ownership),(Outcome.FAILED,Ownership.NONE))

    def test_unsent_start_failure_only_needs_release(self):
        s=ScanSession(SETTINGS); s.begin(0); ack(s,0); ack(s,7)
        with self.assertRaises(SessionError): s.record_send(s.intent.ticket,'not-sent',0)
        self.assertEqual(s.cleanup_advice,'explicit-release')
        s.request_cleanup(0); ack(s,1)

    def test_content_failure_explicit_cancel_release(self):
        s=active()
        with self.assertRaises(SessionError): s.content_failed('short final row',0)
        self.assertEqual(s.cleanup_advice,'explicit-cancel-then-release')
        s.request_cleanup(0); sent(s)
        self.assertEqual(s.receive(event(5),0).kind,'drained')
        s.receive(frame(3),0); ack(s,1)
        self.assertEqual(s.outcome,Outcome.FAILED)

    def test_transport_error_not_cleanup_on_unknown_stream(self):
        s=active()
        with self.assertRaises(SessionError): s.transport_failed(0)
        self.assertEqual(s.ownership,Ownership.HELD)
        with self.assertRaises(RuntimeError): s.request_cleanup(0)

    def test_release_failure_not_free(self):
        s=active(); ending(s); sent(s)
        with self.assertRaises(SessionError): s.receive(frame(1,status=9),0)
        self.assertEqual(s.ownership,Ownership.HELD)
        with self.assertRaises(RuntimeError): s.request_cleanup(0)

    def test_cleanup_failure_preserves_first_and_latest(self):
        s=active(Limits(command_ms=10))
        with self.assertRaises(SessionError): s.content_failed('bad row',0)
        first=s.failure; s.request_cleanup(0); sent(s)
        with self.assertRaises(SessionError) as caught: s.tick(10)
        self.assertIs(s.failure,first)
        self.assertIsNot(s.latest_failure,first)
        self.assertIs(caught.exception.failure,s.latest_failure)
        self.assertEqual(s.outcome,Outcome.FAILED)

    def test_no_cleanup_after_total_deadline(self):
        s=active(Limits(total_ms=10))
        with self.assertRaises(SessionError): s.content_failed('bad row',0)
        with self.assertRaises(RuntimeError): s.request_cleanup(10)
        self.assertIsNone(s.intent)

    def test_late_send_records_possible_effect(self):
        s=ScanSession(SETTINGS,limits=Limits(command_ms=10)); s.begin(0)
        with self.assertRaises(SessionError): s.record_send(s.intent.ticket,'full',10)
        self.assertEqual(s.ownership,Ownership.POSSIBLE)

    def test_late_lock_ack_confirms_owned_but_no_next_intent(self):
        s=ScanSession(SETTINGS,limits=Limits(command_ms=10)); s.begin(0); sent(s)
        with self.assertRaises(SessionError): s.receive(frame(0),10)
        self.assertEqual(s.ownership,Ownership.HELD); self.assertIsNone(s.intent)
        self.assertEqual(s.failure.operation,0)

    def test_late_release_ack_confirms_release_not_success(self):
        s=active(Limits(command_ms=10)); ending(s); sent(s)
        with self.assertRaises(SessionError): s.receive(frame(1),10)
        self.assertEqual(s.ownership,Ownership.NONE)
        self.assertEqual(s.outcome,Outcome.FAILED)

    def test_control_deadline_not_extended_by_events(self):
        s=ScanSession(SETTINGS,limits=Limits(command_ms=10)); s.begin(0); ack(s,0); ack(s,7); sent(s)
        s.receive(event(9),9)
        with self.assertRaises(SessionError): s.tick(10)
        self.assertEqual(s.phase,Phase.FAILED)

    def test_idle_timeout_exact_boundary(self):
        s=active(Limits(idle_ms=10))
        s.tick(9)
        with self.assertRaises(SessionError): s.tick(10)

    def test_valid_event_refreshes_idle_not_total(self):
        s=active(Limits(idle_ms=10,total_ms=15))
        s.receive(event(9),9); s.tick(14)
        with self.assertRaisesRegex(SessionError,'Overall'): s.receive(event(10),15)

    def test_zero_time_flood_bounded_by_frames(self):
        s=active(Limits(frames=6)); s.receive(event(9),0); s.receive(event(10),0); s.receive(event(11),0)
        with self.assertRaisesRegex(SessionError,'budget'): s.receive(event(5),0)

    def test_payload_budget(self):
        s=active(Limits(payload_bytes=99))
        with self.assertRaises(SessionError): s.receive(event(9),0)
        self.assertEqual(s.counters['payload_bytes'],0)

    def test_backwards_clock_rejected_without_poisoning(self):
        s=active(); s.tick(10)
        with self.assertRaises(ValueError): s.tick(9)
        self.assertEqual(s.phase,Phase.SCANNING)
        s.receive(event(9),10)

    def test_repeated_tick_not_keepalive_or_new_intent(self):
        s=active()
        for n in range(10): s.tick(n)
        self.assertIsNone(s.intent); self.assertEqual(s.counters['frames'],3)


class InvalidInputTests(unittest.TestCase):
    def test_ack_before_send_not_accepted(self):
        s=ScanSession(SETTINGS); s.begin(0)
        with self.assertRaises(SessionError): s.receive(frame(0),0)
        self.assertEqual(s.ownership,Ownership.NONE)

    def test_ticket_rejects_stale_and_bool(self):
        s=ScanSession(SETTINGS); s.begin(0)
        for ticket in (True,0,99):
            with self.assertRaises(ValueError): s.record_send(ticket,'full',0)
        ack(s,0)
        with self.assertRaises(ValueError): s.record_send(1,'full',0)

    def test_duplicate_send_confirmation(self):
        s=ScanSession(SETTINGS); s.begin(0); ticket=s.intent.ticket; sent(s)
        with self.assertRaises(ValueError): s.record_send(ticket,'full',0)

    def test_wrong_ack_not_retried(self):
        s=ScanSession(SETTINGS); s.begin(0); sent(s)
        with self.assertRaises(SessionError): s.receive(frame(7),0)
        self.assertIsNone(s.intent); self.assertEqual(s.ownership,Ownership.POSSIBLE)

    def test_settings_ack_nonempty_rejected(self):
        s=ScanSession(SETTINGS); s.begin(0); ack(s,0); sent(s)
        with self.assertRaises(SessionError): s.receive(frame(7,b'bad'),0)

    def test_short_job_settings(self):
        s=active()
        with self.assertRaises(SessionError): s.receive(frame(9,b'\0'*99),0)

    def test_nonempty_boundary_event(self):
        s=active(); s.receive(event(9),0)
        with self.assertRaises(SessionError): s.receive(frame(10,b'bad'),0)

    def test_short_image_subheader(self):
        s=active()
        for op in (9,10,11): s.receive(event(op),0)
        with self.assertRaises(SessionError): s.receive(frame(5,b'bad'),0)

    def test_unknown_reset_defaults_and_adf_not_accepted(self):
        for op in (6,8,15,21,24,0xffffffff):
            s=active()
            with self.subTest(op=op),self.assertRaises(SessionError): s.receive(frame(op),0)
            self.assertIsNone(s.intent)

    def test_nonzero_event_status(self):
        s=active()
        with self.assertRaises(SessionError): s.receive(frame(9,SETTINGS.to_wire(),status=4),0)
        self.assertEqual(s.failure.status,4)

    def test_bad_types_do_not_consume_frames(self):
        s=active()
        with self.assertRaises(TypeError): s.receive(b'raw',0)
        self.assertEqual(s.counters['frames'],3)
        s.receive(event(9),0)

    def test_counters_are_copy_not_alias(self):
        s=active(); c=s.counters; c['frames']=0
        self.assertEqual(s.counters['frames'],3)

    def test_bounded_content_reason(self):
        s=active()
        for text in ('','x'*257,None):
            with self.subTest(text=type(text)),self.assertRaises(ValueError): s.content_failed(text,0)
        self.assertEqual(s.phase,Phase.SCANNING)

    def test_failed_instance_no_continuation(self):
        s=active()
        with self.assertRaises(SessionError): s.transport_failed(0)
        for call in (lambda:s.receive(frame(1),0),lambda:s.tick(0),lambda:s.begin(0)):
            with self.assertRaises(RuntimeError): call()


if __name__=='__main__':
    unittest.main()
