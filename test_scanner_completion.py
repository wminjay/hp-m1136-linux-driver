"""Synthetic host-transfer completion tests, not native memory-safety proof."""
import unittest
from dataclasses import replace
from driver_reimplementation.scanner_completion import CallTicket,Completion,CancelReply,RecoveryError
from driver_reimplementation.scanner_completion_simulation import CompletionBackend
from driver_reimplementation.scanner_transport import (
    BoundedChannel,Policy,Lease,ReadResult,WriteResult,ClaimResult,CloseResult,TransportFault,
)
from driver_reimplementation.scanner_transport_simulation import ManualClock,ScriptedBackend,Step
from driver_reimplementation.scanner_bridge import ScanBridge,BridgeFault
from driver_reimplementation.scanner_session import Phase,Ownership,Outcome
from driver_reimplementation.scanner_settings import ScanJobSettings
from driver_reimplementation.scanner_wire import Frame,WireHeader,MAGIC


def packet(op=0): return Frame(WireHeader((MAGIC,op,0,0,0,0,0,0)),b'')


def opened(*,policy=Policy(),**kwargs):
    clock=ManualClock(); backend=CompletionBackend(clock,**kwargs)
    channel=BoundedChannel(backend,clock,policy=policy,recovery=True)
    channel.claim(100)
    return channel,backend,clock


def pending_write(*,policy=Policy(),writes=None,**kwargs):
    c,b,t=opened(policy=policy,writes=[WriteResult(1,settled=False,error='pending')] if writes is None else writes,**kwargs)
    try: c.write_segments((b'abcdef',),100)
    except TransportFault: pass
    else: raise AssertionError('Expected failed pending write')
    return c,b,t


def calls(b,name): return [e for e in b.events if e[0]==name]


class OptInAndTicketTests(unittest.TestCase):
    def test_opt_in_is_explicit(self):
        clock=ManualClock(); b=CompletionBackend(clock,writes=[WriteResult(0,settled=False)])
        c=BoundedChannel(b,clock); c.claim(100)
        with self.assertRaises(TransportFault): c.write_segments((b'x',),100)
        self.assertIsNone(c.pending_io); self.assertFalse(calls(b,'bind'))
        with self.assertRaises(ValueError): c.reap_pending(None,100)

    def test_missing_capability_rejected(self):
        clock=ManualClock()
        with self.assertRaises(TypeError): BoundedChannel(ScriptedBackend(clock),clock,recovery=True)

    def test_nonboolean_opt_in_rejected(self):
        clock=ManualClock()
        with self.assertRaises(TypeError): BoundedChannel(CompletionBackend(clock),clock,recovery=1)

    def test_ticket_binds_exact_write_and_handle(self):
        c,b,t=pending_write(); token=c.pending_io
        self.assertEqual(token.kind,'write'); self.assertEqual(token.limit,6)
        self.assertIs(token.handle,b.handle); self.assertIs(token.outgoing,c.retained_write)
        self.assertEqual([e[0] for e in b.events],['claim','bind','write'])

    def test_equal_copy_not_current_ticket(self):
        c,b,t=pending_write()
        with self.assertRaises(ValueError): c.reap_pending(replace(c.pending_io),100)
        self.assertFalse(calls(b,'reap'))

    def test_cross_channel_ticket_rejected(self):
        a,ab,at=pending_write(); b,bb,bt=pending_write()
        with self.assertRaises(ValueError): a.request_transfer_cancel(b.pending_io,100)
        self.assertFalse(calls(ab,'host-cancel'))

    def test_normal_settled_calls_leave_no_pending_ticket(self):
        c,b,t=opened(incoming=packet().to_wire())
        c.write_segments((b'x',),100); self.assertIsNone(c.pending_io)
        c.read_frame(100); self.assertIsNone(c.pending_io)
        self.assertTrue(c.usable)

    def test_two_segments_use_distinct_tokens(self):
        c,b,t=opened(writes=[WriteResult(1),WriteResult(0,settled=False)])
        tokens=[]; bind=b.bind_call
        def record(token): tokens.append(token); bind(token)
        b.bind_call=record
        with self.assertRaises(TransportFault): c.write_segments((b'a',b'b'),100)
        self.assertEqual(len(tokens),2); self.assertIsNot(tokens[0],tokens[1])
        self.assertIs(c.pending_io,tokens[1])
        with self.assertRaises(ValueError): c.reap_pending(tokens[0],100)

    def test_bind_exception_still_has_identifiable_attempt(self):
        c,b,t=pending_write(bindings=[OSError('bind')],completions=[WriteResult(0,error='not-submitted')])
        self.assertFalse(calls(b,'write')); self.assertIsNotNone(c.pending_io)
        self.assertTrue(c.reap_pending(c.pending_io,100).completed)
        self.assertTrue(c.close(100))

    def test_unknown_claim_not_recoverable_as_transfer(self):
        t=ManualClock(); b=CompletionBackend(t,claims=[ClaimResult(None,None,settled=False)])
        c=BoundedChannel(b,t,recovery=True)
        with self.assertRaises(TransportFault): c.claim(100)
        self.assertIsNone(c.pending_io)
        with self.assertRaises(ValueError): c.reap_pending(None,100)
        with self.assertRaises(RuntimeError): c.close(100)

    def test_unknown_close_not_recoverable_as_transfer(self):
        c,b,t=opened(closes=[CloseResult(None,settled=False)])
        with self.assertRaises(TransportFault): c.close(100)
        self.assertIsNone(c.pending_io)
        with self.assertRaises(ValueError): c.reap_pending(None,100)
        self.assertEqual(c.lease,Lease.UNKNOWN)


