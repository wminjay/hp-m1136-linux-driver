"""PJL dispatch, FF reader batches, read-loop policy and independent oracles."""
from pathlib import Path
import ctypes as c
import math,random,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
NATIVE=ROOT/'driver_reimplementation/native'
REPORTS=('UTMEMORY','UTPRINT','UTPAPER','UTPRODSETTING','PRODINFO','LOG','TRACKING','SUPPLIES','CONFIGPAGE','NETWORK')
CASES=('invalid','reinitialize','bad-arguments','service-id','service-overflow','service-long','duplex','duplex-max','recent','quiet','quiet-other','power','power-zero','power-invalid','inactive','language','scanf-whitespace','class-first','hook-consume','hook-fallthrough','no-default-hook','online','online-true',
       'start','start-partial-number','start-unquoted','end','end-generic','end-other','end-min','end-deleting','end-invalid-result','end-no-name','canceled','canceled-generic','sync-end','sync-wait','page','memory','pagecount','pagecount-named','status','status-gate','config',
       *('report-'+n for n in REPORTS),'supplies','supplies-unknown','properties','properties-malformed','properties-negative','batch','batch-exit','drop-tail','nul','ordinary-failure','fatal','fatal-batch','reentry','unknown',
       'run-zero','run-abort','run-wrap','run-first-unlimited','run-error','run-over','run-stop','run-reentry','run-timeout','run-no-timeout','run-nul')
SOURCES=('language_monitor_reply.c','language_monitor_reader.c')
class Map(c.Structure):_fields_=[('code',c.c_uint32),('mask',c.c_uint32),('reserved',c.c_uint32*2)]
class Status(c.Structure):_fields_=[('code',c.c_uint32),('severity',c.c_uint32),('mask',c.c_uint32)]
COMMON={10001:0,10002:128,10003:32768,10004:512,30016:2097152,40010:262144,40021:4194304}
def status_oracle(code,custom):
    severity=3 if code<19999 else 30000 if code==19999 else 2
    for key,value in custom:
        if not key:break
        if key==code:return severity,value
    if code in COMMON:return severity,COMMON[code]
    for low,high,mask in ((11000,11999,16),(30000,30999,64),(41000,41999,16),(42000,42999,8),(50000,50999,2)):
        if low<=code<=high:return severity,mask
    return 0,0
def expected_oracles():
    hashes=[]
    for rows in ([],[(10007,1024),(10023,1024),(10031,512),(42000,8),(42001,8)],[(10001,77),(19999,99),(0,0),(40021,1)]):
        h=2166136261
        for code in range(65536):
            for b in struct.pack('<III',code,*status_oracle(code,rows)):h=((h^b)*16777619)&0xffffffff
        hashes.append(h)
    return f'reply_oracles status0={hashes[0]} status1={hashes[1]} status2={hashes[2]} duplex=16105\n'.encode()
class Native(unittest.TestCase):
    def scenarios(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-replies-') as name:
            binary=Path(name)/'fixture';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DLM_TEST_API','-I'+str(NATIVE),*flags,*(str(NATIVE/n) for n in SOURCES),str(ROOT/'test_language_monitor_reply.c'),'-o',str(binary)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=15);self.assertEqual(r.returncode,0,(r.stdout+r.stderr).decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,(case+' language monitor reply passed; synthetic effects only\n').encode())
            r=subprocess.run([str(binary),'oracles'],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,(r.stdout+r.stderr).decode());self.assertEqual(r.stdout,expected_oracles());self.assertFalse(r.stderr)
    def test_optimized(self):self.scenarios(['-O2','-ffp-contract=off'])
    def test_sanitizers(self):self.scenarios(['-O1','-ffp-contract=off','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
    def library(self,path):
        r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-shared','-fPIC','-DLM_TEST_API',*(str(NATIVE/n) for n in SOURCES),'-o',str(path)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode());return c.CDLL(str(path))
    def test_status_oracle(self):
        with tempfile.TemporaryDirectory(prefix='m1136-status-') as name:
            dll=self.library(Path(name)/'reply.so');fn=dll.lmp_status_map;fn.argtypes=[c.c_uint32,c.POINTER(Map),c.c_uint32,c.POINTER(Status)];fn.restype=c.c_int
            rng=random.Random(1136);codes=list(range(65536))+[rng.getrandbits(32) for _ in range(4096)]
            for rows in ([],[(10007,1024),(10023,1024),(10031,512),(42000,8),(42001,8)],[(10001,77),(19999,99),(0,0),(40021,1)]):
                array=(Map*len(rows))(*(Map(k,v,(c.c_uint32*2)(0,0)) for k,v in rows));result=Status()
                for code in codes:
                    self.assertTrue(fn(code,array,len(rows),c.byref(result)));self.assertEqual((result.code,result.severity,result.mask),(code,*status_oracle(code,rows)))
    def test_duplex_oracle(self):
        with tempfile.TemporaryDirectory(prefix='m1136-duplex-') as name:
            dll=self.library(Path(name)/'reply.so');fn=dll.lmp_duplex;fn.argtypes=[c.c_char_p];fn.restype=c.c_uint32;rng=random.Random(1210)
            raw=list(range(101))+[2**31-1,2**31,2**32-2,2**32-1]+[rng.getrandbits(32) for _ in range(16000)]
            for n in raw:self.assertEqual(fn(f'{(n-4)/2:.1f}'.encode()),n)
            for text in ('0.1','-1.95','0x1.8p4','1e20','-1e20','nan','inf','-inf','-2.00000000000000001'):
                value=float.fromhex(text) if text.startswith('0x') else float(text);value=value*2+4;expected=int(value)&0xffffffff if math.isfinite(value) and -2**63<=value<2**63 else 0;self.assertEqual(fn(text.encode()),expected,text)
            self.assertEqual(fn(b'invalid'),4);self.assertEqual(fn(None),0)
if __name__=='__main__':unittest.main()
