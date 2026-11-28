"""Synthetic/static-derived tests only; no scanner, real page or native plugin."""
import itertools
import random
import unittest
from dataclasses import FrozenInstanceError
from driver_reimplementation.scanner_wire import (
    MAGIC, Frame, WireHeader, ImageBlock, ImageDataHeader, FrameDecoder,
)
from driver_reimplementation.scanner_rows import (
    Layout, RowSpec, RowAssembler, RowDataError, BufferFull, DrainRequired,
    MAX_STRIDE, MAX_PENDING, MAX_ROWS,
)


def header(code=6,width=3,stride=4,factor=1,unknown=(0,0)):
    return ImageDataHeader((code,*unknown,factor,width,stride))


def frame(h,data,operation=5,status=0):
    payload = h.to_wire()+data
    return Frame(WireHeader((MAGIC,operation,0,0,status,len(payload),0,0)),payload)


def drain(a):
    rows = []
    while (row := a.pop_row()) is not None:
        rows.append(row)
    return rows


class SpecTests(unittest.TestCase):
    def test_layout_strings(self):
        self.assertEqual(RowSpec('gray8',3,4).layout,Layout.GRAY8)

    def test_gray_sizes(self):
        s=RowSpec(Layout.GRAY8,3,4)
        self.assertEqual((s.formats,s.components,s.source_bytes_per_row,s.bytes_per_stream_row),((6,),1,4,4))

    def test_separate_sizes(self):
        s=RowSpec(Layout.RGB8_PLANAR,3,4)
        self.assertEqual((s.formats,s.components,s.source_bytes_per_row,s.bytes_per_stream_row),((3,4,5),3,12,4))

    def test_brg_sizes(self):
        s=RowSpec(Layout.BRG8_LINES,3,4)
        self.assertEqual((s.formats,s.components,s.source_bytes_per_row,s.bytes_per_stream_row),((10,),3,12,12))

    def test_invalid_widths(self):
        for width in (0,-1,True,1.5,'3',MAX_STRIDE+1):
            with self.subTest(width=width),self.assertRaises(ValueError):
                RowSpec(Layout.GRAY8,width,MAX_STRIDE)

    def test_invalid_strides(self):
        for stride in (0,2,True,4.0,'4',MAX_STRIDE+1):
            with self.subTest(stride=stride),self.assertRaises(ValueError):
                RowSpec(Layout.GRAY8,3,stride)

    def test_unknown_layout(self):
        with self.assertRaises(ValueError):
            RowSpec('automatic',3,4)

    def test_immutable_spec(self):
        s=RowSpec('gray8',3,4)
        with self.assertRaises(FrozenInstanceError):
            s.stride=1

    def test_invalid_spec_type(self):
        with self.assertRaises(TypeError):
            RowAssembler('gray8')

    def test_capacity_must_hold_whole_row(self):
        for layout in Layout:
            s=RowSpec(layout,3,4)
            with self.subTest(layout=layout),self.assertRaises(ValueError):
                RowAssembler(s,max_pending=s.source_bytes_per_row-1)

    def test_invalid_capacity(self):
        for value in (True,0,-1,12.0,MAX_PENDING+1):
            with self.subTest(value=value),self.assertRaises(ValueError):
                RowAssembler(RowSpec('gray8',3,4),max_pending=value)

    def test_invalid_max_rows(self):
        for value in (True,0,-1,1.0,MAX_ROWS+1):
            with self.subTest(value=value),self.assertRaises(ValueError):
                RowAssembler(RowSpec('gray8',3,4),max_rows=value)


