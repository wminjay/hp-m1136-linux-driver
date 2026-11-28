"""Image processing core: exact coefficient oracle and synthetic GDI+/streams."""
import ctypes as C
import io
import json
import math
from pathlib import Path
import random
import shutil
import struct
import subprocess
import tempfile
import unittest
from PIL import Image

ROOT=Path(__file__).resolve().parent
OUTPUTS=('normal','negative','rotation-1','rotation-2','rotation-3','crop','deskew-x','deskew-y','tone','reentrant','false-write')
EXPECTED_DIGEST={'pairs':1002001,'x86':2749153276,'x64':322313729}
CASES=(*OUTPUTS,'seek-fail','short','write-fail','overcount','zero','no-codec','alloc-fail','indexed','invalid','numeric',
       *('cleanup-'+str(i) for i in range(1,7)),*('fail-'+str(i) for i in range(1,18)),
       *('dirty-'+str(i) for i in (1,2,9,10,11,17)))
class Tone(C.Structure):_fields_=[('scale',C.c_float),('offset',C.c_float),('matrix',C.c_float*25)]
class Request(C.Structure):_fields_=[(n,C.c_int32) for n in ('brightness','contrast','rotation','dx','dy','left','top','width','height')]+[('maximum',C.c_uint32)]
class Geometry(C.Structure):_fields_=[(n,C.c_int32) for n in ('width','height','tx','ty')]+[('degrees',C.c_float),('rotate',C.c_uint32)]
def f32(x):return struct.unpack('<f',struct.pack('<f',x))[0]
def bits(x):return struct.unpack('<I',struct.pack('<f',x))[0]
def exact_binary32(numerator,denominator):
    if not numerator:return 0
    sign=int(numerator<0);numerator=abs(numerator)
    exponent=numerator.bit_length()-denominator.bit_length()
    if exponent>=0:
        if numerator<denominator<<exponent:exponent-=1
    elif numerator<<(-exponent)<denominator:exponent-=1
    shift=23-exponent
    n,d=(numerator<<shift,denominator) if shift>=0 else (numerator,denominator<<(-shift))
    quotient,remainder=divmod(n,d)
    if 2*remainder>d or (2*remainder==d and quotient%2):quotient+=1
    if quotient==1<<24:quotient>>=1;exponent+=1
    return sign<<31|(exponent+127)<<23|(quotient&0x7fffff)

class Native(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-image-filter-') as temporary:
            native=ROOT/'driver_reimplementation/native';binary=Path(temporary)/'fixture'
            argv=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-DIMF_TEST_API','-I'+str(native),*flags,
                  str(native/'image_filter.c'),str(native/'image_filter_win32.c'),str(ROOT/'test_image_filter.c'),'-lm','-o',str(binary)]
            r=subprocess.run(argv,capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in CASES:
                with self.subTest(case=case):
                    path=Path(temporary)/(case+'.bmp');r=subprocess.run([str(binary),case,*([str(path)] if case in OUTPUTS else [])],capture_output=True,timeout=30)
                    self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
                    if case=='numeric':self.assertEqual(json.loads(r.stdout),EXPECTED_DIGEST)
                    else:self.assertEqual(r.stdout,(case+' image filter passed; synthetic GDI+/streams only\n').encode())
                    if case in OUTPUTS:self.decode(path.read_bytes())
    def decode(self,data):
        self.assertEqual(data[:2],b'BM');self.assertEqual(struct.unpack_from('<I',data,2)[0],len(data))
        header,w,h,planes,depth,compression,size,xppm,yppm,colors,important=struct.unpack_from('<IiiHHIIiiII',data,14)
        self.assertEqual((header,planes,depth,compression,xppm,yppm,colors,important),(40,1,24,0,0,0,0,0))
        row=(3*w+3)&~3;self.assertEqual((size,len(data)),(row*h,54+row*h))
        for y in range(h):self.assertEqual(data[54+y*row+3*w:54+(y+1)*row],b'\xe7'*(row-3*w))
        with Image.open(io.BytesIO(data)) as image:
            image.load();self.assertEqual(image.mode,'RGB');self.assertEqual(image.size,(w,h))
            expected=bytes(v for y in range(h) for x in range(w) for v in ((x+y+11)%256,(y+7)%256,(x+3)%256))
            self.assertEqual(image.tobytes(),expected)
    def test_optimized(self):self.check(['-O2'])
    def test_asan_ubsan(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])

