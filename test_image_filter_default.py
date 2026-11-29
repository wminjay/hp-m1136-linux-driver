"""Default COM adapters and RAW pipeline, entirely synthetic Windows APIs."""
import ctypes as C
from pathlib import Path
import random,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
SOURCES=('image_filter.c','image_filter_win32.c','image_filter_com.c','image_filter_raw_header.c','image_filter_raw.c','image_filter_com_win32.c')
CASES=('bmp','raw','preview-bmp','preview-raw','preview-raw-invalid','preview-raw-next-fail','preview-raw-next-dirty','preview-raw-next-cancel','preview-scan-bmp-next-skip','raw-multichunk','raw-invalid','raw-dimension-overflow','raw-dpi-overflow','bmp-output-offset','raw-output-offset','query-fail','query-dirty','read-dirty','clear-fail','wrong-type',
       'scan-raw-rgb','scan-raw-bottom','scan-raw-rotate','preview-scan-raw-rgb-rotate',
       'scan-raw-gray8','scan-raw-gray8-inverted-bottom','scan-raw-mono','preview-scan-raw-mono-inverted-rotate',
       'preview-scan-raw-gray8-invalid-photo','preview-scan-raw-mono-invalid-bits',
       'scan-bmp-gray8-bottom-rotate','scan-bmp-gray8-inverted','scan-bmp-bgr-bottom-output-offset',
       'preview-scan-bmp-mono-inverted-rotate','preview-scan-bmp-gray8-invalid-palette',
       'preview-scan-bmp-mono-invalid-bmp-size',
       *('preview-scan-raw-invalid-'+field for field in ('stride','offset','order','dpi','gray','tail','short')),
       'preview-string-fail','preview-clear-string-fail','raw-cache-read-fail','raw-temp-write-fail','raw-output-fail','raw-output-tail-fail','raw-output-short','raw-output-over','raw-free-fail','read-false','read-empty-dirty','guid-null',
       *('read-fail-'+str(i) for i in range(1,11)),*('raw-new-fail-'+str(i) for i in range(1,4)),*('raw-new-dirty-'+str(i) for i in range(1,4)),*('raw-heap-fail-'+str(i) for i in range(1,5)))
class Native(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-default-filter-') as name:
            native=ROOT/'driver_reimplementation/native';binary=Path(name)/'fixture'
            argv=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DIMF_TEST_API','-ffp-contract=off','-I'+str(native),*flags,
                  *(str(native/n) for n in SOURCES),str(ROOT/'test_image_filter_default.c'),'-lm','-o',str(binary)]
            r=subprocess.run(argv,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=15)
                    self.assertEqual(r.returncode,0,(r.stdout+r.stderr).decode());self.assertFalse(r.stderr)
                    self.assertEqual(r.stdout,(case+' default image filter passed; synthetic Windows/GDI/WIA only\n').encode())
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
def f32(n):return struct.unpack('<f',struct.pack('<f',n))[0]
def raw_header(dpi,order=2):
    p=bytearray(80)
    for at,n in {0:0x57415257,4:0x10000,8:80,12:dpi,16:dpi,20:3,24:2,28:123,32:24,36:3,40:7,60:order,64:999,68:24}.items():struct.pack_into('<I',p,at,n)
    p[44:47]=bytes([8,8,8]);return p
def bmp_header(ppm):
    p=bytearray(54);p[:2]=b'BM'
    for at,n in {2:78,10:54,14:40,18:3,22:2,34:24,38:ppm&0xffffffff,42:ppm&0xffffffff}.items():struct.pack_into('<I',p,at,n)
    p[26]=1;p[28]=24;return p
class Headers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix='m1136-raw-header-');lib=Path(cls.tmp.name)/'header.so';native=ROOT/'driver_reimplementation/native'
        r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DIMF_TEST_API','-O2','-ffp-contract=off','-shared','-fPIC',str(native/'image_filter_raw_header.c'),'-o',str(lib)],capture_output=True,timeout=30)
        if r.returncode:raise RuntimeError(r.stderr.decode())
        cls.lib=C.CDLL(str(lib));cls.lib.ifr_header.argtypes=[C.c_uint32,C.c_uint32,C.c_void_p,C.c_void_p];cls.lib.ifr_header.restype=C.c_int32
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def convert(self,mode,direction,data):
        out=C.create_string_buffer(80);hr=self.lib.ifr_header(mode,direction,bytes(data),out);return hr,out.raw[:54 if direction==1 else 80]
    def test_dpi_oracle(self):
        rng=random.Random(0x57415257);values=tuple(range(2401))+(54548200,54548201,54548202,0xffffffff)+tuple(rng.randrange(1<<32) for _ in range(1024));difference=0
        for dpi in values:
            outputs=[]
            for mode in (1,2):
                expected=dpi*10320609//262144 if mode==1 else int(f32(f32(dpi)*f32(10320609/262144)))
                hr,data=self.convert(mode,1,raw_header(dpi));outputs.append((hr,data))
                if expected>0x7fffffff:self.assertEqual(hr,C.c_int32(0x80070057).value)
                else:
                    self.assertEqual(hr,0);self.assertEqual(struct.unpack_from('<ii',data,38),(expected,expected));self.assertEqual(struct.unpack_from('<I',data,2)[0],14)
            difference+=outputs[0]!=outputs[1]
        self.assertGreater(difference,0)
        self.assertEqual(struct.unpack_from('<i',self.convert(1,1,raw_header(300))[1],38)[0],11810)
        self.assertEqual(struct.unpack_from('<i',self.convert(2,1,raw_header(300))[1],38)[0],11811)
    def test_ppm_oracle_and_fields(self):
        values=tuple(range(-2400,2401))+(-2147483648,2147483647,11811,5905)
        for ppm in values:
            for mode in (1,2):
                expected=(abs(ppm)*262144//10320609)*(1 if ppm>=0 else -1) if mode==1 else int(f32(f32(ppm)/f32(10320609/262144)))
                hr,p=self.convert(mode,2,bmp_header(ppm));self.assertEqual(hr,0)
                fields=struct.unpack('<11I8s7I',p)
                self.assertEqual(fields,(0x57415257,0x10000,80,expected&0xffffffff,expected&0xffffffff,3,2,9,24,3,6,b'\x08\x08\x08'+bytes(5),0,24,2,80,24,0,0))
    def test_validation_and_line_order(self):
        for order in (0,1,2,3):
            hr,data=self.convert(2,1,raw_header(300,order));self.assertEqual(hr,0);self.assertEqual(struct.unpack_from('<i',data,22)[0],2 if order==2 else -2)
        for at,value in ((0,0),(4,2),(8,79),(32,8),(36,1),(52,1),(76,1)):
            p=raw_header(300);struct.pack_into('<I',p,at,value);self.assertLess(self.convert(1,1,p)[0],0)
        for at in (44,45,46):
            p=raw_header(300);p[at]=7;self.assertLess(self.convert(2,1,p)[0],0)
        for at,value in ((20,0),(24,0),(20,0xffffffff),(24,0x80000000)):
            p=raw_header(300);struct.pack_into('<I',p,at,value);self.assertLess(self.convert(1,1,p)[0],0)
        self.assertLess(self.convert(0,1,raw_header(300))[0],0);self.assertLess(self.convert(1,3,raw_header(300))[0],0)

if __name__=='__main__':unittest.main()