class ReconstructionTests(unittest.TestCase):
    def test_gray_with_nonzero_padding(self):
        a=RowAssembler(RowSpec('gray8',3,4))
        a.push(header(),b'abc\xfe')
        r=a.pop_row()
        self.assertEqual(r.pixels,b'abc')
        self.assertEqual(r.padding,(b'\xfe',))
        self.assertEqual(r.sources[0].data,b'abc\xfe')
        self.assertEqual(r.sources[0].format_code,6)
        s=a.finish(expected_rows=1)
        self.assertEqual((s.input_bytes,s.pixel_bytes,s.padding_bytes),(4,3,1))

    def test_gray_without_padding(self):
        a=RowAssembler(RowSpec('gray8',3,3))
        a.push(header(stride=3),b'\x00\x80\xff')
        r=a.pop_row()
        self.assertEqual(r.pixels,b'\x00\x80\xff')
        self.assertEqual(r.padding,(b'',))
        a.finish(expected_rows=1)

    def test_separate_rgb_known_colors(self):
        a=RowAssembler(RowSpec('rgb8-planar',2,3))
        for code,data in ((3,b'\x0a\x28R'),(4,b'\x14\x32G'),(5,b'\x1e\x3cB')):
            a.push(header(code,2,3),data)
        r=a.pop_row()
        self.assertEqual(r.pixels,bytes((10,20,30,40,50,60)))
        self.assertEqual(r.padding,(b'R',b'G',b'B'))
        self.assertEqual(tuple(s.format_code for s in r.sources),(3,4,5))
        a.finish(expected_rows=1)

    def test_brg_is_planes_not_pixel_bgr(self):
        a=RowAssembler(RowSpec('brg8-lines',2,3))
        raw=bytes((30,60,255,10,40,254,20,50,253))
        a.push(header(10,2,3),raw)
        r=a.pop_row()
        self.assertEqual(r.pixels,bytes((10,20,30,40,50,60)))
        self.assertEqual(r.padding,(b'\xff',b'\xfe',b'\xfd'))
        self.assertEqual(r.sources[0].data,raw)
        a.finish(expected_rows=1)

    def test_gray_every_split_point(self):
        raw=b'abcXdefY'
        for split in range(len(raw)+1):
            with self.subTest(split=split):
                a=RowAssembler(RowSpec('gray8',3,4)); rows=[]
                for part in (raw[:split],raw[split:]):
                    a.push(header(),part); rows+=drain(a)
                self.assertEqual([r.pixels for r in rows],[b'abc',b'def'])
                self.assertEqual([r.index for r in rows],[0,1])
                self.assertEqual(b''.join(r.sources[0].data for r in rows),raw)
                a.finish(expected_rows=2)

    def test_brg_every_split_point(self):
        raw=b'bcBRreREgrGR'  # Two rows, each B/R/G with width=1,stride=2.
        for split in range(len(raw)+1):
            with self.subTest(split=split):
                a=RowAssembler(RowSpec('brg8-lines',1,2)); rows=[]
                for part in (raw[:split],raw[split:]):
                    a.push(header(10,1,2),part); rows+=drain(a)
                self.assertEqual([r.pixels for r in rows],[b'Brb',b'gGR'])
                self.assertEqual(b''.join(r.sources[0].data for r in rows),raw)
                a.finish(expected_rows=2)

    def test_separate_plane_orders_and_split_points(self):
        streams={3:b'abcRdefr',4:b'ghiGjklg',5:b'mnoBpqrb'}
        for order in itertools.permutations((3,4,5)):
            for split in range(9):
                with self.subTest(order=order,split=split):
                    a=RowAssembler(RowSpec('rgb8-planar',3,4)); rows=[]
                    for code in order:
                        for part in (streams[code][:split],streams[code][split:]):
                            a.push(header(code),part); rows+=drain(a)
                    expected=[bytes(v for triple in zip(*(streams[c][i:i+3] for c in (3,4,5))) for v in triple) for i in (0,4)]
                    self.assertEqual([r.pixels for r in rows],expected)
                    for component,code in enumerate((3,4,5)):
                        self.assertEqual(b''.join(r.sources[component].data for r in rows),streams[code])
                    a.finish(expected_rows=2)

    def test_byte_at_a_time(self):
        raw=bytes(range(36)); a=RowAssembler(RowSpec('brg8-lines',3,4)); rows=[]
        for byte in raw:
            a.push(header(10),bytes((byte,))); rows+=drain(a)
        self.assertEqual(b''.join(r.sources[0].data for r in rows),raw)
        a.finish(expected_rows=3)

    def test_odd_tail_survives_between_rows(self):
        raw=bytes(range(27)); a=RowAssembler(RowSpec('brg8-lines',3,3))
        a.push(header(10,3,3),raw[:10]); first=a.pop_row()
        self.assertEqual(a.pending_source,{10:raw[9:10]})
        self.assertIsNone(a.pop_row())
        a.push(header(10,3,3),raw[10:17])
        self.assertEqual(a.pending_source,{10:raw[9:17]})
        self.assertIsNone(a.pop_row())
        a.push(header(10,3,3),raw[17:]); rows=[first]+drain(a)
        self.assertEqual(b''.join(r.sources[0].data for r in rows),raw)
        a.finish(expected_rows=3)

    def test_unequal_channel_available_counts(self):
        a=RowAssembler(RowSpec('rgb8-planar',3,4))
        a.push(header(3),b'abcRdefr'); a.push(header(4),b'ghiG'); a.push(header(5),b'mnoB')
        self.assertEqual(a.pop_row().pixels,b'agmbhncio')
        self.assertEqual(a.pending_counts,{3:4,4:0,5:0})
        self.assertIsNone(a.pop_row())
        a.push(header(4),b'jklg'); a.push(header(5),b'pqrb')
        self.assertEqual(a.pop_row().pixels,b'djpekqflr')
        a.finish(expected_rows=2)

    def test_unknown_header_words_not_invented_as_row_numbers(self):
        a=RowAssembler(RowSpec('gray8',3,4))
        a.push(header(unknown=(0xffffffff,0x41535001)),b'ab')
        a.push(header(unknown=(77,13)),b'cX')
        self.assertEqual(a.pop_row().pixels,b'abc')
        a.finish(expected_rows=1)

    def test_input_unchanged(self):
        h=header(10); raw=bytes(range(12)); block=ImageBlock(h,raw); original=block.to_payload()
        a=RowAssembler(RowSpec('brg8-lines',3,4)); a.push_block(block); a.pop_row(); a.finish()
        self.assertEqual(block.to_payload(),original)

    def test_synthetic_long_stream_small_buffer(self):
        a=RowAssembler(RowSpec('gray8',1232,1232),max_pending=2464)
        h=header(6,1232,1232)
        for index in range(1753):
            data=bytes((index%256,))*1232
            a.push(h,data)
            r=a.pop_row()
            self.assertEqual((r.index,r.pixels),(index,data))
            self.assertEqual(a.pending_counts,{6:0})
        self.assertEqual(a.finish(expected_rows=1753).input_bytes,1232*1753)

    def test_large_row_and_queue_compaction(self):
        width=MAX_STRIDE
        a=RowAssembler(RowSpec('gray8',width,width),max_pending=width*4)
        a.push(header(6,width,width),b'A'*(width*3))
        self.assertEqual(a.pop_row().pixels,b'A'*width)
        self.assertEqual(a.pop_row().pixels,b'A'*width)
        a.push(header(6,width,width),b'B'*width)
        self.assertEqual([r.pixels[:1] for r in drain(a)],[b'A',b'B'])
        a.finish(expected_rows=4)

    def test_seeded_fragment_corpus(self):
        rng=random.Random(1136)
        for layout in Layout:
            for trial in range(50):
                width=rng.randint(1,19); stride=width+rng.randint(0,5); n=rng.randint(1,15)
                spec=RowSpec(layout,width,stride); a=RowAssembler(spec)
                streams={c:rng.randbytes(spec.bytes_per_stream_row*n) for c in spec.formats}
                offsets={c:0 for c in streams}; rows=[]
                while available:=[c for c in streams if offsets[c]<len(streams[c])]:
                    code=rng.choice(available); start=offsets[code]; end=min(start+rng.randint(1,23),len(streams[code]))
                    a.push(header(code,width,stride),streams[code][start:end]); offsets[code]=end
                    rows+=drain(a)
                with self.subTest(layout=layout,trial=trial):
                    self.assertEqual(len(rows),n)
                    for channel,code in enumerate(spec.formats):
                        self.assertEqual(b''.join(r.sources[channel].data for r in rows),streams[code])
                    for row in rows:
                        base=row.index*spec.bytes_per_stream_row
                        if layout==Layout.BRG8_LINES:
                            planes=[streams[10][base+k*stride:base+k*stride+width] for k in (1,2,0)]
                        else:
                            planes=[streams[c][base:base+width] for c in spec.formats]
                        expected=bytes(v for pixel in zip(*planes) for v in pixel)
                        self.assertEqual(row.pixels,expected)
                    summary=a.finish(expected_rows=n)
                    self.assertEqual(summary.input_bytes,summary.pixel_bytes+summary.padding_bytes)


class ErrorAndLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.a=RowAssembler(RowSpec('gray8',3,4))

    def test_empty_input_not_eof(self):
        self.a.push(header(),b'')
        self.assertIsNone(self.a.pop_row())
        self.a.push(header(),b'abcX')
        self.assertEqual(self.a.pop_row().pixels,b'abc')

    def test_empty_stream_explicit_finish(self):
        s=self.a.finish(expected_rows=0)
        self.assertEqual((s.rows,s.input_bytes,s.padding_bytes),(0,0,0))

    def test_finish_without_known_height_does_not_invent_one(self):
        self.assertIsNone(self.a.finish().expected_rows)

    def test_short_gray_row_retained(self):
        self.a.push(header(),b'abc')
        self.assertIsNone(self.a.pop_row())
        with self.assertRaises(RowDataError): self.a.finish()
        self.assertEqual(self.a.pending_source,{6:b'abc'})

    def test_short_brg_row_retained(self):
        a=RowAssembler(RowSpec('brg8-lines',3,4)); a.push(header(10),b'12345678901')
        self.assertIsNone(a.pop_row())
        with self.assertRaises(RowDataError): a.finish()
        self.assertEqual(a.pending_counts,{10:11})

    def test_missing_plane_not_padded(self):
        a=RowAssembler(RowSpec('rgb8-planar',3,4)); a.push(header(3),b'abcR'); a.push(header(4),b'defG')
        self.assertIsNone(a.pop_row())
        with self.assertRaises(RowDataError): a.finish()
        self.assertEqual(a.pending_counts,{3:4,4:4,5:0})

    def test_drain_before_finish(self):
        self.a.push(header(),b'abcX')
        with self.assertRaises(DrainRequired): self.a.finish(expected_rows=1)
        self.assertEqual(self.a.pop_row().pixels,b'abc')
        self.a.finish(expected_rows=1)

    def test_extra_whole_row_not_treated_as_padding(self):
        self.a.push(header(),b'abcXdefY')
        self.assertEqual([r.pixels for r in drain(self.a)],[b'abc',b'def'])
        with self.assertRaisesRegex(RowDataError,'expected 1, emitted 2'):
            self.a.finish(expected_rows=1)

    def test_missing_whole_row(self):
        self.a.push(header(),b'abcX'); self.a.pop_row()
        with self.assertRaisesRegex(RowDataError,'expected 2, emitted 1'):
            self.a.finish(expected_rows=2)

    def test_row_limit_retains_next_row(self):
        a=RowAssembler(RowSpec('gray8',3,4),max_rows=1); a.push(header(),b'abcXdefY'); a.pop_row()
        with self.assertRaises(RowDataError): a.pop_row()
        self.assertEqual(a.pending_source,{6:b'defY'})

    def test_failed_stream_terminal(self):
        self.a.push(header(),b'a')
        with self.assertRaises(RowDataError): self.a.finish()
        for action in (lambda:self.a.push(header(),b'bcd'),self.a.pop_row,self.a.finish):
            with self.assertRaises(RuntimeError): action()

    def test_closed_stream_terminal(self):
        self.a.finish()
        for action in (lambda:self.a.push(header(),b''),self.a.pop_row,self.a.finish):
            with self.assertRaises(RuntimeError): action()

    def test_unsupported_formats_no_fallback(self):
        for code in (0,1,2,7,8,9,11,12,13,0xffffffff):
            a=RowAssembler(RowSpec('gray8',3,4))
            with self.subTest(code=code),self.assertRaises(RowDataError):
                a.push(header(code),b'abcX')
            self.assertEqual(a.pending_counts,{6:0})

    def test_profile_mixing_rejected(self):
        a=RowAssembler(RowSpec('rgb8-planar',3,4)); a.push(header(3),b'abcR')
        with self.assertRaises(RowDataError): a.push(header(10),b'0'*12)
        self.assertEqual(a.pending_source,{3:b'abcR',4:b'',5:b''})

    def test_factor_other_than_one_rejected(self):
        for factor in (0,2,8,0xffffffff):
            a=RowAssembler(RowSpec('gray8',3,4))
            with self.subTest(factor=factor),self.assertRaises(RowDataError):
                a.push(header(factor=factor),b'abcX')

    def test_width_change_retains_prior_data(self):
        self.a.push(header(),b'a')
        with self.assertRaises(RowDataError): self.a.push(header(width=2),b'bcX')
        self.assertEqual(self.a.pending_source,{6:b'a'})

    def test_stride_change_rejected(self):
        with self.assertRaises(RowDataError): self.a.push(header(stride=5),b'abcXY')

    def test_type_error_does_not_mutate(self):
        for data in (bytearray(b'abcX'),memoryview(b'abcX'),'abcX',None):
            with self.subTest(data=type(data)),self.assertRaises(TypeError):
                self.a.push(header(),data)
        with self.assertRaises(TypeError): self.a.push(None,b'abcX')
        self.a.push(header(),b'abcX'); self.assertEqual(self.a.pop_row().pixels,b'abc')

    def test_bad_convenience_types(self):
        for call in (self.a.push_block,self.a.push_frame):
            with self.assertRaises(TypeError): call(None)

    def test_capacity_backpressure_atomic_retry(self):
        a=RowAssembler(RowSpec('gray8',3,4),max_pending=4); a.push(header(),b'abcX')
        with self.assertRaises(BufferFull): a.push(header(),b'defY')
        self.assertEqual(a.pending_source,{6:b'abcX'})
        a.pop_row(); a.push(header(),b'defY'); self.assertEqual(a.pop_row().pixels,b'def')
        self.assertEqual(a.finish(expected_rows=2).input_bytes,8)

    def test_oversized_chunk_split_explicitly(self):
        a=RowAssembler(RowSpec('gray8',3,4),max_pending=4)
        with self.assertRaises(BufferFull): a.push(header(),b'abcXdefY')
        self.assertEqual(a.pending_counts,{6:0})
        for part in (b'abcX',b'defY'): a.push(header(),part); a.pop_row()
        a.finish(expected_rows=2)

    def test_capacity_aggregate_across_channels(self):
        a=RowAssembler(RowSpec('rgb8-planar',3,4),max_pending=12)
        a.push(header(3),b'abcRdefr'); a.push(header(4),b'ghiG')
        with self.assertRaises(BufferFull): a.push(header(5),b'mnoB')
        self.assertEqual(a.pending_counts,{3:8,4:4,5:0})
        self.assertIsNone(a.pop_row())  # Caller must not drop red bytes to proceed.

    def test_pending_snapshot_not_mutable_alias(self):
        self.a.push(header(),b'ab'); snap=self.a.pending_source; snap[6]=b'xx'
        counts=self.a.pending_counts; counts[6]=999
        self.assertEqual(self.a.pending_source,{6:b'ab'})
        self.assertEqual(self.a.pending_counts,{6:2})

    def test_invalid_expected_height_recoverable(self):
        for value in (True,-1,1.0,MAX_ROWS+1):
            with self.subTest(value=value),self.assertRaises(ValueError):
                self.a.finish(expected_rows=value)
        self.a.finish(expected_rows=0)

    def test_non_image_event_rejected(self):
        with self.assertRaises(RowDataError): self.a.push_frame(frame(header(),b'abcX',operation=11))

    def test_error_status_rejected(self):
        with self.assertRaises(RowDataError): self.a.push_frame(frame(header(),b'abcX',status=1))

    def test_short_subheader_rejected(self):
        f=Frame(WireHeader((MAGIC,5,0,0,0,3,0,0)),b'bad')
        with self.assertRaises(RowDataError): self.a.push_frame(f)

    def test_wire_to_rows_in_seven_byte_fragments(self):
        packets=[frame(header(code,2,3),data) for code,data in ((5,b'30B60b'),(3,b'10R40r'),(4,b'20G50g'))]
        wire=b''.join(p.to_wire() for p in packets)
        decoder=FrameDecoder(); a=RowAssembler(RowSpec('rgb8-planar',2,3)); rows=[]
        for pos in range(0,len(wire),7):
            for f in decoder.feed(wire[pos:pos+7]):
                a.push_frame(f); rows+=drain(a)
        decoder.finish(); a.finish(expected_rows=2)
        self.assertEqual([r.pixels for r in rows],[b'123000',b'456000'])
        # No EndPage/EndJob was sent: these checks cannot prove job completion.


if __name__=='__main__':
    unittest.main()
