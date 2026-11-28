"""Load the real independent math library and use its curve in a print job."""
import ctypes,dataclasses,hashlib,math,shutil,subprocess,tempfile,unittest
from pathlib import Path
from driver_reimplementation.print_math import NativePrintMath
from driver_reimplementation.print_render import GrayRaster,RenderPlan,render
from driver_reimplementation.print_zjs import MonoPage,WireFault,decode_stream
from driver_reimplementation.print_job import build_job,PROLOGUE
ROOT=Path(__file__).resolve().parent;NATIVE=ROOT/'driver_reimplementation/native'
class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work=tempfile.TemporaryDirectory(prefix='m1136-math-render-');cls.path=Path(cls.work.name)/'math.so'
        r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-shared','-fPIC',str(NATIVE/'print_math.c'),str(NATIVE/'print_math_power.c'),'-o',str(cls.path)],capture_output=True,timeout=45)
        if r.returncode:raise RuntimeError(r.stderr.decode())
        cls.native=NativePrintMath(cls.path)
    @classmethod
    def tearDownClass(cls):cls.work.cleanup()
    def test_library_power(self):
        self.assertEqual(self.native.power(2.,3.).value,8.)
        r=self.native.power(-2.,.5);self.assertTrue(math.isnan(r.value));self.assertEqual(r.range,1)
    def test_curve_golden(self):
        curve=self.native.gamma8(2200)
        self.assertEqual(hashlib.sha256(b''.join(int(v).to_bytes(4,'little') for v in curve)).hexdigest(),'eba116ee18ec6d891d2a07ac71b51ae98ec7855c353bacf485ebcc86c40d22f6')
        self.assertEqual(curve[0],0);self.assertEqual(curve[255],255)
    def test_original_noop_values(self):
        for gamma in (0,1000,10001,0xffffffff):self.assertEqual(self.native.gamma8(gamma),bytes(range(256)))
    def test_binding_rejects_invalid(self):
        for gamma in (True,-1,1<<32,1.,None):
            with self.assertRaises(ValueError):self.native.gamma8(gamma)
        for value in (True,-1,1<<64,0.):
            with self.assertRaises(ValueError):self.native.power_bits(value,0)
        with self.assertRaises(TypeError):self.native.power(2,3)
        with self.assertRaises(ValueError):NativePrintMath('relative.so')
    def test_curve_changes_actual_raster_and_job(self):
        source=GrayRaster(8,1,10,'top-down',bytes((0,32,64,96,128,160,192,255))+b'xx')
        page=MonoPage(8,1,600,600,9,7,0,0);plain=RenderPlan(0,False,0,0,'threshold',128,0,0)
        curve=self.native.gamma8(2200);plan=dataclasses.replace(plain,intensity_table=curve)
        a=render(source,page,plain,stripe_height=128,codec='two-line-tp');b=render(source,page,plan,stripe_height=128,codec='two-line-tp')
        self.assertEqual(a.raster.bitmap,b'\xf0\0\0\0');self.assertEqual(b.raster.bitmap,b'\xc0\0\0\0')
        self.assertIs(b.source,source);self.assertEqual(b.source.data[-2:],b'xx');self.assertEqual(b.plan.intensity_table,curve)
        job=build_job((b.raster,),max_job_bytes=10000);chunks=decode_stream(job[len(PROLOGUE):]);self.assertTrue(any(c.kind==4 for c in chunks));self.assertNotEqual(job,build_job((a.raster,),max_job_bytes=10000))
    def test_curve_before_geometry_and_quantization(self):
        source=GrayRaster(3,2,4,'bottom-up',bytes((10,70,200,99,30,120,250,88)))
        curve=self.native.gamma8(1800);mapped=GrayRaster(3,2,4,'bottom-up',bytes(curve[v] if i%4<3 else v for i,v in enumerate(source.data)))
        for angle in (0,90,180,270):
            width,height=(2,3) if angle%180 else (3,2);page=MonoPage(width,height,600,600,9,7,0,0)
            for method,cut in (('threshold',128),('bayer4',None)):
                base=RenderPlan(angle,True,0,0,method,cut,0,0)
                a=render(source,page,dataclasses.replace(base,intensity_table=curve),stripe_height=128,codec='two-line-tp')
                b=render(mapped,page,base,stripe_height=128,codec='two-line-tp')
                self.assertEqual(a.raster.bitmap,b.raster.bitmap)
    def test_exact_curve_extent(self):
        base=RenderPlan(0,False,0,0,'threshold',128,0,0)
        for table in (b'',b'0'*255,b'0'*257,bytearray(256),list(range(256))):
            with self.assertRaises(WireFault):dataclasses.replace(base,intensity_table=table)
if __name__=='__main__':unittest.main()
