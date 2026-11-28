"""Valid synthetic JBIG images, public reference codec, no hardware or HP code."""
import hashlib
import os
from pathlib import Path
import random
import struct
import subprocess
import unittest
from driver_reimplementation.print_jbig import encode,encode_mono_fragment,MAX_PIXELS
from driver_reimplementation.print_jbig_tables import LSZ,NMPS,NLPS
from driver_reimplementation.print_zjs import WireFault,MonoPage,decode_stream


def bitmap(width,height,pattern,seed=1136):
    rng=random.Random(seed); stride=(width+7)//8; data=bytearray(stride*height)
    for y in range(height):
        for x in range(width):
            if pattern=='zero': bit=0
            elif pattern=='one': bit=1
            elif pattern=='checker': bit=(x+y)&1
            elif pattern=='vertical': bit=x&1
            elif pattern=='horizontal': bit=y&1
            elif pattern=='diagonal': bit=(x==y%width or x==width-1-y%width)
            elif pattern=='random': bit=rng.randrange(2)
            else: raise ValueError('Unknown synthetic pattern')
            data[y*stride+x//8]|=int(bit)<<(7-x%8)
    return bytes(data)


def reference(executable,op,width,height,stripe,data,*,environment=None):
    request=struct.pack('>4sIIIII',b'JBR1',op,width,height,stripe,len(data))+data
    p=subprocess.run([str(executable)],input=request,capture_output=True,timeout=30,env=environment)
    if p.returncode or p.stderr: raise AssertionError((p.returncode,p.stderr.decode(errors='replace')))
    if len(p.stdout)<20: raise AssertionError('Short reference reply')
    magic,status,w,h,n=struct.unpack('>4sIIII',p.stdout[:20])
    if (magic,status,w,h,n)!=(b'JBR1',0,width,height,len(p.stdout)-20): raise AssertionError('Wrong reference reply')
    return p.stdout[20:]


class JbigCoreTests(unittest.TestCase):
    def test_table_shape_and_transition_domains(self):
        self.assertEqual(tuple(map(len,(LSZ,NMPS,NLPS))),(113,113,113))
        self.assertTrue(all(0<q<0x8000 for q in LSZ)); self.assertTrue(all(0<=q<113 for q in NMPS)); self.assertTrue(all((q&127)<113 for q in NLPS))
    def test_t82_clause_7_1_arithmetic_vector(self):
        # Published T.82 vector as reproduced by JBIG-KIT 2.2 tstcodec.c.
        from driver_reimplementation.print_jbig import _QM
        pixels=(0x05e0,0,0x8b00,0x01c4,0x1700,0x0034,0x7fff,0x1a3f,0x951b,0x05d8,0x1d17,0xe770,0,0,0x0656,0x0e6a)
        contexts=(0x0fe0,0,0x0f00,0x00f0,0xff00,0,0,0,0,0,0,0,0,0,0,0)
        coder=_QM(bytearray(1024),100)
        for i in range(256): coder.symbol((contexts[i//16]>>(15-i%16))&1,(pixels[i//16]>>(15-i%16))&1)
        self.assertEqual(coder.finish().hex(),'6989995c32eafaa0d5ff00527fff00ff00ff00c00000003fff002d208291ff02')
    def test_one_pixel_golden_zero(self):
        self.assertEqual(encode(b'\0',1,1,stripe_height=1,max_output=100).hex(),'0000010000000001000000010000000100000000ff02')
    def test_one_pixel_golden_one(self):
        self.assertEqual(encode(b'\x80',1,1,stripe_height=1,max_output=100).hex(),'0000010000000001000000010000000100000000c0ff02')
    def test_dimensions_and_bool_refused(self):
        for value in (0,-1,65536,True,1.0):
            with self.assertRaises(WireFault): encode(b'\0',value,1,stripe_height=1,max_output=100)
            with self.assertRaises(WireFault): encode(b'\0',1,value,stripe_height=1,max_output=100)
    def test_stripe_and_budget_explicit_and_bounded(self):
        with self.assertRaises(TypeError): encode(b'\0',1,1)
        for value in (0,65536,True):
            with self.assertRaises(WireFault): encode(b'\0',1,1,stripe_height=value,max_output=100)
        for value in (21,16777217,True):
            with self.assertRaises(WireFault): encode(b'\0',1,1,stripe_height=1,max_output=value)
    def test_missing_extra_and_mutable_input_refused(self):
        for value in (b'',b'\0\0',bytearray(b'\0'),memoryview(b'\0')):
            with self.assertRaises(WireFault): encode(value,1,1,stripe_height=1,max_output=100)
    def test_nonzero_unused_bits_not_silently_modified(self):
        source=b'\x81'
        with self.assertRaises(WireFault): encode(source,1,1,stripe_height=1,max_output=100)
        self.assertEqual(source,b'\x81')
    def test_pixel_budget_before_work(self):
        with self.assertRaises(WireFault): encode(b'',65535,65535,stripe_height=128,max_output=100)
    def test_output_budget_includes_header_and_end_markers(self):
        self.assertEqual(len(encode(b'\0',1,1,stripe_height=1,max_output=22)),22)
        with self.assertRaises(WireFault): encode(b'\x80',1,1,stripe_height=1,max_output=22)
        with self.assertRaises(WireFault): encode(b'\0\0',1,2,stripe_height=1,max_output=22)
    def test_repeated_calls_have_no_shared_probability_state(self):
        a=encode(b'\0',1,1,stripe_height=1,max_output=100)
        encode(bitmap(37,20,'random'),37,20,stripe_height=3,max_output=10000)
        self.assertEqual(a,encode(b'\0',1,1,stripe_height=1,max_output=100))
    def test_input_and_declared_profile_preserved(self):
        raw=bitmap(31,9,'random'); saved=raw
        encoded=encode(raw,31,9,stripe_height=4,max_output=10000)
        self.assertEqual(raw,saved)
        self.assertEqual(struct.unpack('>BBBBIIIBBBB',encoded[:20]),(0,0,1,0,31,9,4,0,0,0,0))
    def test_composition_requires_full_explicit_padded_width(self):
        p=MonoPage(33,2,600,600,9,7,0,0)
        with self.assertRaises(WireFault): encode_mono_fragment(p,b'\0'*10,stripe_height=2,max_jbig_output=100)
        self.assertEqual([c.kind for c in decode_stream(encode_mono_fragment(p,b'\0'*16,stripe_height=2,max_jbig_output=100))],[0,2,4,5,6,3,1])


class JbigReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        name=os.environ.get('M1136_JBIG_REFERENCE_BIN'); expected=os.environ.get('M1136_JBIG_REFERENCE_SHA256')
        if not name or not expected: raise RuntimeError('Explicit trusted JBIG reference executable and SHA256 required')
        cls.exe=Path(name)
        if not cls.exe.is_absolute() or not cls.exe.is_file() or hashlib.sha256(cls.exe.read_bytes()).hexdigest()!=expected:
            raise RuntimeError('JBIG reference executable changed')
    def check(self,w,h,s,pattern,seed=1136):
        raw=bitmap(w,h,pattern,seed); encoded=encode(raw,w,h,stripe_height=s,max_output=1048576)
        self.assertEqual(encoded,reference(self.exe,0,w,h,s,raw))
        self.assertEqual(reference(self.exe,1,w,h,s,encoded),raw)
        return encoded
    def test_geometry_stripes_patterns(self):
        for w,h in ((1,1),(7,5),(8,4),(9,17),(32,33),(63,70),(127,65)):
            for s in sorted(set((1,2,7,h,h+1))):
                for pattern in ('zero','one','checker','vertical','horizontal','diagonal','random'):
                    with self.subTest(w=w,h=h,s=s,pattern=pattern): self.check(w,h,s,pattern)
    def test_seeded_random_images(self):
        r=random.Random(1210)
        for seed in range(100):
            w=r.randrange(1,257);h=r.randrange(1,66);s=r.randrange(1,h+10)
            with self.subTest(seed=seed): self.check(w,h,s,'random',seed)
    def test_large_noise_carry_stuffing(self):
        encoded=self.check(512,128,31,'random',877)
        self.assertIn(b'\xff\0',encoded[20:])
    def test_zjs_reconstruction_decodes_exact_pixels(self):
        p=MonoPage(117,83,600,600,9,7,0,0); raw=bitmap(128,83,'diagonal')
        encoded=encode(raw,128,83,stripe_height=16,max_output=100000)
        stream=encode_mono_fragment(p,raw,stripe_height=16,max_jbig_output=100000)
        chunks=decode_stream(stream); bih=next(c.data for c in chunks if c.kind==4)
        hid=b''.join(c.data for c in chunks if c.kind==5)
        # Length is retained from the encoder, NEVER inferred by stripping zeros.
        body_size=len(encoded)-20
        self.assertEqual(hid[:body_size],encoded[20:]);self.assertEqual(hid[body_size:],b'\0'*((-body_size)%16))
        self.assertEqual(reference(self.exe,1,128,83,16,bih+hid[:body_size]),raw)
    def test_truncated_or_extra_stream_rejected_by_reference(self):
        encoded=encode(bitmap(17,19,'random'),17,19,stripe_height=5,max_output=1000)
        for damaged in (encoded[:-1],encoded[:-2],encoded+b'\0'):
            with self.assertRaises(AssertionError): reference(self.exe,1,17,19,5,damaged)


if __name__=='__main__': unittest.main()