class Numerical(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary=tempfile.TemporaryDirectory(prefix='m1136-filter-numerical-');native=ROOT/'driver_reimplementation/native';p=Path(cls.temporary.name)/'core.so'
        r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-shared','-fPIC',str(native/'image_filter.c'),'-lm','-o',str(p)],capture_output=True,timeout=45)
        if r.returncode:raise RuntimeError(r.stderr.decode())
        cls.lib=C.CDLL(str(p));cls.lib.imf_tone.argtypes=[C.c_uint32,C.c_int32,C.c_int32,C.POINTER(Tone)];cls.lib.imf_tone.restype=C.c_int32
        cls.lib.imf_geometry.argtypes=[C.POINTER(Request),C.c_uint32,C.c_uint32,C.POINTER(Geometry)];cls.lib.imf_geometry.restype=C.c_int32
        cls.lib.imf_status.argtypes=[C.c_uint32,C.c_uint32];cls.lib.imf_status.restype=C.c_int32
    @classmethod
    def tearDownClass(cls):cls.temporary.cleanup()
    def test_every_valid_quantized_tone_pair(self):
        blacks=[min(f32((1000-max(1,q))/1000),f32(.95)) for q in range(1001)]
        x87=Tone();sse=Tone();different=0;checked=0;digests=[2166136261,2166136261]
        for qcontrast in range(1001):
            level=f32(max(1,qcontrast)/1000)
            if level>.5:
                if level==1:level=f32(.9999)
                gain=f32(.5/f32(1-level))
            else:gain=f32(level/.5)
            gn,gd=gain.as_integer_ratio()
            for qbrightness,black in enumerate(blacks):
                b=qbrightness*2-1000;c=qcontrast*2-1000
                self.assertEqual(self.lib.imf_tone(1,b,c,C.byref(x87)),0)
                self.assertEqual(self.lib.imf_tone(2,b,c,C.byref(sse)),0)
                bn,bd=black.as_integer_ratio();denominator=2*gd*bd;numerator=gd*bd-2*gn*bn
                expected_x87=exact_binary32(numerator,denominator)
                expected_sse=bits(f32(.5-f32(gain*black)))
                self.assertEqual((bits(x87.scale),bits(sse.scale)),(bits(gain),)*2)
                self.assertEqual(bits(x87.offset),expected_x87,(b,c))
                self.assertEqual(bits(sse.offset),expected_sse,(b,c))
                for mode,offset in enumerate((expected_x87,expected_sse)):
                    h=digests[mode]
                    for byte in struct.pack('<II',bits(gain),offset):h=((h^byte)*16777619)&0xffffffff
                    digests[mode]=h
                different+=expected_x87!=expected_sse;checked+=1
        self.assertEqual(checked,1002001);self.assertGreater(different,0)
        self.assertEqual(digests,[EXPECTED_DIGEST['x86'],EXPECTED_DIGEST['x64']])
        for mode in (1,2):
            self.assertEqual(self.lib.imf_tone(mode,0,0,C.byref(sse)),0)
            self.assertEqual(list(sse.matrix),[1 if i in (0,6,12,18,24) else 0 for i in range(25)])
            for b,c in [(-1001,0),(1001,0),(0,-1001),(0,1001)]:
                C.memset(C.byref(sse),0xa5,C.sizeof(sse));before=bytes(sse)
                self.assertEqual(self.lib.imf_tone(mode,b,c,C.byref(sse)),C.c_int32(0x80070057).value);self.assertEqual(bytes(sse),before)
    def test_geometry_and_status(self):
        rng=random.Random(1136)
        for index in range(1024):
            width,height=rng.randrange(80,500),rng.randrange(80,500);dx,dy=(0,0) if index<24 else (rng.randrange(1,40),rng.randrange(1,40))
            r=Request(0,0,index%4,dx,dy,7,11,width,height,64*1024*1024);g=Geometry()
            self.assertEqual(self.lib.imf_geometry(C.byref(r),600,700,C.byref(g)),0)
            x=y=0;angle=0.0;w=width;h=height
            if dx and dy:
                if dy<dx:y=dy;angle=math.atan2(dy,dx);w=int(math.sqrt(dx*dx+dy*dy));h=int((height-dy)/math.cos(angle))
                else:x=dx;angle=math.atan2(dx,dy);w=int((width-dx)/math.cos(angle));h=int(math.sqrt(dx*dx+dy*dy));angle=math.pi/2-angle
            self.assertEqual((g.width,g.height,g.tx,g.ty,g.rotate),(w,h,-7-x,-11-y,(4-index%4)%4))
            self.assertEqual(bits(g.degrees),bits(f32(angle*180/math.pi)))
        r=Request(0,0,0,0,0,999,5,0,17,100000);g=Geometry();self.assertEqual(self.lib.imf_geometry(C.byref(r),3,2,C.byref(g)),0);self.assertEqual((g.width,g.height,g.tx,g.ty),(3,2,0,-5))
        for status,expected in {0:0,2:0x80070057,3:0x8007000e,4:0x8000000a,5:0x8007007a,6:0x80004001,7:0x80070005,9:0x80004004,10:0x80070002,12:0x80070005,13:0x800707d0,99:0x80004005}.items():
            self.assertEqual(self.lib.imf_status(status,5),C.c_int32(expected).value)
        self.assertEqual(self.lib.imf_status(7,0),0)

if __name__=='__main__':unittest.main()
