"""Synthetic binary framing tests, no scans and no image reconstruction."""
import random
import unittest
from driver_reimplementation.scanner_wire import (
    MAGIC, MAX_PAYLOAD, MAX_FEED, WireHeader, ImageDataHeader, ImageBlock,
    Frame, FrameDecoder, FrameDecodeError,
)
from driver_reimplementation.scanner_settings import ScanJobSettings
from device_protocol import parse_scan_header


def header(operation=5, length=0, status=0):
    return WireHeader((MAGIC,operation,0x12345678,0x87654321,status,length,0xaabbccdd,0x11223344))


def frame(operation=5,payload=b'',status=0):
    return Frame(header(operation,len(payload),status),payload)


class HeaderTests(unittest.TestCase):
    def test_literal_wire_header(self):
        raw = bytes.fromhex('41535001 00000005 12345678 87654321 00000000 00000018 aabbccdd 11223344')
        h = WireHeader.from_wire(raw)
        self.assertEqual(h,header(5,24))
        self.assertEqual(h.to_wire(),raw)

    def test_existing_header_parser_agrees(self):
        for op in (0,5,7,9,14,0xffffffff):
            for status in (0,7,0xffffffff):
                h = header(op,100,status)
                old = parse_scan_header(h.to_wire())
                self.assertEqual((old['operation'],old['status'],old['payload_length']),(op,status,100))
                self.assertEqual(old['unknown_words'],{'offset_08':0x12345678,'offset_0c':0x87654321,
                                                      'offset_18':0xaabbccdd,'offset_1c':0x11223344})

    def test_exact_size(self):
        for size in (0,31,33,64):
            with self.assertRaises(ValueError):
                WireHeader.from_wire(bytes(size))

    def test_wrong_signature_and_endian(self):
        for raw in (b'\0'*32,b'\x01PSA'+header().to_wire()[4:]):
            with self.assertRaises(ValueError):
                WireHeader.from_wire(raw)

    def test_header_retains_large_declaration_without_allocating_payload(self):
        h = header(5,0xffffffff)
        self.assertEqual(WireHeader.from_wire(h.to_wire()),h)
        with self.assertRaises(ValueError):
            Frame.from_wire(h.to_wire())

    def test_invalid_word_shapes(self):
        for words in ((MAGIC,)*7,(MAGIC,)*9,(MAGIC,-1,0,0,0,0,0,0),(MAGIC,True,0,0,0,0,0,0)):
            with self.assertRaises(ValueError):
                WireHeader(words)

    def test_bytes_only(self):
        with self.assertRaises(TypeError):
            WireHeader.from_wire(bytearray(header().to_wire()))


class ImageHeaderTests(unittest.TestCase):
    def test_all_six_words_network_order(self):
        raw = bytes(range(24))
        h = ImageDataHeader.from_wire(raw)
        self.assertEqual(h.words,(0x00010203,0x04050607,0x08090a0b,0x0c0d0e0f,0x10111213,0x14151617))
        self.assertEqual(h.to_wire(),raw)

    def test_width_and_stride_arithmetic_only(self):
        h = ImageDataHeader((6,123,456,2,100,128))
        self.assertEqual(h.format_code,6)
        self.assertEqual(h.width_pixels,100)
        self.assertEqual(h.observed_plane_stride(),256)
        self.assertEqual(h.words[1:3],(123,456))

    def test_stride_is_not_uint32_wrapped(self):
        h = ImageDataHeader((6,0,0,0xffffffff,1,0xffffffff))
        with self.assertRaises(ValueError):
            h.observed_plane_stride()

    def test_stride_boundaries(self):
        h = ImageDataHeader((6,0,0,1,3,4))
        self.assertEqual(h.observed_plane_stride(4),4)
        with self.assertRaises(ValueError):
            h.observed_plane_stride(3)
        self.assertEqual(ImageDataHeader((0,0,0,0,0,99)).observed_plane_stride(0),0)

    def test_image_header_length_and_type(self):
        for size in (0,23,25,32):
            with self.assertRaises(ValueError):
                ImageDataHeader.from_wire(bytes(size))
        with self.assertRaises(TypeError):
            ImageDataHeader.from_wire(bytearray(24))

    def test_image_payload_retains_every_byte(self):
        raw = ImageDataHeader((6,0,2,1,3,4)).to_wire()+b'abc\xffdef\xfe'
        block = ImageBlock.from_payload(raw)
        self.assertEqual(block.data,b'abc\xffdef\xfe')
        self.assertEqual(block.to_payload(),raw)  # No stripping of row padding.

    def test_empty_image_data_is_not_invented(self):
        raw = ImageDataHeader((6,0,0,1,100,104)).to_wire()
        self.assertEqual(ImageBlock.from_payload(raw).data,b'')

    def test_short_image_payload_rejected_before_subtraction(self):
        for n in range(24):
            with self.assertRaises(ValueError):
                ImageBlock.from_payload(bytes(n))

    def test_unknown_format_kept_opaque(self):
        raw = ImageDataHeader((0xffffffff,1,2,3,4,5)).to_wire()+b'opaque'
        self.assertEqual(ImageBlock.from_payload(raw).to_payload(),raw)


