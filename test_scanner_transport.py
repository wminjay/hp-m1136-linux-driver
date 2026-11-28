"""All backends and transfer observations are synthetic, not USB tests."""
import unittest
from driver_reimplementation.scanner_transport import (
    BoundedChannel,Policy,ClaimResult,ReadResult,WriteResult,CloseResult,Lease,
    TransportFault,intent_segments,MAX_TIME,
)
from driver_reimplementation.scanner_transport_simulation import ManualClock,ScriptedBackend,Step
from driver_reimplementation.scanner_wire import Frame,WireHeader,MAGIC,MAX_FEED
from driver_reimplementation.scanner_session import ScanSession,Intent,Operation,SendResult,SessionError,Ownership,Limits
from driver_reimplementation.scanner_settings import ScanJobSettings


def packet(op=5,payload=b'payload'):
    return Frame(WireHeader((MAGIC,op,11,22,0,len(payload),33,44)),payload)


def opened(*,policy=Policy(),**kwargs):
    clock=ManualClock(); backend=ScriptedBackend(clock,**kwargs)
    channel=BoundedChannel(backend,clock,policy=policy); channel.claim(100)
    return channel,backend,clock


def writes(backend): return [e for e in backend.events if e[0]=='write']
def reads(backend): return [e for e in backend.events if e[0]=='read']


class LeaseTests(unittest.TestCase):
    def test_claim_and_explicit_close_once(self):
        c,b,t=opened()
        self.assertEqual(c.lease,Lease.HELD)
        self.assertTrue(c.close(100)); self.assertEqual(c.lease,Lease.NONE)
        self.assertFalse(c.close(100))
        self.assertEqual([e[0] for e in b.events],['claim','close'])

    def test_no_reclaim(self):
        c,b,t=opened(); c.close(100)
        with self.assertRaises(RuntimeError): c.claim(100)

    def test_claim_definite_failure_no_close(self):
        t=ManualClock(); b=ScriptedBackend(t,claims=[ClaimResult(None,False,error='busy')]); c=BoundedChannel(b,t)
        with self.assertRaises(TransportFault) as error: c.claim(100)
        self.assertEqual(error.exception.backend_error,'busy')
        self.assertEqual(c.lease,Lease.NONE); self.assertFalse(c.close(100))
        self.assertEqual(len(b.events),1)

    def test_claim_exception_unknown(self):
        t=ManualClock(); b=ScriptedBackend(t,claims=[OSError('boom')]); c=BoundedChannel(b,t)
        with self.assertRaises(TransportFault): c.claim(100)
        self.assertEqual(c.lease,Lease.UNKNOWN)
        with self.assertRaises(RuntimeError): c.close(100)

    def test_claim_unknown_result(self):
        t=ManualClock(); b=ScriptedBackend(t,claims=[ClaimResult(None,None)]); c=BoundedChannel(b,t)
        with self.assertRaises(TransportFault): c.claim(100)
        self.assertEqual(c.lease,Lease.UNKNOWN)

    def test_claim_false_but_unsettled_not_none(self):
        t=ManualClock(); b=ScriptedBackend(t,claims=[ClaimResult(None,False,settled=False)]); c=BoundedChannel(b,t)
        with self.assertRaises(TransportFault): c.claim(100)
        self.assertEqual(c.lease,Lease.UNKNOWN)
        with self.assertRaises(RuntimeError): c.close(100)

    def test_invalid_claim_accounting(self):
        for result in (None,ClaimResult(None,True),ClaimResult(object(),False),ClaimResult(None,0)):
            with self.subTest(result=result):
                t=ManualClock(); b=ScriptedBackend(t,claims=[result]); c=BoundedChannel(b,t)
                with self.assertRaises(TransportFault): c.claim(100)
                self.assertEqual(c.lease,Lease.UNKNOWN)

    def test_late_claim_known_handle_still_needs_close(self):
        t=ManualClock(); b=ScriptedBackend(t); b.scripts['claim'].append(Step(ClaimResult(b.handle,True),10))
        c=BoundedChannel(b,t)
        with self.assertRaises(TransportFault): c.claim(10)
        self.assertEqual(c.lease,Lease.HELD); self.assertFalse(c.usable)
        self.assertTrue(c.close(20)); self.assertEqual(c.lease,Lease.NONE)

    def test_claim_expired_no_backend_call(self):
        t=ManualClock(5); b=ScriptedBackend(t); c=BoundedChannel(b,t)
        with self.assertRaises(TransportFault): c.claim(5)
        self.assertEqual(b.events,[]); self.assertEqual(c.lease,Lease.NONE)

    def test_close_failure_not_released_or_retried(self):
        c,b,t=opened(closes=[CloseResult(False,error='release-failed')])
        with self.assertRaises(TransportFault): c.close(100)
        self.assertEqual(c.lease,Lease.HELD)
        with self.assertRaises(RuntimeError): c.close(100)
        self.assertEqual(sum(e[0]=='close' for e in b.events),1)

    def test_close_exception_unknown(self):
        c,b,t=opened(closes=[OSError('close')])
        with self.assertRaises(TransportFault): c.close(100)
        self.assertEqual(c.lease,Lease.UNKNOWN); self.assertTrue(c.possibly_inflight)

    def test_close_unsettled_not_confirmed(self):
        c,b,t=opened(closes=[CloseResult(True,settled=False)])
        with self.assertRaises(TransportFault): c.close(100)
        self.assertEqual(c.lease,Lease.UNKNOWN)

    def test_late_close_keeps_release_fact(self):
        c,b,t=opened(closes=[Step(CloseResult(True),10)])
        with self.assertRaises(TransportFault): c.close(10)
        self.assertEqual(c.lease,Lease.NONE); self.assertFalse(c.close(20))

    def test_close_error_with_known_release(self):
        c,b,t=opened(closes=[CloseResult(True,error='cleanup-warning')])
        with self.assertRaises(TransportFault) as e: c.close(10)
        self.assertEqual(e.exception.backend_error,'cleanup-warning')
        self.assertEqual(c.lease,Lease.NONE)

    def test_close_no_budget_no_callback(self):
        c,b,t=opened()
        with self.assertRaises(TransportFault): c.close(0)
        self.assertEqual(c.lease,Lease.HELD)
        self.assertTrue(c.close(10))