class CancellationTests(unittest.TestCase):
    def test_accepted_cancel_is_not_completion(self):
        c,b,t=pending_write(); token=c.pending_io
        self.assertTrue(c.request_transfer_cancel(token,100).accepted)
        self.assertTrue(c.possibly_inflight); self.assertEqual(c.retained_write,b'abcdef')
        with self.assertRaises(RuntimeError): c.close(100)
        self.assertFalse(calls(b,'close'))

    def test_cancel_does_not_send_scanner_cancel_packet(self):
        c,b,t=pending_write(); before=list(calls(b,'write'))
        c.request_transfer_cancel(c.pending_io,100)
        self.assertEqual(calls(b,'write'),before)
        self.assertEqual(len(calls(b,'host-cancel')),1)

    def test_cancel_single_attempt(self):
        c,b,t=pending_write(); token=c.pending_io
        c.request_transfer_cancel(token,100)
        with self.assertRaises(RuntimeError): c.request_transfer_cancel(token,100)
        self.assertEqual(len(calls(b,'host-cancel')),1)

    def test_cancel_rejection_can_still_reap_natural_completion(self):
        c,b,t=pending_write(completions=[WriteResult(6)])
        b.scripts['cancel'].append(CancelReply(c.pending_io,False,error='already-finishing'))
        with self.assertRaises(RecoveryError): c.request_transfer_cancel(c.pending_io,100)
        self.assertTrue(c.reap_pending(c.pending_io,100).completed)
        self.assertTrue(c.close(100))

    def test_cancel_exception_does_not_clear_pending(self):
        c,b,t=pending_write(cancels=[OSError('native-cancel')],completions=[WriteResult(6)])
        with self.assertRaises(RecoveryError): c.request_transfer_cancel(c.pending_io,100)
        self.assertTrue(c.possibly_inflight)
        self.assertTrue(c.reap_pending(c.pending_io,100).completed)

    def test_foreign_cancel_reply_rejected(self):
        c,b,t=pending_write(); token=c.pending_io
        b.scripts['cancel'].append(CancelReply(replace(token),True))
        with self.assertRaises(RecoveryError): c.request_transfer_cancel(token,100)
        self.assertIs(c.pending_io,token)

    def test_bad_cancel_metadata_rejected(self):
        for value in (1,None,'yes'):
            with self.subTest(value=value):
                c,b,t=pending_write(); b.scripts['cancel'].append(CancelReply(c.pending_io,value))
                with self.assertRaises(RecoveryError): c.request_transfer_cancel(c.pending_io,100)
                self.assertTrue(c.possibly_inflight)

    def test_cancel_keyboard_interrupt_propagates(self):
        c,b,t=pending_write(cancels=[KeyboardInterrupt()])
        with self.assertRaises(KeyboardInterrupt): c.request_transfer_cancel(c.pending_io,100)
        self.assertTrue(c.possibly_inflight)
        with self.assertRaises(RuntimeError): c.request_transfer_cancel(c.pending_io,100)

    def test_late_cancel_acceptance_not_completion(self):
        c,b,t=pending_write(); token=c.pending_io
        b.scripts['cancel'].append(Step(CancelReply(token,True),10))
        with self.assertRaises(RecoveryError) as e: c.request_transfer_cancel(token,10)
        self.assertTrue(e.exception.candidate.accepted)
        self.assertTrue(c.possibly_inflight)