class FrameTests(unittest.TestCase):
    def test_exact_frame_roundtrip(self):
        f = frame(5,bytes(range(100)),status=7)
        self.assertEqual(Frame.from_wire(f.to_wire()),f)
        self.assertEqual(f.header.status,7)  # Parsing is not status acceptance.

    def test_declared_length_mismatch_rejected(self):
        for raw in (header(5,1).to_wire(),header(5,0).to_wire()+b'x',b'\0'*31):
            with self.assertRaises(ValueError):
                Frame.from_wire(raw)
        with self.assertRaises(ValueError):
            Frame(header(5,2),b'x')

    def test_settings_payloads_and_ack_distinction(self):
        payload = bytes(range(100))
        for op in (6,7,9):
            self.assertEqual(frame(op,payload).settings(),ScanJobSettings.from_wire(payload))
        with self.assertRaises(ValueError):
            frame(7).settings()  # A zero-payload SetSettings acknowledgement.
        with self.assertRaises(ValueError):
            frame(5,payload).settings()

    def test_image_operation_and_minimum_length(self):
        body = ImageDataHeader((6,0,0,1,3,4)).to_wire()+b'abc\0'
        self.assertEqual(frame(5,body).image().data,b'abc\0')
        with self.assertRaises(ValueError):
            frame(6,body).image()
        with self.assertRaises(ValueError):
            frame(5,b'bad').image()

    def test_zero_payload_policy(self):
        self.assertEqual(Frame.from_wire(frame(2).to_wire(),max_payload=0),frame(2))
        with self.assertRaises(ValueError):
            Frame.from_wire(frame(2,b'x').to_wire(),max_payload=0)

    def test_invalid_policy(self):
        for value in (-1,MAX_PAYLOAD+1,True,'100'):
            with self.assertRaises(ValueError):
                Frame.from_wire(frame(2).to_wire(),max_payload=value)

    def test_frozen_payload_bytes(self):
        with self.assertRaises(TypeError):
            Frame(header(5,3),bytearray(b'abc'))


