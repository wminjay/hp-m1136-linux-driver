"""Run current numerical code, load its actual .so and render synthetic data."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,secrets,subprocess,sys
ROOT=Path(__file__).resolve().parents[3];HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
from test_print_math import vector_cases
import struct
def main():
    names=['driver_reimplementation/native/print_math.h','driver_reimplementation/native/print_math.c','driver_reimplementation/native/print_math_power.c','test_print_math.c','test_print_math.py','test_print_math_render.py','test_print_render.py']
    names+=['driver_reimplementation/'+n+'.py' for n in ('__init__','print_math','print_render','print_job','print_zjs','print_jbig','print_jbig_tables','print_jbig_tpb','print_jbig_at')]
    work=HERE/'pi-native';work.mkdir(mode=0o700);snapshots=work/'sources';snapshots.mkdir(mode=0o700)
    files={}
    for name in names:
        raw=(ROOT/name).read_bytes();p=snapshots/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);files[name]=base64.b64encode(raw).decode()
    pins={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in names};(work/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n')
    values=[struct.unpack('<Q',struct.pack('<d',v))[0] for v in (0.,-0.,.5,-.5,1.,-1.,2.,-2.,3.,-3.,1e-300,-1e-300,float('inf'),-float('inf'))]+[0x7ff8000000000001,0x7ff8000000000021,0xfff8000000000001,0x7ff0000000000001,0xfff0000000000021]
    payload=b''.join(struct.pack('<dd',a,b) for a,b in vector_cases())+b''.join(struct.pack('<QQ',a,b) for a in values for b in values)
    native=ROOT/'driver_reimplementation/native';binary=work/'host-vectors'
    args=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-I'+str(native),str(native/'print_math.c'),str(native/'print_math_power.c'),str(ROOT/'test_print_math.c'),'-o',str(binary)]
    r=subprocess.run(args,capture_output=True,timeout=45);assert r.returncode==0 and not r.stderr,r.stderr.decode()
    r=subprocess.run([str(binary),'vectors'],input=payload,capture_output=True,timeout=45);assert r.returncode==0 and not r.stderr and len(r.stdout)==len(payload)
    (work/'vectors.input').write_bytes(payload);(work/'vectors.expected').write_bytes(r.stdout)
    run='print-math-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    program=('FILES='+repr(files)+'\nRUN_NAME='+repr(run)+'\nINPUT='+repr(base64.b64encode(payload).decode())+'\nEXPECTED='+repr(hashlib.sha256(r.stdout).hexdigest())+'\n').encode()+br'''
from pathlib import Path
import base64,hashlib,json,os,stat,struct,subprocess,time,sys,io,unittest
assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
parent=Path('/home/jamie/m1136-driver-builds');info=parent.lstat();assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid)==(1000,1000) and not info.st_mode&0o022
work=parent/RUN_NAME;work.mkdir(mode=0o700);pins={};commands=[];artifacts={}
for name,encoded in FILES.items():
 p=work/name;assert p.resolve().is_relative_to(work.resolve());p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
 raw=base64.b64decode(encoded,validate=True)
 with p.open('xb') as stream:stream.write(raw)
 p.chmod(0o400);pins[name]=hashlib.sha256(raw).hexdigest()
payload=base64.b64decode(INPUT,validate=True);env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
def run(label,args,data=None):
 begin=time.monotonic();r=subprocess.run(args,cwd=work,env=env,input=data,stdin=None if data is not None else subprocess.DEVNULL,capture_output=True,close_fds=True,timeout=180)
 for name in ('stdout','stderr'):(work/(label+'.'+name)).write_bytes(getattr(r,name))
 row=dict(label=label,args=args,wait=r.returncode,seconds=time.monotonic()-begin)
 for name in ('stdout','stderr'):
  raw=getattr(r,name);row[name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
 commands.append(row);(work/'commands.json').write_text(json.dumps(commands,indent=2)+chr(10));assert r.returncode==0 and not r.stderr,(label,r.returncode,r.stderr.decode())
 return r.stdout
native=work/'driver_reimplementation/native';common=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-I'+str(native),str(native/'print_math.c'),str(native/'print_math_power.c')]
for optimization in ('-O0','-O2'):
 name='math-'+optimization[1:];binary=work/name;run('compile-'+name,[*common,optimization,'test_print_math.c','-o',str(binary)]);binary.chmod(0o500)
 assert run('self-'+name,[str(binary)])==b'print math passed; binary64 numerical core only'+bytes([10])
 output=run('vectors-'+name,[str(binary),'vectors'],payload);assert len(output)==len(payload) and hashlib.sha256(output).hexdigest()==EXPECTED
 artifacts[name]=dict(bytes=binary.stat().st_size,sha256=hashlib.sha256(binary.read_bytes()).hexdigest())
library=work/'libm1136_print_math.so';run('compile-shared',[*common,'-O2','-shared','-fPIC','-o',str(library)]);library.chmod(0o500)
for name in (*artifacts,library.name):
 path=work/name;needed=run('imports-'+name,['/usr/bin/nm','-D','--undefined-only',str(path)]).decode()
 assert not any(s in needed for s in ('pow','log','exp','sqrt','libusb','hpmud','sane_','socket@','connect@','system@','popen@'))
 raw=path.read_bytes();assert raw[:7]==b'ELF' and struct.unpack_from('<H',raw,18)[0]==40
artifacts[library.name]=dict(bytes=library.stat().st_size,sha256=hashlib.sha256(library.read_bytes()).hexdigest())
sys.path.insert(0,str(work))
from driver_reimplementation.print_math import NativePrintMath
import test_print_math_render,test_print_render
class PiIntegration(test_print_math_render.Integration):
 @classmethod
 def setUpClass(cls):cls.native=NativePrintMath(library);cls.path=library
 @classmethod
 def tearDownClass(cls):pass
suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(c) for c in (PiIntegration,test_print_render.SourceTests,test_print_render.RenderTests))
stream=io.StringIO();result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite);(work/'python-tests.log').write_text(stream.getvalue());assert result.wasSuccessful(),stream.getvalue()
assert all(hashlib.sha256((work/name).read_bytes()).hexdigest()==h for name,h in pins.items())
print(json.dumps(dict(result='PASS-real-ARMv6-numerical-and-shared-library-rendering',directory=str(work),source_pins=pins,commands=commands,artifacts=artifacts,vector_pairs=len(payload)//16,vector_executions=2,vector_output_sha256=EXPECTED,python_tests=result.testsRun,python_log=stream.getvalue(),loaded_actual_shared_library=True,uid=1000,root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,driver_complete=False)),flush=True)
'''
    ast.parse(program,feature_version=(3,11))
    return exchange(work,program,scope='ordinary uid1000 ARMv6 native independent math execution, two C vector runs and actual .so load through production binding/rendering on synthetic pixels; no sudo, USB, services, printer jobs, user documents or Windows/VM action')
if __name__=='__main__':raise SystemExit(main())