class ReadTests(unittest.TestCase):
    def test_arbitrary_short_reads(self):
        f=packet(); c,b,t=opened(incoming=f.to_wire(),read_sizes=[1,2,3,4,5,6,7]*10)
        self.assertEqual(c.read_frame(100),f)
        self.assertTrue(c.usable)

    def test_every_split_point(self):
        f=packet(); raw=f.to_wire()
        for n in range(1,len(raw)):
            with self.subTest(n=n):
                sizes=([n,32-n] if n<32 else [32,n-32] if n>32 else [32])
                c,b,t=opened(incoming=raw,read_sizes=sizes)
                self.assertEqual(c.read_frame(100),f)

    def test_byte_at_a_time(self):
        f=packet(payload=bytes(range(100)))
        c,b,t=opened(incoming=f.to_wire(),policy=Policy(chunk=1))
        self.assertEqual(c.read_frame(100),f)
        self.assertEqual(len(reads(b)),132)

    def test_no_read_ahead_into_next_frame(self):
        a=packet(0,b''); z=packet(9,b'Z'*100)
        c,b,t=opened(incoming=a.to_wire()+z.to_wire())
        self.assertEqual(c.read_frame(100),a)
        self.assertEqual(b.offset,32)
        self.assertEqual(c.read_frame(100),z)

    def test_zero_read_not_eof(self):
        f=packet(); c,b,t=opened(incoming=f.to_wire(),read_sizes=[0,0,7])
        self.assertEqual(c.read_frame(100),f)
        self.assertEqual(len(reads(b)),5)

    def test_zero_budget_exact(self):
        c,b,t=opened(incoming=packet().to_wire(),read_sizes=[0,0,0],policy=Policy(zero_reads=2))
        with self.assertRaisesRegex(TransportFault,'Zero-progress'): c.read_frame(100)
        self.assertEqual(len(reads(b)),3)
        self.assertFalse(c.possibly_inflight); self.assertTrue(c.close(100))

    def test_positive_progress_resets_zero_streak(self):
        f=packet(0,b'')
        c,b,t=opened(incoming=f.to_wire(),read_sizes=[0,1]*32,policy=Policy(zero_reads=1))
        self.assertEqual(c.read_frame(100),f)

    def test_frozen_clock_call_budget(self):
        c,b,t=opened(incoming=packet().to_wire(),policy=Policy(chunk=1,read_calls=3))
        with self.assertRaises(TransportFault) as e: c.read_frame(100)
        self.assertEqual(e.exception.received,packet().to_wire()[:3])
        self.assertEqual(len(reads(b)),3)

    def test_explicit_empty_eof_is_fault_not_job_success(self):
        c,b,t=opened()
        with self.assertRaises(TransportFault) as e: c.read_frame(100)
        self.assertEqual(e.exception.received,b''); self.assertIsNone(e.exception.completed_frame)

    def test_eof_partial_header_preserved(self):
        c,b,t=opened(incoming=packet().to_wire()[:17])
        with self.assertRaises(TransportFault) as e: c.read_frame(100)
        self.assertEqual(len(e.exception.received),17)

    def test_eof_partial_payload_preserved(self):
        raw=packet(payload=b'123456').to_wire(); c,b,t=opened(incoming=raw[:-2])
        with self.assertRaises(TransportFault) as e: c.read_frame(100)
        self.assertEqual(e.exception.received,raw[:-2])

    def test_error_with_bytes_retained(self):
        c,b,t=opened(reads=[ReadResult(b'abc',error='timeout-with-data')])
        with self.assertRaises(TransportFault) as e: c.read_frame(100)
        self.assertEqual(e.exception.received,b'abc')
        self.assertEqual(e.exception.backend_error,'timeout-with-data')
        self.assertFalse(c.possibly_inflight)

    def test_late_complete_ack_evidence_not_success(self):
        f=packet(1,b''); c,b,t=opened(reads=[Step(ReadResult(f.to_wire()),10)])
        with self.assertRaises(TransportFault) as e: c.read_frame(10)
        self.assertEqual(e.exception.completed_frame,f)
        self.assertEqual(e.exception.received,f.to_wire())

    def test_error_with_complete_frame_preserves_evidence(self):
        f=packet(1,b''); c,b,t=opened(reads=[ReadResult(f.to_wire(),error='native-error')])
        with self.assertRaises(TransportFault) as e: c.read_frame(100)
        self.assertEqual(e.exception.completed_frame,f)

    def test_unsettled_complete_bytes_not_confirmation(self):
        f=packet(1,b''); c,b,t=opened(reads=[ReadResult(f.to_wire(),settled=False)])
        with self.assertRaises(TransportFault) as e: c.read_frame(100)
        self.assertIsNone(e.exception.completed_frame)
        self.assertEqual(e.exception.received,f.to_wire())
        with self.assertRaises(RuntimeError): c.close(100)

    def test_read_exception_quarantines(self):
        c,b,t=opened(reads=[OSError('fail')])
        with self.assertRaises(TransportFault): c.read_frame(100)
        self.assertTrue(c.possibly_inflight)
        with self.assertRaises(RuntimeError): c.close(100)

    def test_oversized_read_not_accepted(self):
        c,b,t=opened(reads=[ReadResult(b'A'*33)])
        with self.assertRaises(TransportFault) as e: c.read_frame(100)
        self.assertEqual(e.exception.received,b'A'*33)
        self.assertFalse(e.exception.evidence_truncated)

    def test_hostile_return_evidence_capped(self):
        c,b,t=opened(reads=[ReadResult(b'A'*(MAX_FEED+1))])
        with self.assertRaises(TransportFault) as e: c.read_frame(100)
        self.assertEqual(len(e.exception.received),MAX_FEED)
        self.assertTrue(e.exception.evidence_truncated)

    def test_malformed_magic_preserved(self):
        c,b,t=opened(incoming=b'X'*32)
        with self.assertRaises(TransportFault) as e: c.read_frame(100)
        self.assertEqual(e.exception.received,b'X'*32)
        self.assertTrue(c.close(100))

    def test_malformed_frame_does_not_hide_backend_error(self):
        c,b,t=opened(reads=[ReadResult(b'X'*32,error='native-read-error')])
        with self.assertRaises(TransportFault) as e: c.read_frame(100)
        self.assertEqual(e.exception.backend_error,'native-read-error')
        self.assertEqual(e.exception.received,b'X'*32)

    def test_payload_cap_checked_before_payload_read(self):
        f=packet(payload=b'12345'); c,b,t=opened(incoming=f.to_wire(),policy=Policy(max_payload=4))
        with self.assertRaises(TransportFault): c.read_frame(100)
        self.assertEqual(b.offset,32); self.assertEqual(len(reads(b)),1)

    def test_invalid_read_results(self):
        for result in (None,ReadResult(bytearray(b'a')),ReadResult(b'a',eof=True),ReadResult(b'',settled=1)):
            with self.subTest(result=result):
                c,b,t=opened(reads=[result])
                with self.assertRaises(TransportFault): c.read_frame(100)
                self.assertFalse(c.usable)

    def test_read_deadline_not_extended_by_progress(self):
        c,b,t=opened(reads=[Step(ReadResult(b'A'),3),Step(ReadResult(b'B'),3)],policy=Policy(chunk=1))
        with self.assertRaises(TransportFault) as e: c.read_frame(5)
        self.assertEqual(e.exception.received,b'AB')
        self.assertEqual([x[2] for x in reads(b)],[5,2])


