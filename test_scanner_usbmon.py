"""Synthetic copied usbmon headers only; never opens /dev, sysfs, or a capture."""
import base64
import copy
from dataclasses import replace
import json
import random
import threading
import unittest
from driver_reimplementation.scanner_usbmon import ABI,Identity,Limits,Stats,SelectiveCapture,CaptureFault,decode_header

IDENTITY=Identity('synthetic-epoch','generation-1',1,7,0x03f0,0x042a,'SYNTHETIC-ONLY','/synthetic/1-1.3',
                  configuration=1,scan_interface=2,scan_alternate=0,scan_in=0x85,scan_out=5,packet_size=512,descriptor_sha256='0'*64)
ABI32=ABI('little',32,'synthetic-not-installed-kernel')
LIMITS=Limits(1000,4*1024*1024,65536,32,10000,200000)


def header(event='S',*,urb=1,endpoint=0x85,length=32,captured=0,transfer=3,
           bus=1,address=7,status=None,flag=None,setup_flag=45,setup=b'\0'*8,
           seconds=10,microseconds=20,endian='little',descriptors=0):
    """Independent offset-by-offset fixture, not the runtime struct packer."""
    b=bytearray(64)
    def put(offset,size,value,signed=False): b[offset:offset+size]=value.to_bytes(size,endian,signed=signed)
    put(0,8,urb); b[8]=ord(event); b[9]=transfer; b[10]=endpoint; b[11]=address
    put(12,2,bus); b[14]=setup_flag
    if flag is None:
        flag=ord('E') if event=='E' else (ord('<') if event=='S' and endpoint&128 else (ord('>') if event=='C' and not endpoint&128 else 0))
    b[15]=flag; put(16,8,seconds,True); put(24,4,microseconds,True)
    put(28,4,(-115 if event=='S' else 0) if status is None else status,True)
    put(32,4,length); put(36,4,captured); b[40:48]=setup; put(60,4,descriptors)
    return bytes(b)


class Harness:
    def __init__(self,abi=ABI32,limits=LIMITS,initial=Stats(0,0)):
        self.capture=SelectiveCapture(IDENTITY,abi,limits,started_ms=0,initial_stats=initial); self.index=0
    def feed(self,h,payload=b''):
        self.index+=1
        return self.capture.feed(h,payload,index=self.index,identity=IDENTITY,at_ms=self.index)
    def pair(self,data,*,urb=1,endpoint=0x85,status=0,actual=None,request=None,**kw):
        actual=len(data) if actual is None else actual; request=actual if request is None else request
        incoming=bool(endpoint&128)
        self.feed(header('S',urb=urb,endpoint=endpoint,length=request,captured=0 if incoming else len(data),**kw),b'' if incoming else data)
        self.feed(header('C',urb=urb,endpoint=endpoint,length=actual,captured=len(data) if incoming else 0,status=status,**kw),data if incoming else b'')
    def finish(self,stats=Stats(0,0)):
        return self.capture.finish(identity=IDENTITY,at_ms=self.index+1,final_stats=stats)


