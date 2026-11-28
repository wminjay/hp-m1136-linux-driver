"""Synthetic USB packets only; no libusb load, USB open or device access."""
import copy
import random
import unittest
from driver_reimplementation.scanner_usb_packets import (
    PacketReservoir,PacketFault,BulkRead,TransferStatus as S,MAX_TRANSFER,
)
from driver_reimplementation.scanner_transport import BoundedChannel,ClaimResult,ReadResult,CloseResult,TransportFault
from driver_reimplementation.scanner_transport_simulation import ManualClock
from driver_reimplementation.scanner_wire import Frame,WireHeader,MAGIC


def complete(plan,data=b'abc',status=S.COMPLETED,actual=None,quiescent=True,event_error=0):
    return BulkRead(status,len(data) if actual is None else actual,
                    data.ljust(plan.usb_capacity,b'\0'),quiescent,event_error)


class PacketTests(unittest.TestCase):
    def test_explicit_metadata_required(self):
        with self.assertRaises(TypeError): PacketReservoir()
        for value in (0,-1,3,511,1025,True,512.0):
            with self.subTest(value=value),self.assertRaises(ValueError): PacketReservoir(value)

    def test_capacity_rounding(self):
        for packet in (1,8,64,512,1024):
            for n in (1,31,32,511,512,513,65535,65536):
                p=PacketReservoir(packet).plan(n)
                self.assertEqual(p.usb_capacity%packet,0); self.assertGreaterEqual(p.usb_capacity,n)
                self.assertLess(p.usb_capacity-n,packet); self.assertLessEqual(p.usb_capacity,MAX_TRANSFER)

    def test_invalid_logical_limits(self):
        for n in (0,-1,65537,True,32.0):
            b=PacketReservoir(512)
            with self.assertRaises(ValueError): b.plan(n)
            self.assertIsNone(b.pending)

    def test_plan_identity_not_equality(self):
        b=PacketReservoir(512); p=b.plan(32)
        for other in (copy.copy(p),PacketReservoir(512).plan(32),None):
            with self.assertRaises(ValueError): b.accept(other,complete(p))
        self.assertIs(b.pending,p); self.assertFalse(b.failed)
        self.assertTrue(b.accept(p,complete(p)).ok)

    def test_pending_plan_blocks_second_request(self):
        b=PacketReservoir(512); b.plan(32)
        with self.assertRaises(PacketFault): b.plan(32)
        with self.assertRaises(PacketFault): b.take(32)

    def test_packet_tail_preserved_not_padding(self):
        b=PacketReservoir(512); p=b.plan(32); raw=bytes(range(164))
        r=b.accept(p,complete(p,raw))
        self.assertEqual(r.data,raw[:32]); self.assertEqual(r.spill,raw[32:]); self.assertEqual(b.pending_bytes,132)
        with self.assertRaises(PacketFault): b.plan(32)
        self.assertEqual(b.take(32),raw[32:64]); self.assertEqual(b.take(100),raw[64:]); self.assertEqual(b.pending_bytes,0)
        self.assertEqual(b.plan(17).usb_capacity,512)

    def test_zero_is_not_eof(self):
        b=PacketReservoir(512); p=b.plan(32); r=b.accept(p,complete(p,b''))
        self.assertTrue(r.ok); self.assertEqual(r.data,b''); self.assertFalse(hasattr(r,'eof'))
        self.assertEqual(b.plan(32).usb_capacity,512)

    def test_short_packet_is_not_error(self):
        b=PacketReservoir(512); p=b.plan(32); r=b.accept(p,complete(p,b'xyz'))
        self.assertTrue(r.ok); self.assertEqual(r.data,b'xyz'); self.assertEqual(r.spill,b'')

    def test_cancelled_prefix_and_tail_are_evidence_only(self):
        b=PacketReservoir(512); p=b.plan(32); raw=b'x'*40; r=b.accept(p,complete(p,raw,S.CANCELLED))
        self.assertFalse(r.ok); self.assertTrue(r.count_known); self.assertEqual(r.data,b'x'*32); self.assertEqual(b.retained_spill,b'x'*8)
        with self.assertRaises(PacketFault): b.take(8)
        with self.assertRaises(PacketFault): b.plan(32)

    def test_timeout_count_is_cumulative(self):
        b=PacketReservoir(512); p=b.plan(32); r=b.accept(p,complete(p,b'x'*32,S.TIMED_OUT))
        self.assertEqual(len(r.data)+len(r.spill),32); self.assertFalse(r.ok); self.assertTrue(r.count_known)

    def test_overflow_in_range_count_still_untrusted(self):
        b=PacketReservoir(512); p=b.plan(32); source=complete(p,b'x'*512,S.OVERFLOW,actual=32); r=b.accept(p,source)
        self.assertFalse(r.count_known); self.assertEqual(r.data,b''); self.assertEqual(r.spill,b'')
        self.assertIs(r.source,source); self.assertEqual(len(r.source.initialized_buffer),512)

    def test_error_no_device_stall_unknown_keep_diagnostics(self):
        for status in (S.ERROR,S.NO_DEVICE,S.STALL,99,-1):
            b=PacketReservoir(512); p=b.plan(32); r=b.accept(p,complete(p,b'abc',status))
            self.assertFalse(r.count_known); self.assertFalse(r.ok); self.assertEqual(r.data,b'')
            self.assertEqual(r.source.initialized_buffer[:3],b'abc')

    def test_invalid_count_is_not_confirmed_zero(self):
        for count in (-1,513):
            b=PacketReservoir(512); p=b.plan(32); r=b.accept(p,complete(p,b'abc',actual=count))
            self.assertFalse(r.count_known); self.assertEqual(r.source.actual_length,count)

    def test_event_error_keeps_valid_data_but_stops_delivery(self):
        b=PacketReservoir(512); p=b.plan(32); r=b.accept(p,complete(p,b'abc',event_error=-1))
        self.assertTrue(r.count_known); self.assertEqual(r.data,b'abc'); self.assertFalse(r.ok)
        self.assertEqual(r.reason,'event-dispatch-error')
        with self.assertRaises(PacketFault): b.take(1)

    def test_callback_before_dispatch_return_is_not_settled(self):
        b=PacketReservoir(512); p=b.plan(32)
        with self.assertRaises(PacketFault): b.accept(p,complete(p,quiescent=False))
        self.assertIs(b.pending,p); self.assertTrue(b.failed)
        r=b.accept(p,complete(p)); self.assertFalse(r.ok); self.assertEqual(r.data,b'abc')
        self.assertIsNone(b.pending)

    def test_late_valid_completion_does_not_revive_failed_stream(self):
        b=PacketReservoir(512); p=b.plan(32); b.content_failed(); r=b.accept(p,complete(p,b'x'*80))
        self.assertFalse(r.ok); self.assertEqual(r.reason,'prior-stream-failure'); self.assertEqual(len(b.retained_spill),48)
        with self.assertRaises(PacketFault): b.take(32)

    def test_failure_retains_preexisting_spill(self):
        b=PacketReservoir(512); p=b.plan(32); b.accept(p,complete(p,b'x'*80)); b.content_failed()
        self.assertEqual(b.retained_spill,b'x'*48)
        with self.assertRaises(PacketFault): b.take(1)

    def test_malformed_completion_retains_pending(self):
        for source in (None,BulkRead(0,3,b'abc',True),BulkRead(0,True,b'\0'*512,True),
                       BulkRead(True,0,b'\0'*512,True),BulkRead(0,0,b'\0'*512,1),BulkRead(0,0,b'\0'*512,True,False)):
            b=PacketReservoir(512); p=b.plan(32)
            with self.assertRaises(PacketFault): b.accept(p,source)
            self.assertTrue(b.failed); self.assertIs(b.pending,p)

    def test_consumed_plan_cannot_be_reused(self):
        b=PacketReservoir(512); p=b.plan(32); r=complete(p); b.accept(p,r)
        with self.assertRaises(ValueError): b.accept(p,r)

    def test_receipt_is_immutable(self):
        b=PacketReservoir(512); p=b.plan(32); r=b.accept(p,complete(p))
        with self.assertRaises(AttributeError): r.data=b'new'
        with self.assertRaises(AttributeError): p.usb_capacity=32

    def test_take_does_not_make_background_read(self):
        b=PacketReservoir(512); self.assertEqual(b.take(32),b''); self.assertIsNone(b.pending)

    def test_packet_metadata_is_read_only(self):
        b=PacketReservoir(512)
        with self.assertRaises(AttributeError): b.packet_size=1

    def test_buffered_ack_cannot_be_attributed_to_future_write(self):
        b=PacketReservoir(512); p=b.plan(32); raw=frame(0).to_wire()+frame(7).to_wire(); b.accept(p,complete(p,raw))
        with self.assertRaises(PacketFault): b.before_write()
        self.assertTrue(b.failed); self.assertEqual(b.retained_spill,frame(7).to_wire())

    def test_pending_read_refuses_write_and_late_result_is_evidence(self):
        b=PacketReservoir(512); p=b.plan(32)
        with self.assertRaises(PacketFault): b.before_write()
        r=b.accept(p,complete(p)); self.assertFalse(r.ok); self.assertEqual(r.data,b'abc')

    def test_empty_reservoir_allows_preflight_not_device_exclusivity(self):
        b=PacketReservoir(512); self.assertIsNone(b.before_write()); self.assertIsNone(b.pending)

    def test_seeded_lossless_packet_boundaries(self):
        rng=random.Random(1136)
        for _ in range(1000):
            packet=rng.choice((64,512,1024)); wanted=rng.randrange(1,65537); b=PacketReservoir(packet); p=b.plan(wanted)
            n=rng.randrange(p.usb_capacity+1); data=rng.randbytes(n); r=b.accept(p,complete(p,data)); joined=r.data
            while b.pending_bytes: joined+=b.take(rng.randrange(1,1025))
            self.assertEqual(joined,data); self.assertLess(len(r.spill),packet)


