"""Brightness negotiation and independent numeric/image tests; synthetic only."""
from pathlib import Path
import ctypes as C
import hashlib
import io
import random
import shutil
import struct
import subprocess
import tempfile
import unittest
from test_twain_bw import Page

ROOT=Path(__file__).resolve().parent
NATIVE=ROOT/'driver_reimplementation/native'


def quotient(value,divisor):
    return value//divisor if value>=0 else -((-value)//divisor)


def reference(pixel,mechanism,brightness):
    if pixel==0:
        threshold=255-((brightness+1000)*255+1000)//2000
        return bytes(255 if value>=threshold else 0 for value in range(256))
    if pixel==1 and mechanism==2:
        scaled=brightness*128
        offset=quotient(scaled+(500 if scaled>0 else 0),1000)
    else:
        offset=quotient(brightness*255+500,1000)
    return bytes(max(0,min(255,value+offset)) for value in range(256))


class Brightness(unittest.TestCase):
    def fixture(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-brightness-') as tmp:
            path=Path(tmp)/'test'
            args=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror',*flags,'-I'+str(NATIVE),
                  *(str(NATIVE/(s+'.c')) for s in ('twain_core','twain_scan_settings','twain_dib','twain_file')),
                  str(ROOT/'test_twain_brightness.c'),'-o',str(path)]
            r=subprocess.run(args,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode())
            r=subprocess.run([str(path)],capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode())
            self.assertEqual(r.stdout,b'12 TWAIN brightness groups passed; synthetic pixels only\n');self.assertFalse(r.stderr)
            r=subprocess.run([str(path),'vectors'],capture_output=True,timeout=45)
            self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            expected=b''.join(reference(pixel,mechanism,b) for b in range(-1000,1001) for pixel,mechanism in ((2,0),(1,2),(0,0)))
            self.assertEqual((len(r.stdout),hashlib.sha256(r.stdout).digest()),(1536768,hashlib.sha256(expected).digest()))

    def test_optimized(self):self.fixture(['-O2'])
    def test_sanitizers(self):self.fixture(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])

    def converters(self,tmp):
        path=Path(tmp)/'converter.so'
        args=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-shared','-fPIC','-I'+str(NATIVE),str(NATIVE/'twain_dib.c'),str(NATIVE/'twain_bmp.c'),'-o',str(path)]
        r=subprocess.run(args,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode())
        lib=C.CDLL(str(path));lib.tw_brightness_table.argtypes=[C.c_uint16,C.c_uint16,C.c_int16,C.c_void_p]
        lib.tw_brightness_apply.argtypes=[C.POINTER(Page),C.c_void_p,C.c_uint32,C.c_int16,C.c_uint16]
        lib.tw_dib_size.argtypes=[C.POINTER(Page),C.POINTER(C.c_uint32)]
        lib.tw_dib_encode.argtypes=[C.POINTER(Page),C.c_void_p,C.c_uint32]
        return lib

    def test_every_brightness_pixel_and_transfer(self):
        with tempfile.TemporaryDirectory(prefix='m1136-brightness-tables-') as tmp:
            lib=self.converters(tmp);table=(C.c_ubyte*256)()
            for pixel in range(3):
                for mechanism in range(3):
                    for brightness in range(-1000,1001):
                        self.assertEqual(lib.tw_brightness_table(pixel,mechanism,brightness,table),0)
                        self.assertEqual(bytes(table),reference(pixel,mechanism,brightness),(pixel,mechanism,brightness))

    def test_pixels_padding_and_independent_decoding(self):
        from PIL import Image
        with tempfile.TemporaryDirectory(prefix='m1136-brightness-images-') as tmp:
            lib=self.converters(tmp);rng=random.Random(1136);cases=0
            sink_type=C.CFUNCTYPE(C.c_uint16,C.c_void_p,C.c_void_p,C.c_uint32)
            lib.tw_bmp_encode.argtypes=[C.POINTER(Page),C.c_void_p,C.c_uint32,C.c_void_p,sink_type]
            for pixel in (1,2):
                width,height,components=7,3,1 if pixel==1 else 3
                values=rng.randbytes(width*height*components);row=width*components;stride=row+3
                source=b''.join(values[y*row:(y+1)*row]+b'\xe7'*3 for y in range(height));src=C.create_string_buffer(source)
                page=Page(C.addressof(src),C.addressof(src),len(source),width,height,stride,150,150,pixel)
                for mechanism in range(3):
                    for brightness in (-1000,-500,-4,0,4,500,1000):
                        out=(C.c_ubyte*(len(source)+16))(*([0xa5]*(len(source)+16)))
                        self.assertEqual(lib.tw_brightness_apply(C.byref(page),out,len(source),brightness,mechanism),0)
                        self.assertEqual(src.raw[:len(source)],source);self.assertEqual(bytes(out[-16:]),b'\xa5'*16)
                        for y in range(height):self.assertEqual(bytes(out[y*stride+row:(y+1)*stride]),b'\xe7'*3)
                        result=Page(C.addressof(out),C.addressof(out),len(source),width,height,stride,150,150,pixel)
                        expected=bytes(reference(pixel,mechanism,brightness)[v] for v in values)
                        size=C.c_uint32();self.assertEqual(lib.tw_dib_size(C.byref(result),C.byref(size)),0)
                        dib=(C.c_ubyte*size.value)();self.assertEqual(lib.tw_dib_encode(C.byref(result),dib,size.value),0)
                        raw=bytes(dib);offset=14+40+(1024 if pixel==1 else 0)
                        bmp=b'BM'+struct.pack('<IHHI',len(raw)+14,0,0,offset)+raw
                        image=Image.open(io.BytesIO(bmp));image.load()
                        self.assertEqual(image.convert('L' if pixel==1 else 'RGB').tobytes(),expected)
                        chunks=[]
                        @sink_type
                        def sink(context,data,count):chunks.append(C.string_at(data,count));return 0
                        scratch=(C.c_ubyte*(width*3+4))()
                        self.assertEqual(lib.tw_bmp_encode(C.byref(result),scratch,len(scratch),None,sink),0)
                        image=Image.open(io.BytesIO(b''.join(chunks)));image.load()
                        image=image.convert('L' if pixel==1 else 'RGB');self.assertEqual(image.tobytes(),expected);cases+=2
            self.assertEqual(cases,84)


if __name__=='__main__':unittest.main()