class WriteTests(unittest.TestCase):
    def test_full_two_segments(self):
        c,b,t=opened(); r=c.write_segments((b'A'*32,b'B'*100),100)
        self.assertEqual((r.outcome,r.confirmed_bytes,r.calls,r.segments_completed),(SendResult.FULL,132,2,2))
        self.assertEqual([x[1] for x in writes(b)],[b'A'*32,b'B'*100])

    def test_short_write_no_suffix_or_payload(self):
        c,b,t=opened(writes=[WriteResult(7)])
        with self.assertRaises(TransportFault) as e: c.write_segments((b'A'*32,b'B'*100),100)
        self.assertEqual(e.exception.receipt.outcome,SendResult.UNCERTAIN)
        self.assertEqual(e.exception.receipt.confirmed_bytes,7)
        self.assertEqual(len(writes(b)),1); self.assertTrue(c.close(100))

    def test_zero_known_write_not_sent(self):
        c,b,t=opened(writes=[WriteResult(0)])
        with self.assertRaises(TransportFault) as e: c.write_segments((b'abc',),100)
        self.assertEqual(e.exception.receipt.outcome,SendResult.NOT_SENT)
        self.assertEqual(len(writes(b)),1)

    def test_header_sent_payload_not_sent_is_partial_command(self):
        c,b,t=opened(writes=[WriteResult(32),WriteResult(0,error='io')])
        with self.assertRaises(TransportFault) as e: c.write_segments((b'A'*32,b'B'*100),100)
        self.assertEqual(e.exception.receipt.confirmed_bytes,32)
        self.assertEqual(e.exception.receipt.outcome,SendResult.UNCERTAIN)

    def test_unknown_count_not_zero(self):
        c,b,t=opened(writes=[WriteResult(None,error='unknown-count')])
        with self.assertRaises(TransportFault) as e: c.write_segments((b'abc',),100)
        self.assertEqual(e.exception.receipt.outcome,SendResult.UNCERTAIN)

    def test_unsettled_zero_write_is_uncertain_and_pinned(self):
        c,b,t=opened(writes=[WriteResult(0,settled=False,error='timeout')])
        data=b'abc'
        with self.assertRaises(TransportFault) as e: c.write_segments((data,),100)
        self.assertEqual(e.exception.receipt.outcome,SendResult.UNCERTAIN)
        self.assertIs(c.retained_write,data)
        with self.assertRaises(RuntimeError): c.close(100)
        self.assertFalse(any(x[0]=='close' for x in b.events))

    def test_exception_keeps_buffer_and_possible_effect(self):
        c,b,t=opened(writes=[OSError('maybe-submitted')])
        with self.assertRaises(TransportFault) as e: c.write_segments((b'abc',),100)
        self.assertEqual(e.exception.receipt.outcome,SendResult.UNCERTAIN)
        self.assertEqual(c.retained_write,b'abc')

    def test_keyboard_interrupt_not_swallowed_or_freed(self):
        c,b,t=opened(writes=[KeyboardInterrupt()])
        with self.assertRaises(KeyboardInterrupt): c.write_segments((b'abc',),100)
        self.assertTrue(c.possibly_inflight)
        with self.assertRaises(RuntimeError): c.close(100)

    def test_known_full_but_backend_error_preserves_count(self):
        c,b,t=opened(writes=[WriteResult(3,error='native-error')])
        with self.assertRaises(TransportFault) as e: c.write_segments((b'abc',),100)
        self.assertEqual(e.exception.receipt.outcome,SendResult.FULL)
        self.assertEqual(e.exception.backend_error,'native-error')
        self.assertFalse(c.usable)

    def test_late_full_write_still_records_effects(self):
        c,b,t=opened(writes=[Step(WriteResult(3),10)])
        with self.assertRaises(TransportFault) as e: c.write_segments((b'abc',),10)
        self.assertEqual(e.exception.receipt.outcome,SendResult.FULL)
        self.assertEqual(e.exception.at_ms,10)

    def test_deadline_covers_header_and_payload(self):
        c,b,t=opened(writes=[Step(WriteResult(32),10)])
        with self.assertRaises(TransportFault) as e: c.write_segments((b'A'*32,b'B'*100),10)
        self.assertEqual(len(writes(b)),1)
        self.assertEqual(e.exception.receipt.outcome,SendResult.UNCERTAIN)

    def test_remaining_timeout_shrinks(self):
        c,b,t=opened(writes=[Step(WriteResult(1),3),WriteResult(1)])
        c.write_segments((b'a',b'b'),10)
        self.assertEqual([x[2] for x in writes(b)],[10,7])

    def test_no_budget_means_not_sent(self):
        c,b,t=opened()
        with self.assertRaises(TransportFault) as e: c.write_segments((b'x',),0)
        self.assertEqual(e.exception.receipt.outcome,SendResult.NOT_SENT)
        self.assertFalse(writes(b))

    def test_invalid_write_accounting_quarantines(self):
        for result in (None,WriteResult(True),WriteResult(-1),WriteResult(4),WriteResult(0,settled=1)):
            with self.subTest(result=result):
                c,b,t=opened(writes=[result])
                with self.assertRaises(TransportFault) as e: c.write_segments((b'abc',),100)
                self.assertEqual(e.exception.receipt.outcome,SendResult.UNCERTAIN)
                self.assertTrue(c.possibly_inflight)

    def test_invalid_segments_before_io(self):
        c,b,t=opened()
        for segments in ((),(b'',),[b'x'],(bytearray(b'x'),),(b'x',)*3,(b'x'*(MAX_FEED+1),)):
            with self.subTest(segments=type(segments)),self.assertRaises(ValueError): c.write_segments(segments,100)
        self.assertEqual(writes(b),[]); self.assertTrue(c.usable)

    def test_faulted_channel_blocks_more_operations(self):
        c,b,t=opened(writes=[WriteResult(0)])
        with self.assertRaises(TransportFault): c.write_segments((b'abc',),100)
        for call in (lambda:c.read_frame(100),lambda:c.write_segments((b'abc',),100)):
            with self.assertRaises(RuntimeError): call()

    def test_clock_failure_after_full_write_keeps_count(self):
        c,b,t=opened(writes=[Step(WriteResult(3),-1)])
        with self.assertRaises(TransportFault) as e: c.write_segments((b'abc',),100)
        self.assertEqual(e.exception.receipt.outcome,SendResult.FULL)
        self.assertEqual(e.exception.at_ms,0)


