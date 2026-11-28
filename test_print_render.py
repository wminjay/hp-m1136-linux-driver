"""Declared rendering semantics, independent traversal oracle, valid job decode."""
import dataclasses
import hashlib
import os
from pathlib import Path
import random
import struct
import subprocess
import unittest
from driver_reimplementation.print_render import GrayRaster,RenderPlan,render,BAYER4
from driver_reimplementation.print_zjs import MonoPage,WireFault,decode_stream
from driver_reimplementation.print_job import build_job,PROLOGUE
from driver_reimplementation.print_jbig_tpb import encode


def settings(w,h):return MonoPage(w,h,600,600,9,7,0,0)
def plan(rot=0,mirror=False,left=0,top=0,method='threshold',threshold=128,px=0,py=0):
    return RenderPlan(rot,mirror,left,top,method,threshold,px,py)
def render_page(src,s,p):return render(src,s,p,stripe_height=128,codec='two-line-tp')


def reference(exe,src,s,p,*,environment=None):
    args=(src.width,src.height,src.stride,int(src.row_order=='bottom-up'),s.width,s.height,p.rotation//90,int(p.mirror_x),p.left,p.top,int(p.method=='bayer4'),p.threshold or 0,p.phase_x,p.phase_y)
    request=struct.pack('>4s14I',b'GRF1',*args)+src.data
    q=subprocess.run([str(exe)],input=request,capture_output=True,timeout=60,env=environment)
    if q.returncode or q.stderr:raise AssertionError((q.returncode,q.stderr))
    if len(q.stdout)!=s.raster_width//8*s.height:raise AssertionError('Wrong rendered extent')
    return q.stdout


def public_decode(exe,w,h,l,encoded,*,environment=None):
    q=subprocess.run([str(exe)],input=f'D {w} {h} {l} 1 '+encoded.hex()+'\n',text=True,capture_output=True,timeout=60,env=environment)
    if q.returncode or q.stderr:raise AssertionError((q.returncode,q.stderr))
    return bytes.fromhex(q.stdout.strip())


class SourceTests(unittest.TestCase):
    def test_exact_source_extent(self):
        for data in (b'',b'\0\0\0',bytearray(b'\0\0'),memoryview(b'\0\0')):
            with self.assertRaises(WireFault):GrayRaster(2,1,2,'top-down',data)
    def test_geometry_and_order_rejected(self):
        for args in ((True,1,1,'top-down',b'\0'),(2,1,1,'top-down',b'\0'),(1,0,1,'top-down',b''),(1,1,1,'auto',b'\0'),(65535,65535,65535,'top-down',b'')):
            with self.assertRaises(WireFault):GrayRaster(*args)
    def test_original_padding_retained(self):
        src=GrayRaster(1,2,3,'top-down',b'\0\xde\xad\xff\xbe\xef')
        result=render_page(src,settings(1,2),plan())
        self.assertIs(result.source,src);self.assertEqual(result.source.data,b'\0\xde\xad\xff\xbe\xef')
        self.assertEqual(result.raster.bitmap,b'\x80\0\0\0'+b'\0'*4)
    def test_frozen_source_and_plan(self):
        src=GrayRaster(1,1,1,'top-down',b'\0');p=plan()
        with self.assertRaises(dataclasses.FrozenInstanceError):src.data=b'\xff'
        with self.assertRaises(dataclasses.FrozenInstanceError):p.rotation=90
    def test_invalid_plan(self):
        for kw in (dict(rot=45),dict(rot=True),dict(mirror=1),dict(left=-1),dict(top=65536),dict(method='auto'),dict(px=4),dict(py=True)):
            with self.assertRaises(WireFault):plan(**kw)
    def test_no_ignored_parameters(self):
        for threshold in (0,256,None,True,128.0):
            with self.assertRaises(WireFault):plan(threshold=threshold)
        with self.assertRaises(WireFault):plan(px=1)
        with self.assertRaises(WireFault):plan(method='bayer4',threshold=128)
    def test_explicit_arguments(self):
        with self.assertRaises(TypeError):RenderPlan()
        src=GrayRaster(1,1,1,'top-down',b'\0')
        with self.assertRaises(TypeError):render(src,settings(1,1),plan())


class RenderTests(unittest.TestCase):
    def test_threshold_boundary(self):
        src=GrayRaster(4,1,4,'top-down',bytes((0,127,128,255)))
        self.assertEqual(render_page(src,settings(4,1),plan()).raster.bitmap,b'\xc0\0\0\0')
    def test_bayer_golden_halfgray(self):
        src=GrayRaster(4,4,4,'top-down',b'\x80'*16)
        result=render_page(src,settings(4,4),plan(method='bayer4',threshold=None))
        self.assertEqual(result.raster.bitmap,b'\x50\0\0\0\xa0\0\0\0'*2)
    def test_bayer_rank_permutation_and_all_levels(self):
        self.assertEqual(sorted(v for row in BAYER4 for v in row),list(range(16)))
        for gray in range(256):
            out=render_page(GrayRaster(4,4,4,'top-down',bytes((gray,))*16),settings(4,4),plan(method='bayer4',threshold=None)).raster.bitmap
            self.assertEqual(sum(v.bit_count() for v in out),sum(gray<8+16*r for r in range(16)))
    def test_black_white_endpoints(self):
        for method,cut in (('threshold',128),('bayer4',None)):
            for gray,b in ((0,0xff),(255,0)):
                src=GrayRaster(8,2,8,'top-down',bytes((gray,))*16)
                self.assertEqual(render_page(src,settings(8,2),plan(method=method,threshold=cut)).raster.bitmap,(bytes((b,))+b'\0'*3)*2)
    def test_clockwise_rotations_golden(self):
        src=GrayRaster(2,3,2,'top-down',b'\0\xff\xff\0\0\0')
        for angle,rows in ((0,(0x80,0x40,0xc0)),(90,(0xa0,0xc0)),(180,(0xc0,0x80,0x40)),(270,(0x60,0xa0))):
            w,h=(3,2) if angle%180 else (2,3)
            self.assertEqual(render_page(src,settings(w,h),plan(rot=angle)).raster.bitmap,b''.join(bytes((b,))+b'\0'*3 for b in rows))
    def test_mirror_before_rotation(self):
        src=GrayRaster(2,3,2,'top-down',b'\0\xff\xff\0\0\0')
        self.assertEqual(render_page(src,settings(3,2),plan(rot=90,mirror=True)).raster.bitmap,b'\xc0\0\0\0\xa0\0\0\0')
    def test_bottom_up_is_storage_order_not_an_extra_rotation(self):
        a=GrayRaster(2,3,4,'top-down',b'\0\xffxx\xff\0yy\0\0zz')
        b=GrayRaster(2,3,4,'bottom-up',b'\0\0zz\xff\0yy\0\xffxx')
        self.assertEqual(render_page(a,settings(3,2),plan(rot=90)).raster.bitmap,render_page(b,settings(3,2),plan(rot=90)).raster.bitmap)
        self.assertNotEqual(a.data,b.data)
    def test_explicit_white_canvas_and_stride(self):
        src=GrayRaster(2,2,2,'top-down',b'\0'*4)
        expected=b'\0'*4+b'\x18\0\0\0'*2+b'\0'*4
        self.assertEqual(render_page(src,settings(9,4),plan(left=3,top=1)).raster.bitmap,expected)
    def test_dither_phase_uses_destination_coordinates(self):
        src=GrayRaster(1,1,1,'top-down',b'\x80')
        self.assertEqual(render_page(src,settings(2,1),plan(left=1,method='bayer4',threshold=None)).raster.bitmap,b'\x40\0\0\0')
        self.assertEqual(render_page(src,settings(2,1),plan(left=1,method='bayer4',threshold=None,px=1)).raster.bitmap,b'\0'*4)
    def test_no_clipping_or_automatic_fit(self):
        src=GrayRaster(2,3,2,'top-down',b'\0'*6)
        for s,p in ((settings(1,3),plan()),(settings(2,3),plan(left=1)),(settings(2,3),plan(rot=90)),(settings(2,3),plan(top=1))):
            with self.assertRaises(WireFault):render_page(src,s,p)
    def test_output_budget_and_codec_validated(self):
        src=GrayRaster(1,1,1,'top-down',b'\0')
        for s in (settings(65535,1),settings(32768,4096)):
            with self.assertRaises(WireFault):render_page(src,s,plan())
        for stripe,codec in ((0,'two-line-tp'),(128,'auto'),(True,'three-line')):
            with self.assertRaises(WireFault):render(src,settings(1,1),plan(),stripe_height=stripe,codec=codec)
    def test_determinism_and_no_source_mutation_on_failure(self):
        src=GrayRaster(3,2,3,'top-down',bytes(range(6)));p=plan(method='bayer4',threshold=None)
        a=render_page(src,settings(3,2),p)
        with self.assertRaises(WireFault):render_page(src,settings(2,2),p)
        self.assertEqual(a,render_page(src,settings(3,2),p));self.assertEqual(src.data,bytes(range(6)))
    def test_exact_dataclasses_required(self):
        src=GrayRaster(1,1,1,'top-down',b'\0')
        for args in ((None,settings(1,1),plan()),(src,None,plan()),(src,settings(1,1),None)):
            with self.assertRaises(WireFault):render(*args,stripe_height=128,codec='two-line-tp')


class ReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.executables={}
        for label,key in (('render','M1136_RENDER_REFERENCE'),('job','M1136_PRINT_JOB_REFERENCE')):
            name=os.environ.get(key+'_BIN');expected=os.environ.get(key+'_SHA256')
            if not name or not expected:raise RuntimeError('Explicit trusted render/job reference paths and hashes required')
            p=Path(name)
            if not p.is_absolute() or hashlib.sha256(p.read_bytes()).hexdigest()!=expected:raise RuntimeError('Reference binary changed')
            cls.executables[label]=p
    def test_seeded_geometry_storage_and_quantization(self):
        rng=random.Random(11361109)
        for _ in range(200):
            w=rng.randrange(1,34);h=rng.randrange(1,26);stride=w+rng.randrange(5);rot=rng.choice((0,90,180,270));mirror=bool(rng.randrange(2))
            src=GrayRaster(w,h,stride,rng.choice(('top-down','bottom-up')),rng.randbytes(stride*h))
            left=rng.randrange(4);top=rng.randrange(4);tw,th=(h,w) if rot%180 else (w,h)
            s=settings(tw+left+rng.randrange(4),th+top+rng.randrange(4));method=rng.choice(('threshold','bayer4'))
            p=plan(rot,mirror,left,top,method,rng.randrange(1,256) if method=='threshold' else None,0 if method=='threshold' else rng.randrange(4),0 if method=='threshold' else rng.randrange(4))
            self.assertEqual(render_page(src,s,p).raster.bitmap,reference(self.executables['render'],src,s,p))
    def test_every_phase_rotation_mirror(self):
        src=GrayRaster(5,3,7,'bottom-up',bytes((i*29)%256 for i in range(21)))
        for rot in (0,90,180,270):
            for mirror in (False,True):
                for px in range(4):
                    for py in range(4):
                        p=plan(rot,mirror,2,3,'bayer4',None,px,py);tw,th=(3,5) if rot%180 else (5,3);s=settings(tw+4,th+5)
                        self.assertEqual(render_page(src,s,p).raster.bitmap,reference(self.executables['render'],src,s,p))
    def test_render_jbig_job_extraction_and_decode(self):
        src=GrayRaster(17,33,20,'bottom-up',random.Random(12).randbytes(660));s=settings(40,24)
        result=render_page(src,s,plan(90,True,3,2,'bayer4',None,1,2));expected=reference(self.executables['render'],src,s,result.plan)
        job=build_job((result.raster,),max_job_bytes=10000);chunks=decode_stream(job[len(PROLOGUE):])
        encoded=encode(result.raster.bitmap,s.raster_width,s.height,stripe_height=128,max_output=10000)
        bih=next(c.data for c in chunks if c.kind==4);hid=b''.join(c.data for c in chunks if c.kind==5);n=len(encoded)-20
        self.assertEqual(hid[n:],b'\0'*((-n)%16));self.assertEqual(bih+hid[:n],encoded)
        self.assertEqual(public_decode(self.executables['job'],s.raster_width,s.height,128,bih+hid[:n]),expected)
        self.assertIs(result.source,src)


if __name__=='__main__':unittest.main()
