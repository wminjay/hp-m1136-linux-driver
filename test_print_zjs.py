"""Pure offline print framing tests; opaque bodies are NOT valid JBIG images."""
from dataclasses import FrozenInstanceError
import random
import struct
import unittest
from driver_reimplementation.print_zjs import (UIntItem,Chunk,MonoPage,JbigFraming,WireFault,HEADER,BIH,
    encode_stream,decode_stream,decode_chunk,mono_fragment,pack_mono_bits,MAX_CHUNK,MAX_STREAM)


class PrintWireTests(unittest.TestCase):
    def test_golden_item_full_width(self):
        self.assertEqual(UIntItem(0x1234,0x89abcdef).to_wire().hex(),'0000000c1234010089abcdef')
    def test_golden_empty_chunk(self):
        self.assertEqual(Chunk(1,(),b'').to_wire().hex(),'00000010000000010000000000005a5a')
    def test_golden_numeric_header(self):
        raw=Chunk(2,(UIntItem(4,1),),b'').to_wire()
        self.assertEqual(raw.hex(),'0000001c0000000200000001000c5a5a0000000c0004010000000001')
    def test_roundtrip_all_supported_kinds(self):
        for kind in range(7):
            c=Chunk(kind,(UIntItem(65535,0xffffffff),UIntItem(0,0)),b'\0\xffabc\0')
            self.assertEqual(decode_chunk(c.to_wire()),c)
    def test_unknown_item_identifier_and_duplicate_order_preserved(self):
        c=Chunk(2,(UIntItem(0xdead,1),UIntItem(0xdead,2)),b'')
        self.assertEqual(decode_chunk(c.to_wire()).items,c.items)
    def test_mutable_inputs_refused(self):
        for value in (bytearray(b'a'),memoryview(b'a')):
            with self.assertRaises(WireFault): Chunk(5,(),value)
            with self.assertRaises(WireFault): decode_stream(value)
        with self.assertRaises(WireFault): Chunk(0,[],b'')
    def test_numeric_domains_and_bool_refused(self):
        for value in (-1,2**32,True,1.0):
            with self.assertRaises(WireFault): UIntItem(0,value)
        for value in (-1,65536,True):
            with self.assertRaises(WireFault): UIntItem(value,0)
    def test_unsupported_chunk14_not_misread_as_item_count(self):
        with self.assertRaises(WireFault): decode_chunk(HEADER.pack(16,14,0,0,0x5a5a))
    def test_immutable_records(self):
        with self.assertRaises(FrozenInstanceError): UIntItem(1,0).value=2
    def test_header_truncation_all_offsets(self):
        raw=Chunk(0,(),b'').to_wire()
        for n in range(16):
            with self.assertRaises(WireFault): decode_chunk(raw[:n])
    def test_mismatched_size_or_signature(self):
        raw=Chunk(0,(),b'').to_wire()
        for index in (3,14,15):
            b=bytearray(raw); b[index]^=1
            with self.assertRaises(WireFault): decode_chunk(bytes(b))
    def test_count_extra_and_extent_checked(self):
        for count,extra in ((1,0),(0,12),(1,12),(4097,49164),(0xffffffff,0)):
            with self.assertRaises(WireFault): decode_chunk(HEADER.pack(16,0,count,extra,0x5a5a))
    def test_item_type_reserved_length_rejected(self):
        raw=Chunk(2,(UIntItem(4,1),),b'').to_wire()
        for offset in (19,22,23):
            b=bytearray(raw); b[offset]^=1
            with self.assertRaises(WireFault): decode_chunk(bytes(b))
    def test_stream_no_pjl_guess_or_little_endian_autodetection(self):
        for raw in (b'',b'JZJZ',b'ZJZJ'+Chunk(1,(),b'').to_wire(),b'@PJL ENTER LANGUAGE=ZJS\nJZJZ'):
            with self.assertRaises(WireFault): decode_stream(raw)
    def test_stream_trailing_bytes_never_ignored(self):
        wire=encode_stream((Chunk(1,(),b''),))
        for tail in (b'\0',b'\0'*16,b'JZJZ'):
            with self.assertRaises(WireFault): decode_stream(wire+tail)
    def test_stream_lengths_checked_before_slice(self):
        for size in (0,15,MAX_CHUNK+1,0xffffffff):
            with self.assertRaises(WireFault): decode_stream(b'JZJZ'+HEADER.pack(size,5,0,0,0x5a5a))
    def test_chunk_and_stream_budgets(self):
        with self.assertRaises(WireFault): Chunk(5,(),b'x'*MAX_CHUNK)
        with self.assertRaises(WireFault): Chunk(0,(UIntItem(0,0),)*4097,b'')
        with self.assertRaises(WireFault): encode_stream((Chunk(1,(),b''),)*4097)
        c=Chunk(5,(),b'x'*(MAX_CHUNK-16))
        with self.assertRaises(WireFault): encode_stream((c,)*17)
    def test_seeded_independent_integer_byte_oracle(self):
        r=random.Random(1136)
        for _ in range(400):
            key=r.randrange(65536); value=r.randrange(2**32); kind=r.randrange(7); body=r.randbytes(r.randrange(100))
            item=(12).to_bytes(4,'big')+key.to_bytes(2,'big')+b'\x01\0'+value.to_bytes(4,'big')
            expected=(28+len(body)).to_bytes(4,'big')+kind.to_bytes(4,'big')+b'\0\0\0\1\0\x0cZZ'+item+body
            c=Chunk(kind,(UIntItem(key,value),),body)
            self.assertEqual(c.to_wire(),expected); self.assertEqual(decode_chunk(expected),c)
    def test_page_exact_order_and_alignment(self):
        p=MonoPage(117,200,600,600,9,7,0,1); c=p.start_chunk()
        self.assertEqual(c.kind,2); self.assertEqual(p.raster_width,128)
        self.assertEqual([(i.identifier,i.value) for i in c.items],[(4,1),(6,0),(3,9),(5,7),(7,1),(8,600),(9,600),(12,128),(13,200),(16,1),(17,128),(18,200),(22,1),(23,1)])
    def test_page_has_no_implicit_settings(self):
        with self.assertRaises(TypeError): MonoPage(1,1)
        with self.assertRaises(WireFault): MonoPage(0,1,600,600,9,7,0,0)
        with self.assertRaises(WireFault): MonoPage(1,1,600,600,9,7,0,2)
    def test_bih_exact_length(self):
        for n in (0,19,21):
            with self.assertRaises(WireFault): JbigFraming(b'\0'*n,b'')
    def test_opaque_bih_preserved_not_called_valid_jbig(self):
        j=JbigFraming(bytes(range(20)),b'not JBIG')
        self.assertEqual(j.chunks()[0].data,bytes(range(20)))
    def test_hid_boundaries_and_exact_multiple_empty_tail(self):
        for n in (0,1,15,16,17,65535,65536,65537,131072):
            body=bytes((i*37+11)&255 for i in range(n)); j=JbigFraming(bytes(range(20)),body); chunks=j.chunks()
            self.assertEqual([c.kind for c in chunks],[4]+[5]*(n//65536+1)+[6])
            payload=b''.join(c.data for c in chunks[1:-1]); self.assertEqual(payload,body+b'\0'*((-n)%16))
            self.assertEqual(len(chunks[-2].data),(n%65536)+((-n)%16))
    def test_genuine_body_trailing_zeros_not_stripped(self):
        j=JbigFraming(b'\0'*20,b'abc\0\0'); parsed=decode_stream(encode_stream(j.chunks()))
        self.assertEqual(parsed[1].data,b'abc'+b'\0'*13); self.assertEqual(j.body,b'abc\0\0'); self.assertEqual(j.padding,11)
    def test_fragment_order_and_bih_dimension_check(self):
        p=MonoPage(33,2,600,600,9,7,0,0)
        bih=BIH.pack(0,0,1,0,64,2,2,0,0,0,0)
        raw=mono_fragment(p,JbigFraming(bih,b'opaque-test-only'))
        self.assertEqual([c.kind for c in decode_stream(raw)],[0,2,4,5,6,3,1])
        for b in (BIH.pack(0,0,1,0,33,2,2,0,0,0,0),BIH.pack(0,0,2,0,64,2,2,0,0,0,0)):
            with self.assertRaises(WireFault): mono_fragment(p,JbigFraming(b,b'opaque'))
    def test_bit_packing_msb_and_32bit_stride(self):
        self.assertEqual(pack_mono_bits((bytes([1,0,1,0,1,0,1,0,1]),),9),b'\xaa\x80\0\0')
        self.assertEqual(pack_mono_bits((b'\1'*33,b'\0'*33),33),b'\xff'*4+b'\x80'+b'\0'*11)
    def test_missing_pixels_or_rows_never_padded(self):
        for rows,width in (((),1),((b'',),1),((b'\1',),2),((b'\2',),1),([b'\1'],1)):
            with self.assertRaises(WireFault): pack_mono_bits(rows,width)
    def test_bit_pack_unpack_seeded(self):
        r=random.Random(1210)
        for width in (1,7,8,9,31,32,33,73,1024):
            rows=tuple(bytes(r.randrange(2) for _ in range(width)) for _ in range(3)); raw=pack_mono_bits(rows,width); stride=(width+31)//32*4
            for y,row in enumerate(rows):
                self.assertEqual(bytes((raw[y*stride+x//8]>>(7-x%8))&1 for x in range(width)),row)
                self.assertTrue(all((raw[y*stride+x//8]>>(7-x%8))&1==0 for x in range(width,stride*8)))


if __name__=='__main__': unittest.main()
