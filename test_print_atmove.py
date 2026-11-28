"""Actual adaptive markers, public byte/decode oracle, unchanged old profiles."""
import hashlib
import os
from pathlib import Path
import random
import struct
import subprocess
import unittest
from driver_reimplementation.print_jbig_at import encode,_choose
from driver_reimplementation.print_jbig_tpb import encode as fixed
from driver_reimplementation.print_job import RasterPage,build_job,PROLOGUE,TWO_LINE_AT16
from driver_reimplementation.print_zjs import MonoPage,BIH,WireFault,decode_stream
from driver_reimplementation.print_render import GrayRaster,RenderPlan,render


def periodic(width,height,stripe,periods=(8,12,5,16),seed=1136):
    r=random.Random(seed);stride=(width+7)//8;out=bytearray(stride*height)
    for y in range(height):
        period=periods[(y//stripe)%len(periods)];pattern=r.randrange(1,(1<<period)-1)
        for x in range(width):out[y*stride+x//8]|=((pattern>>(x%period))&1)<<(7-x%8)
    return bytes(out)


def markers(encoded):
    """Diagnostic parser of ONLY our immediate D0/P1 SDNORM/ATMOVE profile."""
    dl,d,p,res,w,h,l0,mx,my,order,options=BIH.unpack(encoded[:20])
    if (dl,d,p,res,mx,my,order,options)!=(0,0,1,0,16,0,3,0x5c) or not w or not h or not l0:raise ValueError('profile')
    i=20;stripe=0;seen=False;moves=[]
    while i<len(encoded):
        if stripe>=(h+l0-1)//l0:raise ValueError('trailing data after final stripe')
        if encoded[i]!=255:seen=True;i+=1;continue
        if i+1>=len(encoded):raise ValueError('truncated marker')
        code=encoded[i+1]
        if code==0:seen=True;i+=2
        elif code==2:stripe+=1;seen=False;i+=2
        elif code==6:
            if seen or i+8>len(encoded):raise ValueError('not a complete prefix marker')
            line,tx,ty=struct.unpack('>IBB',encoded[i+2:i+8])
            if line>=min(l0,h-stripe*l0) or tx not in (0,*range(5,17)) or ty:raise ValueError('move range')
            if moves and moves[-1][0]==stripe:raise ValueError('more than one decision per stripe')
            moves.append((stripe,line,tx,ty));i+=8
        else:raise ValueError('unsupported marker')
    if stripe!=(h+l0-1)//l0:raise ValueError('incomplete stripe count')
    return tuple(moves)


def reference(exe,op,w,h,l,data,*,environment=None):
    q=subprocess.run([str(exe)],input=f'{op} {w} {h} {l} 2 '+data.hex()+'\n',text=True,capture_output=True,timeout=60,env=environment)
    if q.returncode or q.stderr:raise AssertionError((q.returncode,q.stderr))
    return bytes.fromhex(q.stdout.strip())


def job_reference(exe,pages,*,environment=None):
    lines=[f'J {len(pages)}']
    for p in pages:
        s=p.settings;mode={'three-line':0,'two-line-tp':1,'two-line-at16':2}[p.codec]
        args=(s.width,s.height,s.resolution_x,s.resolution_y,s.paper,s.source,s.media,s.toner_save,p.stripe_height,mode)
        lines.append(' '.join(map(str,args))+' '+p.bitmap.hex())
    q=subprocess.run([str(exe)],input='\n'.join(lines)+'\n',text=True,capture_output=True,timeout=60,env=environment)
    if q.returncode or q.stderr:raise AssertionError((q.returncode,q.stderr))
    return bytes.fromhex(q.stdout.strip())


class AdaptiveTests(unittest.TestCase):
    def test_header_and_no_move_small_image(self):
        data=encode(b'\x80',1,1,stripe_height=128,max_output=100)
        self.assertEqual(BIH.unpack(data[:20]),(0,0,1,0,1,1,128,16,0,3,0x5c));self.assertEqual(markers(data),())
    def test_all_typical_rows_no_move(self):
        self.assertEqual(markers(encode(b'\0'*4096,256,128,stripe_height=32,max_output=1000)),())
    def test_no_sampling_at_narrow_width(self):
        raw=periodic(17,150,32)
        a=encode(raw,17,150,stripe_height=32,max_output=10000);b=fixed(raw,17,150,stripe_height=32,max_output=10000)
        self.assertEqual(a[:16]+b'\0'+a[17:],b);self.assertEqual(markers(a),())
    def test_strict_types_extents_and_bits(self):
        for raw in (b'',b'\0\0',bytearray(b'\0'),b'\x81'):
            with self.assertRaises(WireFault):encode(raw,1,1,stripe_height=1,max_output=100)
        for key in ('width','height','stripe_height','max_output'):
            kw=dict(width=1,height=1,stripe_height=1,max_output=100);kw[key]=True
            with self.assertRaises(WireFault):encode(b'\0',**kw)
    def test_geometry_and_output_budgets(self):
        with self.assertRaises(WireFault):encode(b'',65535,65535,stripe_height=128,max_output=100)
        for budget in (21,16777217):
            with self.assertRaises(WireFault):encode(b'\0',1,1,stripe_height=1,max_output=budget)
    def test_move_marker_budget_counted(self):
        raw=periodic(256,64,32);data=encode(raw,256,64,stripe_height=32,max_output=10000)
        self.assertTrue(markers(data));self.assertEqual(encode(raw,256,64,stripe_height=32,max_output=len(data)),data)
        with self.assertRaises(WireFault):encode(raw,256,64,stripe_height=32,max_output=len(data)-1)
    def test_ties_choose_first_best_and_reject_no_gain(self):
        counts=[1024]*17;counts[8]=counts[16]=2050
        self.assertEqual(_choose(counts,2050,0),8);self.assertIsNone(_choose(counts,2050,8))
        self.assertIsNone(_choose([1000]*17,2100,0))
    def test_real_moves_change_between_stripes(self):
        raw=periodic(256,128,32);data=encode(raw,256,128,stripe_height=32,max_output=100000)
        found=markers(data);self.assertGreaterEqual(len(found),2);self.assertGreater(len({m[2] for m in found}),1)
        self.assertTrue(all(m[1]>0 for m in found))
    def test_sampling_strictly_greater_than_2048(self):
        for w,line in ((2066,2),(2067,1)):
            stride=(w+7)//8;raw=bytearray(stride*3)
            for y in range(3):
                pattern=0x2d if y%2==0 else 0xd2
                for x in range(w):raw[y*stride+x//8]|=((pattern>>(x%8))&1)<<(7-x%8)
            found=markers(encode(bytes(raw),w,3,stripe_height=3,max_output=10000))
            self.assertTrue(found);self.assertEqual(found[0][1],line)
    def test_last_row_has_no_future_decision(self):
        raw=periodic(4096,1,1)
        self.assertFalse(markers(encode(raw,4096,1,stripe_height=1,max_output=10000)))
    def test_determinism_and_source_preserved(self):
        raw=periodic(128,100,25);before=raw;a=encode(raw,128,100,stripe_height=25,max_output=10000)
        encode(b'\x80',1,1,stripe_height=1,max_output=100)
        self.assertEqual(a,encode(raw,128,100,stripe_height=25,max_output=10000));self.assertEqual(raw,before)
    def test_integrated_render_and_job_accept_named_mode(self):
        src=GrayRaster(8,8,8,'top-down',bytes(range(64)))
        r=render(src,MonoPage(8,8,600,600,9,7,0,0),RenderPlan(0,False,0,0,'threshold',128,0,0),stripe_height=128,codec=TWO_LINE_AT16)
        output=build_job((r.raster,),max_job_bytes=1000)
        bih=next(c.data for c in decode_stream(output[len(PROLOGUE):]) if c.kind==4)
        self.assertEqual(bih[16],16)


class PublicReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        name=os.environ.get('M1136_AT_REFERENCE_BIN');expected=os.environ.get('M1136_AT_REFERENCE_SHA256')
        if not name or not expected:raise RuntimeError('Explicit trusted AT reference binary/hash required')
        cls.exe=Path(name)
        if not cls.exe.is_absolute() or hashlib.sha256(cls.exe.read_bytes()).hexdigest()!=expected:raise RuntimeError('AT reference changed')
    def check(self,w,h,l,raw):
        own=encode(raw,w,h,stripe_height=l,max_output=1048576)
        self.assertEqual(own,reference(self.exe,'E',w,h,l,raw));self.assertEqual(reference(self.exe,'D',w,h,l,own),raw)
        return markers(own)
    def test_periods_and_stripe_lengths(self):
        moved=0
        for period in range(5,17):
            for l in (1,7,32,128):
                result=self.check(256,129,l,periodic(256,129,l,(period,)));moved+=bool(result)
        self.assertGreater(moved,0)
    def test_changing_periods(self):
        moves=self.check(256,128,32,periodic(256,128,32));self.assertGreaterEqual(len(moves),2)
    def test_random_partial_widths_and_typical_rows(self):
        r=random.Random(816)
        for seed in range(60):
            w=r.randrange(1,600);h=r.randrange(1,90);l=r.randrange(1,130);stride=(w+7)//8
            raw=bytearray(r.randbytes(stride*h))
            if w%8:
                for y in range(h):raw[(y+1)*stride-1]&=(255<<(8-w%8))&255
            if seed%3==0:
                for y in range(1,h):raw[y*stride:(y+1)*stride]=raw[:stride]
            self.check(w,h,l,bytes(raw))
    def test_mixed_full_jobs_and_move_recovery(self):
        for l in (16,32,128):
            raw=periodic(256,129,l);s=MonoPage(256,129,600,600,9,7,0,0)
            pages=tuple(RasterPage(s,raw,l,c) for c in ('two-line-at16','three-line','two-line-tp'))
            output=build_job(pages,max_job_bytes=1048576);self.assertEqual(output,job_reference(self.exe,pages))
            chunks=decode_stream(output[len(PROLOGUE):]);bih=chunks[2].data;hid=b'';i=3
            while chunks[i].kind==5:hid+=chunks[i].data;i+=1
            encoded=encode(raw,256,129,stripe_height=l,max_output=1048576);n=len(encoded)-20
            self.assertEqual(bih+hid[:n],encoded);self.assertEqual(hid[n:],b'\0'*((-n)%16))
            self.assertEqual(reference(self.exe,'D',256,129,l,bih+hid[:n]),raw)
    def test_malformed_move_refused(self):
        raw=periodic(256,64,32);encoded=encode(raw,256,64,stripe_height=32,max_output=10000)
        offset=encoded.index(b'\xff\x06',20);bad=bytearray(encoded);bad[offset+6]=17
        with self.assertRaises(AssertionError):reference(self.exe,'D',256,64,32,bytes(bad))
        with self.assertRaises(AssertionError):reference(self.exe,'D',256,64,32,encoded[:-1])


if __name__=='__main__':unittest.main()