class PacketBackend:
    """Test-only logical adapter with an explicit sequence of synthetic packets.
    NOT a native USB backend; close/claim here own only a Python test object.
    """
    def __init__(self,packets,status=S.COMPLETED):
        self.packets=list(packets); self.reservoir=PacketReservoir(512); self.physical_reads=[]; self.handle=object(); self.status=status
    def claim(self,timeout_ms): return ClaimResult(self.handle,True)
    def read(self,handle,max_bytes,timeout_ms):
        assert handle is self.handle
        if self.reservoir.pending_bytes: return ReadResult(self.reservoir.take(max_bytes))
        p=self.reservoir.plan(max_bytes); self.physical_reads.append(p.usb_capacity)
        raw=self.packets.pop(0); assert len(raw)<=p.usb_capacity
        r=self.reservoir.accept(p,complete(p,raw,self.status))
        return ReadResult(r.data,error=None if r.ok else r.reason)
    def close(self,handle,timeout_ms): return CloseResult(True)


def frame(op,payload=b''):
    return Frame(WireHeader((MAGIC,op,11,22,0,len(payload),33,44)),payload)


class FramingTests(unittest.TestCase):
    def test_two_frames_in_one_packet_no_second_usb_read(self):
        a=frame(0); b=frame(7,b'x'*100)
        backend=PacketBackend([a.to_wire()+b.to_wire()]); ch=BoundedChannel(backend,ManualClock()); ch.claim(100)
        self.assertEqual(ch.read_frame(100),a); self.assertEqual(backend.reservoir.pending_bytes,132)
        self.assertEqual(ch.read_frame(100),b); self.assertEqual(backend.physical_reads,[512]); ch.close(100)

    def test_header_split_across_packets(self):
        a=frame(0); raw=a.to_wire(); backend=PacketBackend([raw[:10],raw[10:]])
        ch=BoundedChannel(backend,ManualClock()); ch.claim(100)
        self.assertEqual(ch.read_frame(100),a); self.assertEqual(backend.physical_reads,[512,512]); ch.close(100)

    def test_error_ack_preserved_no_tail_replay(self):
        a=frame(0); backend=PacketBackend([a.to_wire()+b'tail'],S.TIMED_OUT)
        ch=BoundedChannel(backend,ManualClock()); ch.claim(100)
        with self.assertRaises(TransportFault) as caught: ch.read_frame(100)
        self.assertEqual(caught.exception.completed_frame,a); self.assertEqual(backend.reservoir.retained_spill,b'tail')
        self.assertFalse(ch.usable); self.assertEqual(backend.physical_reads,[512]); ch.close(100)


if __name__=='__main__': unittest.main()