class IntegrationAndPolicyTests(unittest.TestCase):
    def test_explicit_header_unknown_words_preserved(self):
        intent=Intent(9,Operation.LOCK,b'',100)
        h=packet(0,b'').header
        self.assertEqual(intent_segments(intent,h),(h.to_wire(),))
        self.assertEqual(WireHeader.from_wire(intent_segments(intent,h)[0]).words[2],11)

    def test_settings_header_and_body_separate(self):
        payload=bytes(range(100)); intent=Intent(1,Operation.SET,payload,100)
        h=packet(7,payload).header
        parts=intent_segments(intent,h)
        self.assertEqual(tuple(map(len,parts)),(32,100)); self.assertEqual(parts[1],payload)

    def test_mismatched_header_rejected_before_io(self):
        i=Intent(1,Operation.LOCK,b'',100)
        for h in (packet(1,b'').header,packet(0,b'x').header,WireHeader((MAGIC,0,0,0,1,0,0,0))):
            with self.assertRaises(ValueError): intent_segments(i,h)

    def test_reset_and_wrong_payload_not_allowed(self):
        for i in (Intent(1,21,b'',100),Intent(1,Operation.SET,b'bad',100),Intent(1,Operation.LOCK,b'bad',100)):
            with self.assertRaises(ValueError): intent_segments(i,packet(int(i.operation),i.payload).header)

    def test_bool_or_float_operation_not_an_enum(self):
        for op in (False,0.0):
            with self.assertRaises(ValueError): intent_segments(Intent(1,op,b'',100),packet(0,b'').header)

    def test_no_default_header_or_intent(self):
        with self.assertRaises(TypeError): intent_segments(None,packet().header)
        with self.assertRaises(TypeError): intent_segments(Intent(1,Operation.LOCK,b'',100),None)

    def test_partial_lock_then_local_close_does_not_release_scanner(self):
        c,b,t=opened(writes=[WriteResult(7)])
        s=ScanSession(ScanJobSettings(tuple(range(25)))); i=s.begin(0)
        with self.assertRaises(TransportFault) as e: c.write_segments(intent_segments(i,packet(0,b'').header),100)
        with self.assertRaises(SessionError): s.record_send(i.ticket,e.exception.receipt.outcome,c.now_ms)
        c.close(100)
        self.assertEqual(c.lease,Lease.NONE)
        self.assertEqual(s.ownership,Ownership.POSSIBLE)

    def test_late_frame_can_preserve_session_ownership_fact(self):
        f=packet(0,b''); c,b,t=opened(reads=[Step(ReadResult(f.to_wire()),10)])
        s=ScanSession(ScanJobSettings(tuple(range(25))),limits=Limits(command_ms=10)); i=s.begin(0)
        r=c.write_segments(intent_segments(i,f.header),10)
        s.record_send(i.ticket,r.outcome,c.now_ms)
        with self.assertRaises(TransportFault) as e: c.read_frame(10)
        with self.assertRaises(SessionError): s.receive(e.exception.completed_frame,e.exception.at_ms)
        self.assertEqual(s.ownership,Ownership.HELD); self.assertIsNone(s.intent)
        c.close(20); self.assertEqual(s.ownership,Ownership.HELD)

    def test_known_lock_survives_eof_and_local_close(self):
        c,b,t=opened(incoming=packet(0,b'').to_wire())
        s=ScanSession(ScanJobSettings(tuple(range(25)))); i=s.begin(0)
        r=c.write_segments(intent_segments(i,packet(0,b'').header),100)
        s.record_send(i.ticket,r.outcome,c.now_ms); s.receive(c.read_frame(100),c.now_ms)
        with self.assertRaises(TransportFault): c.read_frame(100)
        with self.assertRaises(SessionError): s.transport_failed(c.now_ms)
        c.close(100)
        self.assertEqual(s.ownership,Ownership.HELD)

    def test_timeout_clamped_and_never_zero(self):
        c,b,t=opened(policy=Policy(call_ms=7))
        c.write_segments((b'x',),MAX_TIME)
        self.assertEqual(b.events[0],('claim',7)); self.assertEqual(writes(b)[0][2],7)

    def test_policy_limits(self):
        for name,value in (('chunk',0),('chunk',MAX_FEED+1),('max_payload',-1),('read_calls',0),
                           ('zero_reads',-1),('call_ms',0),('call_ms',True)):
            with self.subTest(name=name),self.assertRaises(ValueError): Policy(**{name:value})

    def test_invalid_deadline_does_not_call_backend(self):
        c,b,t=opened()
        for value in (True,-1,1.0,MAX_TIME+1):
            with self.assertRaises(ValueError): c.write_segments((b'x',),value)
        self.assertEqual(writes(b),[])

    def test_invalid_clock_before_claim(self):
        for value in (True,-1,1.0):
            t=ManualClock(value); b=ScriptedBackend(t); c=BoundedChannel(b,t)
            with self.assertRaises(TransportFault): c.claim(100)
            self.assertEqual(b.events,[])

    def test_secondary_clock_error_preserves_backend_error(self):
        for op in ('claim','read','write','close'):
            with self.subTest(op=op):
                t=ManualClock(); b=ScriptedBackend(t); c=BoundedChannel(b,t)
                if op!='claim': c.claim(100)
                result={'claim':ClaimResult(b.handle,True,error='native'),
                        'read':ReadResult(packet(0,b'').to_wire(),error='native'),
                        'write':WriteResult(3,error='native'),
                        'close':CloseResult(True,error='native')}[op]
                b.scripts[op].append(Step(result,-1))
                call={'claim':lambda:c.claim(100),'read':lambda:c.read_frame(100),
                      'write':lambda:c.write_segments((b'abc',),100),'close':lambda:c.close(100)}[op]
                with self.assertRaises(TransportFault) as e: call()
                self.assertEqual(e.exception.backend_error,'native')
                self.assertEqual(e.exception.at_ms,0)
                if op=='write': self.assertEqual(e.exception.receipt.outcome,SendResult.FULL)
                if op=='close': self.assertEqual(c.lease,Lease.NONE)

    def test_before_claim_and_after_close_no_io(self):
        t=ManualClock(); b=ScriptedBackend(t); c=BoundedChannel(b,t)
        with self.assertRaises(RuntimeError): c.read_frame(100)
        self.assertFalse(c.close(100)); c.claim(100); c.close(100)
        with self.assertRaises(RuntimeError): c.write_segments((b'x',),100)


