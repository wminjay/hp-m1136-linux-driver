"""Original EndDoc/EOJ flow with injected lifecycle services and byte oracle."""
from pathlib import Path
import ctypes as c
import random,shutil,struct,subprocess,tempfile,unittest
from test_language_monitor_stream import Job,SOURCES
ROOT=Path(__file__).resolve().parent
NATIVE=ROOT/'driver_reimplementation/native'
LANGS=(0x40c,0x410,0x407,0x40a,0x406,0x413,0x40b,0x414,0x41d,0x419,0x41f,0x415,0x405,0x40e,0x416)
CASES=('normal','invalid','reinitialize','generic','suffix','empty-suffix','named-suffix','no-reader','offline','deleting','readback-fail','no-readback','notify-fail',
       'deferred','wait-deferred','generic-timeout','generic-deleting','pending-error','offline-error','defer-fail','reset-fail','wait-fail','stop-fail',
       'start-fail','start-dirty','cancel-request','cancel1223','cancel1236','cancel1167','write-fail','write-over','write-short','write-zero','write-timeout',
       'channel','complete-fail','release-fail','reentry','null-hook','hook1','hook2','hook-generic','hook-kind3','command-fail','shared','shared-missing',
       'unknown','unknown-generic','tsunami','lang-fallback','recent','setting-fail','thread-timeout','kind3','offline-nt')+tuple(f'lang-{n:x}' for n in LANGS)
class Frame(c.Structure):_fields_=[('size',c.c_uint32),('offset',c.c_uint32*3),('length',c.c_uint32*3)]
def vectors():
    rng=random.Random(12101136);edges=(0,1,0x7fffffff,0x80000000,0xffffffff)
    for i in range(1600):
        j=Job(rng.choice([0,1,2,3,4,0xffffffff]),rng.getrandbits(32),rng.choice([0,1,2]),rng.choice(edges) if i<800 else rng.getrandbits(32),60,60)
        job_id=j.job_id if j.job_id<2**31 else j.job_id-2**32
        line=f'@PJL EOJ NAME = "{job_id}"\n' if j.kind==1 and j.named else '@PJL EOJ\n'
        segments=(b'\x1b%-12345X\n',line.encode(),b'\x1b%-12345X');data=b''.join(segments)
        yield j,Frame(len(data),(c.c_uint32*3)(0,10,10+len(segments[1])),(c.c_uint32*3)(*(len(s) for s in segments))),data
def vector_bytes():
    return b''.join(struct.pack('<13I',*(getattr(j,n) for n,_ in j._fields_),p.size,*p.offset,*p.length)+b for j,p,b in vectors())
class Native(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-lm-end-') as name:
            binary=Path(name)/'fixture'
            r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DLM_TEST_API','-I'+str(NATIVE),*flags,*(str(NATIVE/n) for n in SOURCES),str(NATIVE/'language_monitor_end.c'),str(ROOT/'test_language_monitor_end.c'),'-o',str(binary)],capture_output=True,timeout=45)
            self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=15);self.assertEqual(r.returncode,0,(r.stdout+r.stderr).decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,(case+' language monitor EndDoc passed; synthetic services only\n').encode())
            path=Path(name)/'vectors.bin';path.write_bytes(vector_bytes());r=subprocess.run([str(binary),'vectors',str(path)],capture_output=True,timeout=15);self.assertEqual(r.returncode,0,(r.stdout+r.stderr).decode());self.assertEqual(r.stdout,b'1600 independent EOJ vectors passed\n');self.assertFalse(r.stderr)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
    def test_oracle(self):
        with tempfile.TemporaryDirectory(prefix='m1136-eoj-') as name:
            path=Path(name)/'eoj.so';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DLM_TEST_API','-O2','-shared','-fPIC',*(str(NATIVE/n) for n in ('language_monitor_base.c','language_monitor_pjl.c','language_monitor_stream.c','language_monitor_end.c')),'-o',str(path)],capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());dll=c.CDLL(str(path));fn=dll.lme_eoj;fn.argtypes=[c.POINTER(Job),c.c_void_p,c.c_uint32,c.POINTER(Frame)];fn.restype=c.c_int
            for i,(j,p,expected) in enumerate(vectors()):
                actual=Frame();out=c.create_string_buffer(b'~'*64,64);self.assertFalse(fn(c.byref(j),out,len(expected)-1,c.byref(actual)),i);self.assertEqual(out.raw,b'~'*64);self.assertEqual(bytes(actual),bytes(p));self.assertTrue(fn(c.byref(j),out,len(expected),c.byref(actual)),i);self.assertEqual(bytes(actual),bytes(p));self.assertEqual(out.raw,expected+b'~'*(64-len(expected)))
            self.assertFalse(fn(None,out,64,c.byref(actual)))
if __name__=='__main__':unittest.main()