class CompletionTests(unittest.TestCase):
    def test_pending_observation_keeps_buffer(self):
        c,b,t=pending_write(); token=c.pending_io
        r=c.reap_pending(token,100)
        self.assertFalse(r.completed); self.assertIsNone(r.final)
        self.assertIs(c.retained_write,token.outgoing)
        self.assertTrue(c.possibly_inflight)

    def test_confirmed_completion_allows_close_not_resume(self):
        c,b,t=pending_write(completions=[WriteResult(4,error='cancelled')]); token=c.pending_io
        c.request_transfer_cancel(token,100)
        r=c.reap_pending(token,100)
        self.assertTrue(r.completed); self.assertEqual(r.initial.count,1); self.assertEqual(r.final.count,4)
        self.assertEqual(r.final.error,'cancelled'); self.assertFalse(c.possibly_inflight)
        self.assertIsNone(c.retained_write); self.assertIsNone(c.pending_io); self.assertFalse(c.usable)
        with self.assertRaises(RuntimeError): c.write_segments((b'new',),100)
        self.assertTrue(c.close(100)); self.assertEqual(c.lease,Lease.NONE)

    def test_completion_does_not_require_cancel_request(self):
        c,b,t=pending_write(completions=[WriteResult(6)])
        self.assertTrue(c.reap_pending(c.pending_io,100).completed)
        self.assertFalse(calls(b,'host-cancel'))

    def test_exceptional_write_can_be_reaped(self):
        c,b,t=pending_write(writes=[OSError('uncertain')],completions=[WriteResult(0,error='not-submitted')])
        r=c.reap_pending(c.pending_io,100)
        self.assertIsNone(r.initial); self.assertEqual(r.final.count,0)
        self.assertTrue(c.close(100))

    def test_interrupted_write_can_be_reaped(self):
        c,b,t=opened(writes=[KeyboardInterrupt()],completions=[WriteResult(2,error='cancelled')])
        with self.assertRaises(KeyboardInterrupt): c.write_segments((b'abc',),100)
        self.assertTrue(c.reap_pending(c.pending_io,100).completed)
        self.assertFalse(c.usable)

    def test_unknown_count_final_preserved_not_zero(self):
        c,b,t=pending_write(writes=[WriteResult(None,settled=False)],completions=[WriteResult(None,error='unknown-count')])
        r=c.reap_pending(c.pending_io,100)
        self.assertTrue(r.completed); self.assertIsNone(r.final.count)

    def test_cumulative_read_not_delta(self):
        c,b,t=opened(reads=[ReadResult(b'ab',settled=False)],completions=[ReadResult(b'abcd',error='cancelled')])
        with self.assertRaises(TransportFault) as e: c.read_frame(100)
        r=c.reap_pending(c.pending_io,100)
        self.assertEqual(e.exception.received,b'ab')
        self.assertEqual(r.initial.data,b'ab'); self.assertEqual(r.final.data,b'abcd')
        self.assertEqual(len(calls(b,'read')),1)

    def test_complete_late_read_is_not_automatically_reparsed(self):
        raw=packet().to_wire()
        c,b,t=opened(reads=[ReadResult(raw,settled=False)],completions=[ReadResult(raw)])
        with self.assertRaises(TransportFault) as e: c.read_frame(100)
        self.assertIsNone(e.exception.completed_frame)
        r=c.reap_pending(c.pending_io,100)
        self.assertEqual(r.final.data,raw)
        self.assertFalse(c.usable); self.assertTrue(c.close(100))

    def test_malformed_protocol_can_still_be_host_complete(self):
        c,b,t=opened(reads=[ReadResult(b'X'*32,settled=False)],completions=[ReadResult(b'X'*32)])
        with self.assertRaises(TransportFault): c.read_frame(100)
        self.assertTrue(c.reap_pending(c.pending_io,100).completed)
        self.assertTrue(c.close(100))

    def test_foreign_completion_not_confirmation(self):
        c,b,t=pending_write(); token=c.pending_io
        b.scripts['reap'].append(Completion(replace(token),WriteResult(6)))
        with self.assertRaises(RecoveryError): c.reap_pending(token,100)
        self.assertIs(c.pending_io,token); self.assertTrue(c.possibly_inflight)

    def test_stale_ticket_after_completion_rejected(self):
        c,b,t=pending_write(completions=[WriteResult(6)]); token=c.pending_io
        c.reap_pending(token,100)
        for call in (lambda:c.reap_pending(token,100),lambda:c.request_transfer_cancel(token,100)):
            with self.assertRaises(ValueError): call()
        self.assertEqual(len(calls(b,'reap')),1)

    def test_wrong_result_kind_or_shape_rejected(self):
        for result in (ReadResult(b'x'),True,WriteResult(7),WriteResult(-1),WriteResult(True),WriteResult(6,settled=False)):
            with self.subTest(result=result):
                c,b,t=pending_write(); token=c.pending_io
                b.scripts['reap'].append(Completion(token,result))
                with self.assertRaises(RecoveryError): c.reap_pending(token,100)
                self.assertTrue(c.possibly_inflight); self.assertIs(c.retained_write,token.outgoing)

    def test_read_over_limit_or_nonbytes_rejected(self):
        for result in (ReadResult(b'x'*33),ReadResult(bytearray(b'ab')),ReadResult(b'ab',eof=True)):
            c,b,t=opened(reads=[ReadResult(b'ab',settled=False)],completions=[result])
            with self.assertRaises(TransportFault): c.read_frame(100)
            with self.assertRaises(RecoveryError): c.reap_pending(c.pending_io,100)
            self.assertTrue(c.possibly_inflight)

    def test_write_count_cannot_go_backwards_or_become_unknown(self):
        for result in (WriteResult(0),WriteResult(None)):
            c,b,t=pending_write(completions=[result])
            with self.assertRaises(RecoveryError): c.reap_pending(c.pending_io,100)
            self.assertTrue(c.possibly_inflight)

    def test_read_snapshot_cannot_be_rewritten(self):
        c,b,t=opened(reads=[ReadResult(b'ab',settled=False)],completions=[ReadResult(b'axcd')])
        with self.assertRaises(TransportFault): c.read_frame(100)
        with self.assertRaises(RecoveryError) as e: c.reap_pending(c.pending_io,100)
        self.assertEqual(e.exception.candidate.result.data,b'axcd')
        self.assertTrue(c.possibly_inflight)

    def test_reap_exception_preserves_pending_and_budget(self):
        c,b,t=pending_write(completions=[OSError('observation'),WriteResult(6)])
        with self.assertRaises(RecoveryError): c.reap_pending(c.pending_io,100)
        self.assertTrue(c.possibly_inflight)
        self.assertTrue(c.reap_pending(c.pending_io,100).completed)
        self.assertEqual(len(calls(b,'write')),1)

    def test_reap_keyboard_interrupt_preserves_pending(self):
        c,b,t=pending_write(completions=[KeyboardInterrupt(),WriteResult(6)])
        with self.assertRaises(KeyboardInterrupt): c.reap_pending(c.pending_io,100)
        self.assertTrue(c.possibly_inflight)
        self.assertTrue(c.reap_pending(c.pending_io,100).completed)


