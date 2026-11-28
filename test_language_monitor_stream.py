"""PJL byte oracle and upper stream/real system adapter using synthetic APIs."""
from pathlib import Path
import ctypes as c
import random,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
NATIVE=ROOT/'driver_reimplementation/native'
CASES=('normal','invalid','settings','settings-skip','recent-other','kind3','no-reader','no-named','fallback','no-module','no-open','no-get','no-close',
       'open-fail','open-dirty','open-null','close-fail','get-fail','wrong-type','wrong-size','timeouts','custom-init','reinitialize',
       'read','read-abort','read-fail','read-over','stale-job','phase2','phase3','phase4','phase5','hook0','hook1','hook2','hook1-discard',
       'shared','shared-missing','reentry','short','zero-retry','timeout-strict','timeout-wrap','prefix-fail','payload-fail','overcount',
       'cancel-error','cancel-both','cancel-close-fail','cancel-no-setjob','empty','bad-args','overflow')
SOURCES=('language_monitor_base.c','language_monitor_win32.c','language_monitor_pjl.c','language_monitor_stream.c','language_monitor_stream_win32.c')
class Job(c.Structure):_fields_=[(n,c.c_uint32) for n in ('kind','reader','named','job_id','read_seconds','write_seconds')]
class Settings(c.Structure):_fields_=[(n,c.c_uint32) for n in ('density','jam','recent','duplex','quiet','auto_check','auto','tsunami','power')]
class Time(c.Structure):_fields_=[(n,c.c_uint16) for n in ('year','month','weekday','day','hour','minute','second','ms')]
class Plan(c.Structure):_fields_=[('size',c.c_uint32),('named',c.c_uint32),('offset',c.c_uint32*4),('length',c.c_uint32*4)]
def signed(n):return n if n<2**31 else n-2**32
def oracle(j,s,t):
    named=j.named
    if j.reader and j.kind==1:
        header=f'@PJL INFO STATUS\n@PJL USTATUS JOB = ON\n@PJL USTATUS PAGE = ON\n@PJL USTATUS DEVICE = ON\n@PJL USTATUS TIMED = {j.read_seconds//2}\n'
        header+=f'@PJL JOB NAME = "{signed(j.job_id)}"\n' if named else '@PJL JOB\n'
    else:
        header='@PJL JOB\n'
        if j.kind!=3:named=0
    body=''
    if j.kind!=3:
        density=signed(s.density)
        body=f'@PJL SET DENSITY={density if -8<=density<=8 else 0}\n@PJL SET JAMRECOVERY={"ON" if s.jam else "OFF"}\n'
        body+=f'@PJL SET JOBATTR="JobAttr4={t.year:04}{t.month:02}{t.day:02}{t.hour:02}{t.minute:02}{t.second:02}"\n'
        if s.recent==1:
            body+=f'@PJL SET DUPLEXIMAGEADJUST={(s.duplex-4)/2:.1f}\n@PJL SET QUIETMODE={"ON" if s.quiet else "OFF"}\n@PJL SET POWERSAVETIME={signed(s.auto) if s.auto_check else 0}\n'
            if not s.tsunami:body+=f'@PJL SET INACTIVEOFFTIME={signed(s.power)}\n'
        if j.kind==1:body+='@PJL INFO PAGECOUNT\n@PJL INQUIRE SERVICEID\n@PJL INQUIRE POWERSAVETIME\n@PJL INQUIRE INACTIVEOFFTIME\n@PJL INQUIRE LANG\n'
    return [b'\x1b%-12345X\n',header.encode(),body.encode(),b''],named
def inputs():
    rng=random.Random(11361210)
    edge=[0,1,2,3,4,5,8,9,0x7fffffff,0x80000000,0xfffffff7,0xfffffff8,0xffffffff]
    for i in range(1600):
        word=lambda:rng.choice(edge) if i<800 else rng.getrandbits(32)
        j=Job(rng.choice([1,2,3,4]),rng.choice([0,1]),rng.choice([0,1,2]),word(),word(),word())
        s=Settings(*(word() for _ in range(9)));s.recent=rng.choice([0,1,2]);s.tsunami=rng.choice([0,1]);s.auto_check=rng.choice([0,1])
        t=Time(*(rng.randrange(65536) for _ in range(8)))
        yield j,s,t
def vector_bytes():
    result=[]
    for j,s,t in inputs():
        segments,named=oracle(j,s,t);data=b''.join(segments);offsets=[];at=0
        for segment in segments:offsets.append(at);at+=len(segment)
        values=[getattr(obj,n) for obj in (j,s,t) for n,_ in obj._fields_]
        result.append(struct.pack('<6I9I8H10I',*values,len(data),named,*offsets,*(len(s) for s in segments))+data)
    return b''.join(result)
class Native(unittest.TestCase):
    def scenarios(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-lm-stream-') as name:
            binary=Path(name)/'fixture'
            r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DLM_TEST_API','-I'+str(NATIVE),*flags,
                              *(str(NATIVE/n) for n in SOURCES),str(ROOT/'test_language_monitor_stream.c'),'-o',str(binary)],capture_output=True,timeout=45)
            self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=15)
                    self.assertEqual(r.returncode,0,(r.stdout+r.stderr).decode());self.assertFalse(r.stderr)
                    self.assertEqual(r.stdout,(case+' language monitor stream passed; synthetic APIs only\n').encode())
            vectors=Path(name)/'vectors.bin';vectors.write_bytes(vector_bytes())
            r=subprocess.run([str(binary),'vectors',str(vectors)],capture_output=True,timeout=15)
            self.assertEqual(r.returncode,0,(r.stdout+r.stderr).decode());self.assertEqual(r.stdout,b'1600 independent PJL vectors passed\n');self.assertFalse(r.stderr)
    def test_optimized(self):self.scenarios(['-O2'])
    def test_sanitizers(self):self.scenarios(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
    def test_prefix_oracle(self):
        with tempfile.TemporaryDirectory(prefix='m1136-pjl-') as name:
            library=Path(name)/'prefix.so'
            r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-DLM_TEST_API','-shared','-fPIC',str(NATIVE/'language_monitor_pjl.c'),'-o',str(library)],capture_output=True,timeout=45)
            self.assertEqual(r.returncode,0,r.stderr.decode());dll=c.CDLL(str(library));fn=dll.lms_prefix;fn.argtypes=[c.POINTER(Job),c.POINTER(Settings),c.POINTER(Time),c.c_void_p,c.c_uint32,c.POINTER(Plan)];fn.restype=c.c_int
            for i,(j,s,t) in enumerate(inputs()):
                segments,named=oracle(j,s,t);expected=b''.join(segments);plan=Plan();out=c.create_string_buffer(b'~'*2048,2048)
                self.assertEqual(fn(c.byref(j),c.byref(s),c.byref(t),out,len(expected)-1,c.byref(plan)),0,i);self.assertEqual(out.raw,b'~'*2048)
                self.assertEqual(plan.size,len(expected));self.assertEqual(plan.named,named)
                self.assertEqual(fn(c.byref(j),c.byref(s),c.byref(t),out,len(expected),c.byref(plan)),1,i)
                self.assertEqual(out.raw[:len(expected)],expected,i);self.assertEqual(out.raw[len(expected):],b'~'*(2048-len(expected)))
                at=0
                for k,segment in enumerate(segments):
                    self.assertEqual((plan.offset[k],plan.length[k]),(at,len(segment)));at+=len(segment)
            self.assertEqual(fn(None,c.byref(s),c.byref(t),out,2048,c.byref(plan)),0)
if __name__=='__main__':unittest.main()