class DecoderTests(unittest.TestCase):
    def test_every_split_of_settings_frame(self):
        expected = frame(9,bytes(range(100)))
        raw = expected.to_wire()
        for split in range(len(raw)+1):
            with self.subTest(split=split):
                d = FrameDecoder()
                actual = d.feed(raw[:split])+d.feed(raw[split:])
                d.finish()
                self.assertEqual(actual,[expected])
                self.assertEqual(d.pending_bytes,b'')

    def test_one_byte_at_a_time(self):
        expected = frame(5,ImageDataHeader((6,0,0,1,3,4)).to_wire()+b'abc\0')
        d = FrameDecoder(); actual=[]
        for value in expected.to_wire():
            actual += d.feed(bytes([value]))
        d.finish(); self.assertEqual(actual,[expected])

    def test_concatenated_known_and_unknown_operations(self):
        expected = [frame(2),frame(9,bytes(100)),frame(0xffffffff,b'unknown',17)]
        d = FrameDecoder()
        self.assertEqual(d.feed(b''.join(f.to_wire() for f in expected)),expected)
        d.finish()

    def test_fragmented_payload_larger_than_one_feed(self):
        expected = frame(5,b'01234567'*10000)
        d = FrameDecoder(); actual=[]; raw=expected.to_wire()
        for i in range(0,len(raw),MAX_FEED):
            actual += d.feed(raw[i:i+MAX_FEED])
        d.finish(); self.assertEqual(actual,[expected])

    def test_every_truncated_prefix_fails_at_eof(self):
        raw = frame(9,bytes(range(100))).to_wire()
        for size in range(1,len(raw)):
            with self.subTest(size=size):
                d = FrameDecoder(); self.assertEqual(d.feed(raw[:size]),[])
                with self.assertRaises(FrameDecodeError):
                    d.finish()
                self.assertEqual(d.pending_bytes,raw[:size])

    def test_empty_feed_is_not_eof(self):
        raw = frame(9,bytes(100)).to_wire()
        d = FrameDecoder(); self.assertEqual(d.feed(raw[:31]),[])
        self.assertEqual(d.feed(b''),[])
        self.assertEqual(d.feed(raw[31:]),[Frame.from_wire(raw)])
        d.finish()

    def test_oversized_payload_rejected_on_header_only(self):
        raw = header(5,MAX_PAYLOAD+1).to_wire()
        d = FrameDecoder()
        with self.assertRaises(FrameDecodeError):
            d.feed(raw)
        self.assertEqual(d.pending_bytes,raw)
        with self.assertRaises(RuntimeError):
            d.feed(b'')

    def test_custom_policy(self):
        d = FrameDecoder(max_payload=5)
        self.assertEqual(d.feed(frame(5,b'12345').to_wire()),[frame(5,b'12345')])
        with self.assertRaises(FrameDecodeError):
            d.feed(header(5,6).to_wire())

    def test_payload_magic_not_treated_as_framing(self):
        expected = frame(5,frame(12).to_wire()+b'ASP\x01inside pixels')
        d=FrameDecoder(); self.assertEqual(d.feed(expected.to_wire()),[expected]); d.finish()

    def test_bad_signature_never_resynchronizes(self):
        raw = b'JUNK'+header().to_wire()+frame(12).to_wire()
        d=FrameDecoder()
        with self.assertRaises(FrameDecodeError):
            d.feed(raw)
        self.assertEqual(d.pending_bytes,raw)
        with self.assertRaises(RuntimeError):
            d.feed(frame(12).to_wire())

    def test_completed_frames_available_on_later_error(self):
        first=frame(9,bytes(100)); bad=b'nope'+b'\0'*28
        d=FrameDecoder()
        with self.assertRaises(FrameDecodeError) as result:
            d.feed(first.to_wire()+bad)
        self.assertEqual(result.exception.completed_frames,(first,))
        self.assertEqual(d.pending_bytes,bad)

    def test_api_chunk_limit_does_not_consume_data(self):
        d=FrameDecoder()
        with self.assertRaises(ValueError):
            d.feed(bytes(MAX_FEED+1))
        self.assertEqual(d.pending_bytes,b'')
        self.assertEqual(d.feed(frame(12).to_wire()),[frame(12)])

    def test_bad_python_input_does_not_consume_data(self):
        d=FrameDecoder()
        for value in ('abc',123,bytearray(32),memoryview(bytes(32))):
            with self.assertRaises(TypeError):
                d.feed(value)
        self.assertEqual(d.pending_bytes,b'')

    def test_no_use_after_eof(self):
        d=FrameDecoder(); d.finish()
        with self.assertRaises(RuntimeError):
            d.feed(b'')
        with self.assertRaises(RuntimeError):
            d.finish()

    def test_no_use_after_failed_eof(self):
        d=FrameDecoder(); d.feed(b'ASP')
        with self.assertRaises(FrameDecodeError):
            d.finish()
        with self.assertRaises(RuntimeError):
            d.finish()

    def test_zero_length_frames_and_memory_bound(self):
        d=FrameDecoder(max_payload=0)
        raw=frame(2).to_wire()*(MAX_FEED//32)
        self.assertEqual(len(d.feed(raw)),MAX_FEED//32)
        self.assertEqual(d.pending_bytes,b'')
        d.finish()

    def test_randomized_roundtrip_corpus(self):
        rng=random.Random(1136)
        expected=[]
        for n in range(100):
            payload=bytes(rng.randrange(256) for _ in range(rng.randrange(201)))
            expected.append(frame(rng.randrange(30),payload,rng.randrange(10)))
        raw=b''.join(f.to_wire() for f in expected)
        d=FrameDecoder(); actual=[]; position=0
        while position<len(raw):
            length=rng.randrange(1,137)
            actual+=d.feed(raw[position:position+length]); position+=length
        d.finish()
        self.assertEqual(actual,expected)
        self.assertEqual(b''.join(f.to_wire() for f in actual),raw)

    def test_framing_eof_is_not_scan_completion_validation(self):
        # This is a control reply, not a complete StartJob/EndJob transaction.
        d=FrameDecoder(); self.assertEqual(d.feed(frame(2).to_wire()),[frame(2)])
        d.finish()  # Only byte framing is validated by this class.


if __name__=='__main__':
    unittest.main()