class BudgetAndReentrancyTests(unittest.TestCase):
    def test_reap_call_budget_bounds_frozen_clock(self):
        c,b,t=pending_write(policy=Policy(reap_calls=2)); token=c.pending_io
        self.assertFalse(c.reap_pending(token,100).completed)
        self.assertFalse(c.reap_pending(token,100).completed)
        with self.assertRaises(RecoveryError): c.reap_pending(token,100)
        self.assertEqual(len(calls(b,'reap')),2)
        self.assertTrue(c.possibly_inflight)

    def test_recovery_deadline_cannot_extend(self):
        c,b,t=pending_write(); token=c.pending_io
        c.reap_pending(token,10)
        with self.assertRaises(ValueError): c.reap_pending(token,11)
        with self.assertRaises(ValueError): c.request_transfer_cancel(token,11)
        self.assertEqual(len(calls(b,'reap')),1)

    def test_cancel_and_reap_share_budget(self):
        c,b,t=pending_write(completions=[WriteResult(6)]); token=c.pending_io
        b.scripts['cancel'].append(Step(CancelReply(token,True),3))
        c.request_transfer_cancel(token,10); c.reap_pending(token,10)
        self.assertEqual(calls(b,'host-cancel')[0][2],10)
        self.assertEqual(calls(b,'reap')[0][2],7)

    def test_expired_budget_no_callback(self):
        c,b,t=pending_write()
        with self.assertRaises(RecoveryError): c.reap_pending(c.pending_io,0)
        self.assertFalse(calls(b,'reap'))

    def test_late_completion_retains_quiescence_fact(self):
        c,b,t=pending_write(completions=[Step(WriteResult(6),10)])
        with self.assertRaises(RecoveryError) as e: c.reap_pending(c.pending_io,10)
        self.assertTrue(e.exception.receipt.completed)
        self.assertFalse(c.possibly_inflight); self.assertIsNone(c.retained_write)
        self.assertTrue(c.close(20))

    def test_late_pending_report_does_not_release(self):
        c,b,t=pending_write(completions=[Step(None,10)])
        with self.assertRaises(RecoveryError) as e: c.reap_pending(c.pending_io,10)
        self.assertFalse(e.exception.receipt.completed)
        self.assertTrue(c.possibly_inflight)
        with self.assertRaises(RuntimeError): c.close(20)

    def test_bad_clock_after_completion_does_not_undo_quiescence(self):
        c,b,t=pending_write(completions=[Step(WriteResult(6,error='cancelled'),-1)])
        with self.assertRaises(RecoveryError) as e: c.reap_pending(c.pending_io,10)
        self.assertTrue(e.exception.receipt.completed)
        self.assertEqual(e.exception.cause.backend_error,'cancelled')
        self.assertFalse(c.possibly_inflight)
        t.value=0; self.assertTrue(c.close(10))

    def test_bad_clock_before_reap_does_not_call_provider(self):
        c,b,t=pending_write(); t.value=-1
        with self.assertRaises(RecoveryError): c.reap_pending(c.pending_io,10)
        self.assertFalse(calls(b,'reap'))
        self.assertTrue(c.possibly_inflight)

    def test_positive_timeout_clamped(self):
        c,b,t=pending_write(policy=Policy(call_ms=3))
        c.reap_pending(c.pending_io,100)
        self.assertEqual(calls(b,'reap')[0][2],3)

    def test_reentrant_reap_during_initial_write_denied(self):
        c,b,t=opened(writes=[WriteResult(0,settled=False)])
        original=b.write
        def write(*args):
            with self.assertRaises(RuntimeError): c.reap_pending(c.pending_io,100)
            return original(*args)
        b.write=write
        with self.assertRaises(TransportFault): c.write_segments((b'abcdef',),100)
        self.assertFalse(calls(b,'reap'))

    def test_reentrant_close_and_reap_denied_in_completion_callback(self):
        c,b,t=pending_write(completions=[WriteResult(6)]); original=b.reap_call
        def reap(token,timeout):
            with self.assertRaises(RuntimeError): c.close(100)
            with self.assertRaises(RuntimeError): c.reap_pending(token,100)
            return original(token,timeout)
        b.reap_call=reap
        self.assertTrue(c.reap_pending(c.pending_io,100).completed)
        self.assertFalse(calls(b,'close'))

    def test_invalid_reap_policy(self):
        for value in (0,True,1025):
            with self.assertRaises(ValueError): Policy(reap_calls=value)