class UsbmonTests(unittest.TestCase):
    def test_header_offsets_signed_values(self):
        h=decode_header(header('C',urb=0xdeadbeef,length=7,captured=7,status=-110,seconds=-2,microseconds=999999),ABI32)
        self.assertEqual((h.urb,h.endpoint,h.bus,h.address),(0xdeadbeef,0x85,1,7))
        self.assertEqual((h.seconds,h.microseconds,h.status,h.length,h.captured),(-2,999999,-110,7,7))
    def test_big_endian_explicit_producer(self):
        abi=ABI('big',64,'synthetic'); h=decode_header(header(urb=0x123456789abcdef0,endian='big'),abi)
        self.assertEqual(h.urb,0x123456789abcdef0); self.assertEqual(h.bus,1)
        r=Harness(abi); r.pair(b'abc',endian='big'); self.assertTrue(r.finish()['observed_records_consistent'])
    def test_48_byte_api_refused(self):
        for raw in (header()[:48],header()+b'x',bytearray(header())):
            with self.assertRaises(ValueError): decode_header(raw,ABI32)
    def test_explicit_metadata_and_boolean_integer_rejection(self):
        for bits in (True,16,128):
            with self.assertRaises(ValueError): ABI('little',bits,'fixture')
        with self.assertRaises(ValueError): ABI('auto',32,'fixture')
        with self.assertRaises(ValueError): replace(IDENTITY,bus=True)
        with self.assertRaises(ValueError): Stats(0,False)
        with self.assertRaises(ValueError): replace(LIMITS,records=0)
    def test_32_bit_source_cannot_attest_64_bit_pointer_id(self):
        r=Harness(); r.feed(header(urb=1<<40)); r.finish()
        self.assertIn('urb-id-exceeds-producer-word',r.capture.issues)
    def test_in_submission_has_no_payload_by_design(self):
        r=Harness(); r.pair(b'abc',request=512); self.assertTrue(r.finish()['observed_records_consistent'])
        self.assertEqual(r.capture.scan_chunks()[0].data,b'abc')
    def test_zero_in_chunk_is_not_eof(self):
        r=Harness(); r.pair(b'',request=512); r.finish()
        self.assertEqual(len(r.capture.scan_chunks()),1); self.assertEqual(r.capture.scan_chunks()[0].data,b'')
    def test_control_setup_preserved_and_not_scan_data(self):
        setup=bytes.fromhex('8006000100001200'); r=Harness()
        r.feed(header('S',transfer=2,endpoint=0x80,length=3,setup_flag=0,setup=setup))
        r.feed(header('C',transfer=2,endpoint=0x80,length=3,captured=3),b'abc')
        self.assertTrue(r.finish()['observed_records_consistent']); self.assertEqual(r.capture.records[0].header.setup_union,setup)
        self.assertEqual(r.capture.scan_chunks(),())
    def test_missing_control_setup_not_fabricated(self):
        r=Harness(); r.feed(header(transfer=2,endpoint=0x80,setup_flag=ord('Z'))); r.finish()
        self.assertIn('setup-not-captured',r.capture.issues)
    def test_control_direction_mismatch(self):
        r=Harness(); r.feed(header(transfer=2,endpoint=0x80,setup_flag=0)); r.finish()
        self.assertIn('control-direction-mismatch',r.capture.issues)
    def test_noncontrol_union_preserved_without_setup_interpretation(self):
        r=Harness(); r.pair(b'abc',setup=b'opaque!!'); self.assertTrue(r.finish()['observed_records_consistent'])
        self.assertEqual(r.capture.records[0].header.setup_union,b'opaque!!')
    def test_iso_descriptors_are_not_bulk_payload_length(self):
        r=Harness(); raw=header('C',transfer=0,length=3,captured=20,descriptors=1)
        rec=r.feed(raw,b'd'*20); r.finish(); self.assertEqual(len(rec.payload),20)
        self.assertIn('iso-raw-only',rec.issues); self.assertNotIn('kernel-truncation-or-length-conflict',rec.issues)
    def test_foreign_and_filler_payload_never_touched(self):
        class Forbidden:
            def __len__(self): raise AssertionError('foreign payload accessed')
            def __repr__(self): raise AssertionError('foreign payload logged')
        r=Harness(); self.assertIsNone(r.feed(header(address=8),Forbidden()))
        filler=bytearray(64); filler[8]=ord('@'); self.assertIsNone(r.feed(bytes(filler),Forbidden()))
        summary=r.finish(); self.assertEqual(summary['foreign_headers_filtered'],1); self.assertEqual(summary['filler_headers_filtered'],1)
    def test_only_target_raw_bytes_in_export(self):
        secret=b'NON-TARGET-ETHERNET-PRIVATE'; r=Harness(); foreign=header('C',address=8,length=len(secret),captured=len(secret))
        r.feed(foreign,secret); r.pair(b'target'); r.finish(); artifact=r.capture.export()
        self.assertNotIn(base64.b64encode(secret),artifact); self.assertNotIn(base64.b64encode(foreign),artifact)
        rows=[json.loads(row) for row in artifact.splitlines()]
        self.assertEqual([decode_header(base64.b64decode(x['header_base64']),ABI32).address for x in rows[1:-1]],[7,7])
    def test_bus_and_address_both_required(self):
        r=Harness(); self.assertIsNone(r.feed(header(bus=2),b'secret')); self.assertIsNone(r.feed(header(address=8),b'secret'))
        self.assertEqual(r.finish()['target_records'],0)
    def test_other_target_interfaces_preserved_not_scanner_data(self):
        r=Harness(); r.pair(b'<xml>',endpoint=0x82); self.assertTrue(r.finish()['observed_records_consistent'])
        self.assertEqual(r.capture.scan_chunks(),()); self.assertEqual(r.capture.records[1].payload,b'<xml>')
    def test_same_address_new_generation_stops_before_selection(self):
        r=Harness(); new=replace(IDENTITY,generation='re-enumerated')
        with self.assertRaises(CaptureFault): r.capture.select(header(),index=1,identity=new,at_ms=1)
        r.capture.finish(identity=new,at_ms=2,final_stats=Stats(0,0))
        self.assertEqual(r.capture.records,()); self.assertIn('identity-changed-or-unconfirmed',r.capture.issues)
    def test_identity_change_between_select_and_commit(self):
        r=Harness(); selected=r.capture.select(header(),index=1,identity=IDENTITY,at_ms=1)
        with self.assertRaises(CaptureFault): r.capture.commit(selected,b'',identity=replace(IDENTITY,address=8),at_ms=2)
        r.capture.finish(identity=IDENTITY,at_ms=3,final_stats=Stats(0,0)); self.assertIsNotNone(r.capture.pending)
    def test_abi_is_not_autodetected_from_header(self):
        r=Harness(); r.feed(header(endian='big')); self.assertEqual(r.finish()['target_records'],0)
        self.assertFalse(r.capture.summary()['capture_complete'])
    def test_userspace_copy_truncated_even_header_claims_full(self):
        r=Harness(); r.feed(header(length=10)); rec=r.feed(header('C',length=10,captured=10),b'abc'); r.finish()
        self.assertEqual(rec.payload,b'abc'); self.assertIn('userspace-truncated',rec.issues)
        with self.assertRaises(CaptureFault): r.capture.scan_chunks()
    def test_kernel_truncation_even_flag_data_is_zero(self):
        r=Harness(); r.feed(header(length=10)); rec=r.feed(header('C',length=10,captured=3),b'abc'); r.finish()
        self.assertIn('kernel-truncation-or-length-conflict',rec.issues)
    def test_outside_record_bytes_not_persisted(self):
        r=Harness(); r.feed(header(length=3)); rec=r.feed(header('C',length=3,captured=3),b'abcPRIVATE-RING-RESIDUE'); r.finish()
        self.assertEqual(rec.payload,b'abc'); self.assertIn('outside-record-bytes-discarded',rec.issues)
        self.assertNotIn(base64.b64encode(b'abcPRIVATE-RING-RESIDUE'),r.capture.export())
    def test_record_payload_cap_retains_bounded_prefix_and_stops(self):
        r=Harness(limits=replace(LIMITS,record_payload=4)); r.feed(header(length=8)); rec=r.feed(header('C',length=8,captured=8),b'abcdefgh')
        self.assertEqual(rec.payload,b'abcd'); self.assertIn('record-payload-limit',r.capture.issues)
        with self.assertRaises(CaptureFault): r.feed(header())
        r.finish()
    def test_drop_samples_are_deltas_not_cumulative(self):
        r=Harness(); r.capture.stats(Stats(0,3),identity=IDENTITY,at_ms=0); r.capture.stats(Stats(0,2),identity=IDENTITY,at_ms=0)
        self.assertEqual(r.finish()['dropped_delta_sum'],5)
    def test_unknown_drop_counter_not_confirmed_zero(self):
        r=Harness(); r.capture.stats(Stats(None,None),identity=IDENTITY,at_ms=0)
        self.assertIsNone(r.finish()['dropped_delta_sum']); self.assertIn('drop-counter-unknown',r.capture.issues)
    def test_zero_drop_counter_never_proves_capture_complete(self):
        r=Harness(); r.pair(b'abc'); result=r.finish()
        self.assertTrue(result['observed_records_consistent']); self.assertFalse(result['capture_complete'])
        self.assertTrue(result['reference_error_loss_counter_blind_path'])
    def test_nonempty_or_unknown_boundary_queue(self):
        for initial,final in ((Stats(1,0),Stats(0,0)),(Stats(0,0),Stats(1,0)),(Stats(0,0),Stats(None,0))):
            r=Harness(initial=initial); self.assertFalse(r.finish(final)['observed_records_consistent'])
    def test_wallclock_backwards_preserved_not_used_to_sort(self):
        r=Harness(); r.feed(header(seconds=100)); r.feed(header('C',length=3,captured=3,seconds=90),b'abc')
        self.assertTrue(r.finish()['observed_records_consistent']); self.assertEqual(r.capture.pairs[0].terminal.header.seconds,90)
    def test_monotonic_backwards_stops(self):
        r=Harness(); r.feed(header())
        with self.assertRaises(CaptureFault): r.capture.select(header(),index=2,identity=IDENTITY,at_ms=0)
        r.finish(); self.assertIn('monotonic-clock-backwards',r.capture.issues)
    def test_input_index_gap_is_not_resynchronized(self):
        r=Harness()
        with self.assertRaises(CaptureFault): r.capture.select(header(),index=2,identity=IDENTITY,at_ms=1)
        with self.assertRaises(CaptureFault): r.feed(header())
        r.finish(); self.assertIn('input-index-gap-or-reorder',r.capture.issues)
    def test_duplicate_live_id_does_not_guess_which_submission_completed(self):
        r=Harness(); r.feed(header()); r.feed(header()); r.feed(header('C',length=0)); r.finish()
        self.assertEqual(r.capture.pairs,()); self.assertIn('ambiguous-terminal',r.capture.issues)
    def test_id_reuse_after_terminal_has_distinct_occurrences(self):
        r=Harness(); r.pair(b'first'); r.pair(b'second'); self.assertTrue(r.finish()['observed_records_consistent'])
        self.assertEqual([p.occurrence for p in r.capture.pairs],[1,2])
    def test_unmatched_callback_is_not_new_transfer(self):
        r=Harness(); r.feed(header('C',length=3,captured=3),b'abc'); r.finish()
        self.assertIn('unmatched-terminal',r.capture.issues); self.assertEqual(r.capture.pairs,())
    def test_terminal_endpoint_mismatch_preserves_unmatched_submission(self):
        r=Harness(); r.feed(header()); r.feed(header('C',endpoint=0x82,length=3,captured=3),b'abc'); r.finish()
        self.assertIn('terminal-pipe-mismatch',r.capture.issues); self.assertIn('unmatched-submissions',r.capture.issues)
    def test_concurrent_same_endpoint_callbacks_pair_by_id_but_order_not_assumed(self):
        r=Harness(); r.feed(header(urb=1)); r.feed(header(urb=2))
        r.feed(header('C',urb=2,length=1,captured=1),b'b'); r.feed(header('C',urb=1,length=1,captured=1),b'a'); r.finish()
        self.assertEqual([p.submission.header.urb for p in r.capture.pairs],[2,1])
        with self.assertRaises(CaptureFault): r.capture.scan_chunks()
    def test_opposite_bulk_directions_not_conflated(self):
        r=Harness(); r.feed(header(urb=1)); r.feed(header(urb=2,endpoint=5,length=3,captured=3),b'out')
        r.feed(header('C',urb=2,endpoint=5,length=3)); r.feed(header('C',urb=1,length=2,captured=2),b'in')
        self.assertTrue(r.finish()['observed_records_consistent']); self.assertEqual([c.data for c in r.capture.scan_chunks()],[b'in',b'out'])
    def test_urb_errno_not_mapped_to_libusb_completion_status(self):
        r=Harness(); r.pair(b'partial',status=-110); r.finish()
        self.assertEqual(r.capture.pairs[0].observed_actual,7); self.assertEqual(r.capture.pairs[0].terminal.header.status,-110)
        with self.assertRaises(CaptureFault): r.capture.scan_chunks()
    def test_submission_error_zero_header_length_is_not_actual_zero(self):
        r=Harness(); r.feed(header(endpoint=5,length=3,captured=3),b'abc')
        r.feed(header('E',endpoint=5,length=0,status=-12)); r.finish()
        self.assertIsNone(r.capture.pairs[0].observed_actual)
    def test_short_out_is_not_concatenated_with_following_write(self):
        r=Harness(); r.pair(b'abcdef',endpoint=5,actual=3,request=6); r.pair(b'ghi',endpoint=5); r.finish()
        self.assertIn('short-out-no-concatenation',r.capture.issues)
        with self.assertRaises(CaptureFault): r.capture.scan_chunks()
    def test_actual_greater_than_request_is_not_padded_or_trusted(self):
        r=Harness(); r.pair(b'abcdef',request=3); r.finish(); self.assertIn('actual-exceeds-request',r.capture.issues)
    def test_zeroed_buffer_with_missing_data_flag_not_pixels(self):
        r=Harness(); r.feed(header(length=3)); rec=r.feed(header('C',length=3,captured=0,flag=ord('Z')))
        r.finish(); self.assertEqual(rec.payload,b''); self.assertIn('data-not-captured',rec.issues)
    def test_copied_selection_refused_and_original_kept(self):
        r=Harness(); selected=r.capture.select(header(),index=1,identity=IDENTITY,at_ms=1)
        with self.assertRaises(CaptureFault): r.capture.commit(copy.copy(selected),b'',identity=IDENTITY,at_ms=1)
        r.capture.finish(identity=IDENTITY,at_ms=2,final_stats=Stats(0,0)); self.assertIs(r.capture.pending,selected)
        self.assertIsNotNone(json.loads(r.capture.export().splitlines()[-1])['uncommitted_target'])
    def test_record_limit_preserves_selected_target_header(self):
        r=Harness(limits=replace(LIMITS,records=1)); r.feed(header())
        with self.assertRaises(CaptureFault): r.feed(header('C',length=0))
        self.assertIsNotNone(r.capture.pending); r.finish(); self.assertIn('record-budget',r.capture.issues)
    def test_byte_limit_no_silent_eviction(self):
        r=Harness(limits=replace(LIMITS,encoded_bytes=16384)); r.feed(header(length=20000))
        with self.assertRaises(CaptureFault): r.feed(header('C',length=20000,captured=20000),b'x'*20000)
        r.finish(); self.assertEqual(len(r.capture.records),1); self.assertLessEqual(len(r.capture.export()),16384)
    def test_stats_budget_reserves_final_observation(self):
        r=Harness()
        for _ in range(62): r.capture.stats(Stats(0,0),identity=IDENTITY,at_ms=0)
        with self.assertRaises(CaptureFault): r.capture.stats(Stats(0,0),identity=IDENTITY,at_ms=0)
        r.finish(); self.assertEqual(len(r.capture.summary()['stats']),64)
    def test_deadline_stops_selection_and_marks_late_seal(self):
        r=Harness(limits=replace(LIMITS,duration_ms=1))
        with self.assertRaises(CaptureFault): r.feed(header())
        self.assertFalse(r.finish()['observed_records_consistent'])
    def test_configuration_cannot_be_reassigned_mid_epoch(self):
        r=Harness()
        for attr,value in (('identity',replace(IDENTITY,address=8)),('abi',ABI('big',64,'x')),('limits',replace(LIMITS,records=2))):
            with self.assertRaises(AttributeError): setattr(r.capture,attr,value)
        r.finish()
    def test_summary_does_not_expose_mutable_stats_storage(self):
        r=Harness(); r.finish(); summary=r.capture.summary(); summary['stats'][0]['dropped']=123
        self.assertEqual(r.capture.summary()['dropped_delta_sum'],0)
    def test_export_requires_seal_and_does_not_execute_payload(self):
        r=Harness()
        with self.assertRaises(CaptureFault): r.capture.export()
        r.pair(b'__import__("os").system("false")'); r.finish()
        self.assertIn(base64.b64encode(b'__import__("os").system("false")'),r.capture.export())
    def test_thread_affinity(self):
        r=Harness(); errors=[]
        def foreign():
            try: r.capture.select(header(),index=1,identity=IDENTITY,at_ms=0)
            except CaptureFault: errors.append(True)
        t=threading.Thread(target=foreign); t.start(); t.join(); self.assertEqual(errors,[True]); r.finish()
    def test_seeded_lossless_read_chunks_without_frame_or_pixel_claim(self):
        rng=random.Random(20261107); r=Harness(); expected=[]
        for i in range(200):
            n=rng.choice([0,1,31,32,511,512,513,1024,2048]); data=rng.randbytes(n); expected.append(data)
            r.pair(data,urb=i+1,request=max(n,512))
        self.assertTrue(r.finish()['observed_records_consistent'])
        self.assertEqual([c.data for c in r.capture.scan_chunks()],expected)
    def test_configuration_or_descriptor_change_stops_same_address(self):
        for identity in (replace(IDENTITY,configuration=2),replace(IDENTITY,scan_alternate=1),replace(IDENTITY,descriptor_sha256='1'*64)):
            r=Harness()
            with self.assertRaises(CaptureFault): r.capture.select(header(),index=1,identity=identity,at_ms=1)
            r.finish(); self.assertEqual(r.capture.records,())
    def test_scan_endpoint_mapping_is_explicit_not_guessed(self):
        identity=replace(IDENTITY,scan_in=0x86,scan_out=6)
        c=SelectiveCapture(identity,ABI32,LIMITS,started_ms=0,initial_stats=Stats(0,0))
        c.feed(header(endpoint=0x86),b'',index=1,identity=identity,at_ms=1)
        c.feed(header('C',endpoint=0x86,length=3,captured=3),b'abc',index=2,identity=identity,at_ms=2)
        c.finish(identity=identity,at_ms=3,final_stats=Stats(0,0)); self.assertEqual(c.scan_chunks()[0].endpoint,0x86)
    def test_descriptor_fingerprint_and_packet_metadata_required(self):
        for changes in ({'descriptor_sha256':''},{'descriptor_sha256':'g'*64},{'packet_size':3},{'scan_in':5},{'scan_out':0x85}):
            with self.assertRaises(ValueError): replace(IDENTITY,**changes)
    def test_interrupted_record_append_keeps_encoded_and_raw_evidence_together(self):
        r=Harness()
        class Interrupted(list):
            def append(self,item): super().append(item); raise KeyboardInterrupt('after append')
        r.capture._entries=Interrupted()
        with self.assertRaises(KeyboardInterrupt): r.feed(header(endpoint=5,length=3,captured=3),b'abc')
        r.finish(); artifact=r.capture.export(); self.assertEqual(len(r.capture.records),1)
        rows=[json.loads(row) for row in artifact.splitlines()]
        self.assertEqual(base64.b64decode(rows[1]['payload_base64']),b'abc')
        self.assertTrue(rows[-1]['uncommitted_target']['record_already_stored'])
        self.assertFalse(rows[-1]['summary']['observed_records_consistent'])
    def test_unknown_event_raw_retained_not_silently_skipped(self):
        r=Harness(); raw=header('X'); rec=r.feed(raw); r.finish()
        self.assertEqual(rec.selection.raw_header,raw); self.assertIn('unknown-event',r.capture.issues)


if __name__=='__main__': unittest.main()
