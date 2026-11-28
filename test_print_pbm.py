"""Packed PBM tests. Synthetic pixels only; no I/O or external codec."""
import random
import unittest
from unittest.mock import patch

from driver_reimplementation import print_pbm as pbm
from driver_reimplementation.print_input import prepare_job
from driver_reimplementation.print_job import CODECS, build_job
from driver_reimplementation.print_render import RenderPlan
from driver_reimplementation.print_zjs import MonoPage, WireFault


def settings(w, h):
    return MonoPage(w, h, 600, 600, 9, 7, 0, 0)


def convert(raw, w=1, h=1, codec='two-line-tp'):
    return pbm.page_from_pbm(raw, settings(w,h), stripe_height=3, codec=codec)


class PackedPageTests(unittest.TestCase):
    def test_all_width_residues_all_codecs_vs_independent_gray_pipeline(self):
        rng = random.Random(1136)
        plan = RenderPlan(0, False, 0, 0, 'threshold', 128, 0, 0)
        for w in range(1,66):
            h = 5
            stride = (w+7)//8
            src = rng.randbytes(h*stride)
            # Decode one bit at a time. Ignore undefined row-end bits.
            gray = bytes(0 if src[y*stride+x//8] & (128 >> (x%8)) else 255
                         for y in range(h) for x in range(w))
            p4 = f'P4\n{w} {h}\n'.encode()+src
            p5 = f'P5\n{w} {h}\n255\n'.encode()+gray
            for codec in CODECS:
                with self.subTest(w=w,codec=codec):
                    expected = prepare_job((p5,),settings(w,h),plan,stripe_height=3,codec=codec,max_job_bytes=4096)
                    page = convert(p4,w,h,codec)
                    self.assertEqual(page,expected.rendered[0].raster)
                    self.assertEqual(build_job((page,),max_job_bytes=4096),expected.job)

    def test_raster_bytes_are_not_header_syntax(self):
        for x in range(256):
            page = convert(b'P4\r\n#before width\r8 \n#before height\n1\r'+bytes([x]),8,1)
            self.assertEqual(page.bitmap,bytes([x,0,0,0]))
        self.assertEqual(convert(b'P4\n8 1\r\n',8,1).bitmap,b'\n\x00\x00\x00')

    def test_undefined_low_bits_masked_on_every_row(self):
        self.assertEqual(convert(b'P4\n9 2\n\xff\x7f\x00\xff',9,2).bitmap,bytes.fromhex('ff00000000800000'))

    def test_bad_containers_and_wrong_dimensions(self):
        valid = b'P4\n1 1\n\xff'
        for raw in [valid[:i] for i in range(len(valid))]+[valid+valid,valid+b'\n',bytearray(valid),
                    b'P1\n1 1\n1',b'P4\n+1 1\n\x80',b'P4\n1#x\n1\n\x80',b'P4\n1 0\n',
                    b'P4\n000001 1\n\xff',b'P4\n2 1\n\xff',b'P4\n1 1\r\n\xff']:
            with self.subTest(raw=raw),self.assertRaises(WireFault):convert(raw)

    def test_bounded_before_allocation_and_codec(self):
        for raw,w,h in ((b'P4\n65535 1\n',65535,1),(b'P4\n32000 32000\n',32000,32000)):
            with self.assertRaises(WireFault):convert(raw,w,h)
        with self.assertRaises(WireFault):convert(b'P4\n1 1\n\x80',codec='auto')
        with patch.object(pbm,'MAX_HEADER',7):
            self.assertEqual(convert(b'P4\n1 1\n\xff').bitmap,b'\x80\0\0\0')
            with self.assertRaises(WireFault):convert(b'P4\n 1 1\n\xff')

if __name__=='__main__':unittest.main()