class BridgeTests(unittest.TestCase):
    def bridge(self,**scripts):
        t=ManualClock(); b=CompletionBackend(t,**scripts)
        bridge=ScanBridge(ScanJobSettings(tuple(range(25))),b,t,recovery=True)
        bridge.begin()
        return bridge,b,t

    def test_recovery_is_teardown_not_protocol_revival(self):
        s,b,t=self.bridge(writes=[WriteResult(0,settled=False)],completions=[WriteResult(0,error='cancelled')])
        with self.assertRaises(BridgeFault): s.send(s.intent,packet().header)
        first=s.failure; token=s.pending_io
        s.request_transfer_cancel(token,100); self.assertTrue(s.reap_pending(token,100).completed)
        self.assertTrue(s.close_local(100))
        self.assertEqual(s.state.phase,Phase.FAILED); self.assertEqual(s.state.outcome,Outcome.FAILED)
        self.assertEqual(s.state.scanner_ownership,Ownership.POSSIBLE)
        self.assertEqual(s.state.local_lease,Lease.NONE); self.assertTrue(s.state.hard_stopped)
        self.assertIs(s.failure,first)
        with self.assertRaises(RuntimeError): s.request_cleanup()
        self.assertEqual(len(calls(b,'write')),1)

    def test_bridge_read_completion_evidence_not_replayed(self):
        raw=packet().to_wire()
        s,b,t=self.bridge(reads=[ReadResult(raw,settled=False)],completions=[ReadResult(raw)])
        s.send(s.intent,packet().header)
        with self.assertRaises(BridgeFault): s.poll()
        r=s.reap_pending(s.pending_io,100)
        self.assertEqual(r.final.data,raw)
        self.assertEqual(s.state.scanner_ownership,Ownership.POSSIBLE)
        self.assertIsNone(s.intent); self.assertTrue(s.state.hard_stopped)

    def test_bridge_requires_prior_hard_stop(self):
        s,b,t=self.bridge()
        for call in (lambda:s.reap_pending(None,100),lambda:s.request_transfer_cancel(None,100)):
            with self.assertRaises(RuntimeError): call()
        self.assertFalse(calls(b,'reap')); self.assertFalse(calls(b,'host-cancel'))

    def test_bridge_interrupted_transfer_retains_first_failure(self):
        s,b,t=self.bridge(writes=[KeyboardInterrupt()],completions=[WriteResult(3,error='cancelled')])
        with self.assertRaises(KeyboardInterrupt): s.send(s.intent,packet().header)
        first=s.failure
        self.assertTrue(s.reap_pending(s.pending_io,100).completed)
        s.close_local(100)
        self.assertIs(s.failure,first); self.assertEqual(s.state.scanner_ownership,Ownership.POSSIBLE)

    def test_bridge_recovery_failure_does_not_hide_initial_failure(self):
        s,b,t=self.bridge(writes=[WriteResult(0,settled=False)],completions=[OSError('reap')])
        with self.assertRaises(BridgeFault): s.send(s.intent,packet().header)
        first=s.failure
        with self.assertRaises(BridgeFault) as e: s.reap_pending(s.pending_io,100)
        self.assertIsInstance(e.exception.source,RecoveryError)
        self.assertIs(s.failure,first); self.assertIsNot(s.latest_failure,first)
        self.assertTrue(s.state.possibly_inflight)


class DemoTests(unittest.TestCase):
    def test_cancel_then_complete(self):
        from driver_reimplementation.scanner_completion_demo import cancelled_transfer_demo
        r=cancelled_transfer_demo()
        self.assertEqual(r['mock_call_counts'],{'write':1,'read':0,'host-cancel':1,'reap':2,'close':1})
        self.assertEqual(r['scanner_ownership'],'possible')
        self.assertEqual(r['local_lease'],'none'); self.assertEqual(r['outcome'],'failed')

    def test_never_complete_stays_quarantined(self):
        from driver_reimplementation.scanner_completion_demo import never_completed_demo
        r=never_completed_demo()
        self.assertTrue(r['possibly_inflight']); self.assertEqual(r['mock_call_counts']['close'],0)
        self.assertEqual(r['retained_ticket_bytes'],32)

    def test_late_bytes_not_appended_or_replayed(self):
        from driver_reimplementation.scanner_completion_demo import late_read_demo
        r=late_read_demo()
        self.assertEqual(r['initial_bytes'],32); self.assertEqual(r['final_cumulative_bytes'],32)
        self.assertEqual(r['scanner_ownership'],'possible'); self.assertEqual(r['outcome'],'failed')


if __name__=='__main__': unittest.main()