class DemoTests(unittest.TestCase):
    def test_normal_memory_pipeline(self):
        from driver_reimplementation.scanner_transport_demo import normal_demo
        result=normal_demo()
        self.assertEqual(result['mock_command_order'],[0,7,2,1])
        self.assertEqual(result['mock_write_segment_lengths'],[32,32,100,32,32])
        self.assertEqual(result['rows'],2)
        self.assertEqual(result['scanner_ownership'],'none')
        self.assertEqual(result['local_channel_lease'],'none')

    def test_short_write_pipeline(self):
        from driver_reimplementation.scanner_transport_demo import failed_write_demo
        result=failed_write_demo()
        self.assertEqual(result['confirmed_bytes'],7)
        self.assertEqual(result['scanner_ownership'],'possible')
        self.assertEqual(result['local_channel_lease'],'none')
        self.assertEqual(result['write_calls'],1)

    def test_unsettled_pipeline(self):
        from driver_reimplementation.scanner_transport_demo import failed_write_demo
        result=failed_write_demo(unsettled=True)
        self.assertTrue(result['possibly_inflight'])
        self.assertEqual(result['retained_write_bytes'],32)
        self.assertEqual(result['local_close_calls'],0)
        self.assertEqual(result['scanner_ownership'],'possible')


if __name__=='__main__':
    unittest.main()
