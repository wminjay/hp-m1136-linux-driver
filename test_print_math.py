"""Boundary and portable numerical tests; original x87 ABI is not exercised."""
from pathlib import Path
import math,random,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;NATIVE=ROOT/'driver_reimplementation/native'
SOURCES=('print_math.c','print_math_power.c')
def bits(x):return struct.unpack('<Q',struct.pack('<d',x))[0]
def vector_cases():
    cases=[(2.,float(n)) for n in range(-1075,1025)]
    rng=random.Random(1136)
    cases.extend((2.**rng.uniform(-8,8),rng.uniform(-64,64)) for _ in range(4000))
    cases.extend((-float(x),float(y)) for x in range(1,33) for y in range(-17,18))
    return cases
class Math(unittest.TestCase):
    def run_model(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-math-') as d:
            binary=Path(d)/'fixture';args=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',*flags,'-I'+str(NATIVE),*(str(NATIVE/n) for n in SOURCES),str(ROOT/'test_print_math.c'),'-o',str(binary)]
            r=subprocess.run(args,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode())
            r=subprocess.run([str(binary)],capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            self.assertEqual(r.stdout,b'print math passed; binary64 numerical core only\n')
            cases=vector_cases();raw=b''.join(struct.pack('<dd',x,y) for x,y in cases)
            r=subprocess.run([str(binary),'vectors'],input=raw,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(len(r.stdout),16*len(cases))
            for index,(x,y) in enumerate(cases):
                actual,range_,parity=struct.unpack_from('<QII',r.stdout,index*16)
                try:expected=bits(math.pow(x,y))
                except OverflowError:expected=bits(math.copysign(math.inf,-1. if x<0 and y%2 else 1.))
                with self.subTest(x=x,y=y):
                    self.assertLessEqual(abs(actual-expected),2)
                    self.assertEqual(range_,4 if actual&0x7fffffffffffffff==0x7ff0000000000000 else 8 if actual&0x7ff0000000000000==0 else 0)
                    self.assertEqual(parity,0 if y!=math.trunc(y) else 1 if int(y)%2 else 2)
    def test_optimized(self):self.run_model(['-O2'])
    def test_sanitizers(self):self.run_model(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
