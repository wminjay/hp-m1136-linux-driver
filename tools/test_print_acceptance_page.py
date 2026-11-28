"""Local synthetic page tests; no printer, backend, socket or subprocess."""
import hashlib
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import zlib
from tools import prepare_print_acceptance_page as page
from driver_reimplementation.print_input import parse_pgm


class AcceptancePageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pgm,cls.geometry=page.make_pattern()
        cls.image=parse_pgm(cls.pgm).raster

    def pixel(self,x,y):
        return self.image.data[page.px(y)*page.WIDTH+page.px(x)]

    def test_fixed_page_geometry_and_density(self):
        g=self.geometry
        self.assertEqual((self.image.width,self.image.height),(4961,7016))
        self.assertEqual(g['horizontal_ruler_pixels'],2362)
        self.assertEqual(g['vertical_ruler_pixels'],2362)
        self.assertAlmostEqual(g['horizontal_ruler_mm'],99.9913333333)
        self.assertLess(g['black_fraction'],0.03)
        self.assertFalse(g['physical_geometry_and_polarity_verified'])
        self.assertFalse(g['printing_authorized'])
        raw=self.image.data
        self.assertEqual(raw.count(0)+raw.count(255),len(raw))
        self.assertEqual(raw.count(0),g['black_pixels'])

    def test_white_margin_polarity_patterns_and_one_pixel_line(self):
        self.assertEqual(self.pixel(5,5),255)
        self.assertEqual(self.pixel(10,10),0)
        self.assertEqual(self.pixel(200,287),0)
        self.assertEqual(self.pixel(201,288),255)
        self.assertEqual(self.pixel(66,101),0)
        self.assertEqual(self.pixel(106,101),255)
        raw=self.image.data; w=self.image.width
        self.assertEqual(raw[(page.px(100)+10)*w+page.px(145)+10],0)
        self.assertEqual(raw[(page.px(100)+10)*w+page.px(146)+10],255)
        self.assertEqual(raw[page.px(150)*w+page.px(100)],0)
        self.assertEqual(raw[(page.px(150)+1)*w+page.px(100)],255)

    def test_deterministic_source(self):
        again,geometry=page.make_pattern()
        self.assertEqual(hashlib.sha256(again).digest(),hashlib.sha256(self.pgm).digest())
        self.assertEqual(geometry,self.geometry)

    def test_glyphs_and_no_clipping(self):
        for char,rows in page.FONT.items():
            self.assertEqual(len(rows),7,char)
            self.assertTrue(all(type(r) is int and 0<=r<32 for r in rows),char)
        c=page.Canvas(100,100)
        for args in ((-1,0,1,1),(99,0,2,1),(0,100,1,1),(0,0,0,1),(True,0,1,1)):
            with self.assertRaises(ValueError): c.rect(*args)
        with self.assertRaises(ValueError): c.text(0,0,'?',1)
        with self.assertRaises(ValueError): c.text(99,0,'A',1)
        for n in (True,-1,1.0):
            with self.assertRaises(ValueError): page.px(n)

    def test_png_matches_packed_mark_bits_not_an_independent_redraw(self):
        png=page.png_preview(b'\x80\x00\x00\x00\x00\x00\x80\x00',32,17,2)
        self.assertEqual(png[:8],b'\x89PNG\r\n\x1a\n')
        pos=8; chunks={}
        while pos<len(png):
            n=struct.unpack('>I',png[pos:pos+4])[0];kind=png[pos+4:pos+8];body=png[pos+8:pos+8+n]
            crc=struct.unpack('>I',png[pos+8+n:pos+12+n])[0]
            self.assertEqual(crc,zlib.crc32(kind+body)&0xffffffff)
            chunks[kind]=body;pos+=n+12
        self.assertEqual(pos,len(png))
        self.assertEqual(struct.unpack('>IIBBBBB',chunks[b'IHDR']),(17,2,1,0,0,0,0))
        self.assertEqual(zlib.decompress(chunks[b'IDAT']),b'\0\x7f\xff\xff\0\xff\xff\x7f')
        self.assertEqual(struct.unpack('>IIB',chunks[b'pHYs']),(23622,23622,1))
        for args in ((b'',32,17,0),(b'x',32,17,2),(b'',0,0,0),(bytearray(4),32,17,1)):
            with self.assertRaises(ValueError): page.png_preview(*args)

    def test_existing_directory_file_and_dangling_link_refused_before_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);f=root/'canary';f.write_bytes(b'unchanged')
            link=root/'link';link.symlink_to(root/'absent')
            with patch.object(page,'make_pattern',side_effect=AssertionError('must not render')):
                for target in (root,f,link):
                    with self.assertRaises(FileExistsError): page.prepare(target)
            self.assertEqual(f.read_bytes(),b'unchanged')
            self.assertTrue(link.is_symlink())
            self.assertFalse((root/'absent').exists())

    def test_umask_restored_on_preparation_failure(self):
        old=os.umask(0o022)
        try:
            with patch.object(page,'_prepare',side_effect=OSError('model failure')):
                with self.assertRaises(OSError): page.prepare('/unused-model-path')
            current=os.umask(0o022)
            self.assertEqual(current,0o022)
        finally: os.umask(old)


if __name__=='__main__': unittest.main()
