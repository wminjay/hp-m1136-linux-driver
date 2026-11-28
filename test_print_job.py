"""Offline true-image job/TP tests; requires explicit trusted reference binary."""
import dataclasses
import hashlib
import os
from pathlib import Path
import random
import subprocess
import unittest
from driver_reimplementation import print_jbig,print_jbig_tpb
from driver_reimplementation.print_job import RasterPage,build_job,PROLOGUE,BASELINE,TWO_LINE_TP
from driver_reimplementation.print_zjs import MonoPage,WireFault,BIH,decode_stream,mono_fragment,JbigFraming


def bitmap(w,h,kind,seed=1136):
    r=random.Random(seed);stride=(w+7)//8;b=bytearray(stride*h)
    for y in range(h):
        for x in range(w):
            bit={'zero':0,'one':1,'checker':(x+y)&1,'vertical':x&1,'horizontal':y&1,'diagonal':int(x==y%w),'random':r.randrange(2)}[kind]
            b[y*stride+x//8]|=bit<<(7-x%8)
    return bytes(b)


def reference(exe,request,*,environment=None):
    p=subprocess.run([str(exe)],input=request,text=True,capture_output=True,timeout=60,env=environment)
    if p.returncode or p.stderr:raise AssertionError((p.returncode,p.stderr))
    return bytes.fromhex(p.stdout.strip())


def codec_request(op,w,h,l,raw,mode=1): return f'{op} {w} {h} {l} {mode} '+raw.hex()+'\n'


def job_request(pages):
    lines=[f'J {len(pages)}']
    for p in pages:
        s=p.settings
        values=(s.width,s.height,s.resolution_x,s.resolution_y,s.paper,s.source,s.media,s.toner_save,p.stripe_height,int(p.codec==TWO_LINE_TP))
        lines.append(' '.join(map(str,values))+' '+p.bitmap.hex())
    return '\n'.join(lines)+'\n'


def page(w=32,h=3,codec=TWO_LINE_TP,pattern='diagonal',stripe=2):
    s=MonoPage(w,h,600,600,9,7,0,0)
    return RasterPage(s,bitmap(s.raster_width,h,pattern),stripe,codec)


class TpbTests(unittest.TestCase):
    def test_header_is_explicit_fixed_two_line_profile(self):
        x=print_jbig_tpb.encode(b'\0',1,1,stripe_height=128,max_output=100)
        self.assertEqual(BIH.unpack(x[:20]),(0,0,1,0,1,1,128,0,0,3,0x5c))
    def test_zero_pixel_golden(self):
        self.assertEqual(print_jbig_tpb.encode(b'\0',1,1,stripe_height=1,max_output=22).hex(),'000001000000000100000001000000010000035cff02')
    def test_type_and_range(self):
        for value in (True,0,-1,65536,2.5):
            for key in ('width','height','stripe_height'):
                kw=dict(width=1,height=1,stripe_height=1,max_output=100);kw[key]=value
                with self.assertRaises(WireFault):print_jbig_tpb.encode(b'\0',**kw)
    def test_exact_immutable_rows(self):
        for b in (b'',b'\0\0',bytearray(b'\0'),memoryview(b'\0')):
            with self.assertRaises(WireFault):print_jbig_tpb.encode(b,1,1,stripe_height=1,max_output=100)
    def test_nonzero_unused_bits_rejected(self):
        with self.assertRaises(WireFault):print_jbig_tpb.encode(b'\x81',1,1,stripe_height=1,max_output=100)
    def test_budgets(self):
        for n in (21,True,16777217):
            with self.assertRaises(WireFault):print_jbig_tpb.encode(b'\0',1,1,stripe_height=1,max_output=n)
        with self.assertRaises(WireFault):print_jbig_tpb.encode(b'\0\0',1,2,stripe_height=1,max_output=22)
        with self.assertRaises(WireFault):print_jbig_tpb.encode(b'',65535,65535,stripe_height=1,max_output=100)
    def test_no_inter_call_state_or_source_change(self):
        raw=bitmap(17,33,'random');saved=raw
        a=print_jbig_tpb.encode(raw,17,33,stripe_height=7,max_output=10000)
        print_jbig_tpb.encode(b'\x80',1,1,stripe_height=1,max_output=100)
        self.assertEqual(a,print_jbig_tpb.encode(raw,17,33,stripe_height=7,max_output=10000));self.assertEqual(raw,saved)
    def test_typical_rows_are_compressed_not_missing(self):
        raw=b'\0'*4096
        self.assertLess(len(print_jbig_tpb.encode(raw,256,128,stripe_height=128,max_output=10000)),100)


class JobTests(unittest.TestCase):
    def test_single_baseline_matches_previous_fragment(self):
        p=page(codec=BASELINE);s=p.settings;j=print_jbig.encode(p.bitmap,s.raster_width,s.height,stripe_height=2,max_output=10000)
        self.assertEqual(build_job((p,),max_job_bytes=10000),PROLOGUE+mono_fragment(s,JbigFraming(j[:20],j[20:])))
    def test_one_document_multiple_pages_order(self):
        output=build_job((page(),page(w=64,h=5,codec=BASELINE)),max_job_bytes=10000)
        self.assertEqual(output[:len(PROLOGUE)],PROLOGUE)
        c=decode_stream(output[len(PROLOGUE):]);self.assertEqual([v.kind for v in c],[0,2,4,5,6,3,2,4,5,6,3,1])
        self.assertEqual([(v.identifier,v.value) for v in c[0].items],[(1,0),(0,0),(2,1)])
    def test_no_invented_eoj_or_metadata_suffix(self):
        out=build_job((page(),),max_job_bytes=10000)
        self.assertEqual(out[-16:].hex(),'00000010000000010000000000005a5a')
        self.assertNotIn(b'@PJL EOJ',out);self.assertNotIn(b'JOBNAME',out)
    def test_empty_mutable_or_excess_page_sequence(self):
        p=page()
        for seq in ((),[p],(p,)*33,(None,)):
            with self.assertRaises(WireFault):build_job(seq,max_job_bytes=10000)
    def test_explicit_codec_stripe_and_settings(self):
        p=page()
        for codec in ('',None,'AUTO','two-line-tp\n@PJL RESET'):
            with self.assertRaises(WireFault):RasterPage(p.settings,p.bitmap,2,codec)
        with self.assertRaises(WireFault):RasterPage(None,p.bitmap,2,TWO_LINE_TP)
        with self.assertRaises(WireFault):RasterPage(p.settings,p.bitmap,True,TWO_LINE_TP)
    def test_exact_dword_stride(self):
        p=page(w=33)
        for b in (p.bitmap[:-1],p.bitmap+b'\0',bytearray(p.bitmap)):
            with self.assertRaises(WireFault):RasterPage(p.settings,b,2,TWO_LINE_TP)
        with self.assertRaises(WireFault):RasterPage(MonoPage(65535,1,600,600,9,7,0,0),b'\0'*8192,1,TWO_LINE_TP)
    def test_frozen_page(self):
        p=page()
        with self.assertRaises(dataclasses.FrozenInstanceError):p.codec=BASELINE
    def test_final_byte_budget_and_explicit_parameter(self):
        p=page();out=build_job((p,),max_job_bytes=10000)
        self.assertEqual(build_job((p,),max_job_bytes=len(out)),out)
        with self.assertRaises(WireFault):build_job((p,),max_job_bytes=len(out)-1)
        with self.assertRaises(TypeError):build_job((p,))
        for v in (0,True,16777217):
            with self.assertRaises(WireFault):build_job((p,),max_job_bytes=v)
    def test_aggregate_budget_before_encoding(self):
        p=RasterPage(MonoPage(4096,16384,600,600,9,7,0,0),b'\0'*(8*1024*1024),128,TWO_LINE_TP)
        with self.assertRaises(WireFault):build_job((p,p),max_job_bytes=16777216)
    def test_page_source_preserved_after_failure(self):
        p=page(pattern='random');raw=p.bitmap
        with self.assertRaises(WireFault):build_job((p,),max_job_bytes=1)
        self.assertEqual(p.bitmap,raw)


class ReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        name=os.environ.get('M1136_PRINT_JOB_REFERENCE_BIN');expected=os.environ.get('M1136_PRINT_JOB_REFERENCE_SHA256')
        if not name or not expected:raise RuntimeError('Explicit trusted print-job reference binary/hash required')
        cls.exe=Path(name)
        if not cls.exe.is_absolute() or hashlib.sha256(cls.exe.read_bytes()).hexdigest()!=expected:raise RuntimeError('Reference binary changed')
    def check(self,w,h,l,raw):
        encoded=print_jbig_tpb.encode(raw,w,h,stripe_height=l,max_output=1048576)
        self.assertEqual(encoded,reference(self.exe,codec_request('E',w,h,l,raw)))
        self.assertEqual(reference(self.exe,codec_request('D',w,h,l,encoded)),raw)
    def test_profile_patterns_and_stripe_boundaries(self):
        for w,h in ((1,1),(7,2),(9,17),(32,128),(33,129),(127,9)):
            for l in sorted(set((1,2,7,128,h,h+1))):
                for kind in ('zero','one','checker','vertical','horizontal','diagonal','random'):
                    with self.subTest(w=w,h=h,l=l,kind=kind):self.check(w,h,l,bitmap(w,h,kind))
    def test_random_profiles(self):
        r=random.Random(815)
        for seed in range(50):
            w=r.randrange(1,128);h=r.randrange(1,130);l=r.randrange(1,150)
            self.check(w,h,l,bitmap(w,h,'random',seed))
    def test_typical_transition_across_every_stripe(self):
        rows=(b'\0\0',b'\0\0',b'\x55\x40',b'\x55\x40',b'\x55\x40',b'\0\0',b'\0\0',b'\x80\0')
        for l in range(1,10):self.check(10,len(rows),l,b''.join(rows))
    def test_full_reference_jobs(self):
        r=random.Random(1210)
        for _ in range(50):
            pages=[]
            for i in range(r.randrange(1,5)):
                w=r.randrange(1,128);h=r.randrange(1,70)
                s=MonoPage(w,h,r.choice((300,600)),600,r.randrange(1,15),r.randrange(1,8),r.randrange(5),r.randrange(2))
                pages.append(RasterPage(s,bitmap(s.raster_width,h,'random',i),r.randrange(1,130),r.choice((BASELINE,TWO_LINE_TP))))
            pages=tuple(pages)
            self.assertEqual(build_job(pages,max_job_bytes=1048576),reference(self.exe,job_request(pages)))
    def test_each_page_from_job_decodes_to_exact_input(self):
        pages=(page(),page(w=33,h=129,codec=BASELINE),page(w=117,h=130,pattern='horizontal',stripe=128))
        chunks=decode_stream(build_job(pages,max_job_bytes=1048576)[len(PROLOGUE):]);i=1
        for p in pages:
            self.assertEqual(chunks[i].kind,2);i+=1;bih=chunks[i].data;i+=1;body=b''
            while chunks[i].kind==5:body+=chunks[i].data;i+=1
            codec=print_jbig.encode if p.codec==BASELINE else print_jbig_tpb.encode
            encoded=codec(p.bitmap,p.settings.raster_width,p.settings.height,stripe_height=p.stripe_height,max_output=1048576)
            n=len(encoded)-20;self.assertEqual(bih+body[:n],encoded);self.assertEqual(body[n:],b'\0'*((-n)%16))
            self.assertEqual(reference(self.exe,codec_request('D',p.settings.raster_width,p.settings.height,p.stripe_height,encoded,int(p.codec==TWO_LINE_TP))),p.bitmap)
            self.assertEqual([c.kind for c in chunks[i:i+2]],[6,3]);i+=2
        self.assertEqual(chunks[i].kind,1)
    def test_real_compressed_image_crosses_64k_hid_boundary(self):
        raw=random.Random(942).randbytes(64*1100)
        p=RasterPage(MonoPage(512,1100,600,600,9,7,0,0),raw,128,TWO_LINE_TP)
        job=build_job((p,),max_job_bytes=200000)
        self.assertEqual(job,reference(self.exe,job_request((p,))))
        encoded=print_jbig_tpb.encode(raw,512,1100,stripe_height=128,max_output=200000)
        chunks=decode_stream(job[len(PROLOGUE):]);hid=[c.data for c in chunks if c.kind==5]
        self.assertGreater(len(hid),1);self.assertEqual(len(hid[0]),65536)
        restored=next(c.data for c in chunks if c.kind==4)+b''.join(hid)[:len(encoded)-20]
        self.assertEqual(restored,encoded)
        self.assertEqual(reference(self.exe,codec_request('D',512,1100,128,restored)),raw)
    def test_damaged_tpb_stream_rejected(self):
        p=page(pattern='random');encoded=print_jbig_tpb.encode(p.bitmap,32,3,stripe_height=2,max_output=1000)
        for raw in (encoded[:-1],encoded+b'\0',encoded[:19]+b'\0'+encoded[20:]):
            with self.assertRaises(AssertionError):reference(self.exe,codec_request('D',32,3,2,raw))


if __name__=='__main__':unittest.main()
