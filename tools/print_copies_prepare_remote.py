"""Prepare fixed source/byte package as ordinary Pi user; model callbacks only."""
import base64
import hashlib
import json
import os
from pathlib import Path
import stat
import struct
import subprocess
import sys

assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
parent=Path('/home/jamie/m1136-driver-builds');s=parent.lstat()
assert stat.S_ISDIR(s.st_mode) and (s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))==(1000,1000,0o700)
native_path=Path(NATIVE);s=native_path.lstat()
assert native_path.resolve(strict=True)==native_path and stat.S_ISREG(s.st_mode) and (s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode),s.st_nlink,s.st_size)==(1000,1000,0o500,1,12500)
native=native_path.read_bytes();assert hashlib.sha256(native).hexdigest()==NATIVE_PIN
files={n:base64.b64decode(d,validate=True) for n,d in FILES.items()};files['libdevice_usb_linux.so']=native
models={n:base64.b64decode(d,validate=True) for n,d in MODELS.items()}
work=parent/RUN_NAME;work.mkdir(mode=0o700);model=parent/MODEL_NAME;model.mkdir(mode=0o700)
for directory,source in ((work,files),(model,{**files,**models})):
    for name,data in source.items():
        assert not name.startswith('/') and '..' not in name.split('/')
        target=directory/name;target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        with target.open('xb') as stream:stream.write(data);stream.flush();os.fsync(stream.fileno())
        target.chmod(0o500 if name.endswith('.so') and directory==work else 0o400)
sys.path.insert(0,str(model))
from tools import print_copies_package as package
usb=Path('/sys/bus/usb/devices/1-1.3');address=int((usb/'devnum').read_text().strip())
assert (usb/'serial').read_text().strip()=='000000000QHDAGR6PR1a' and hashlib.sha256((usb/'descriptors').read_bytes()).hexdigest()=='e4969af455a2367264e76ae2a3ca9d45928224fadd4c54938ffeb212585b1f20'
p=dict(address=address,library_sha256=NATIVE_PIN,library_bytes=len(native),output_name=OUTPUT_NAME,print_test=PLAN)
manifest=package.manifest(files,p);pin=hashlib.sha256(manifest).hexdigest()
(work/'package.json').write_bytes(manifest);(work/'package.json').chmod(0o400);package.verify(work,pin)
program='import sys,unittest,json;sys.path.insert(0,'+repr(str(model))+');r=unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromName("test_print_copies_run"));print(json.dumps(dict(tests=r.testsRun,success=r.wasSuccessful(),skips=len(r.skipped))));sys.exit(not r.wasSuccessful() or r.testsRun!='+str(MODEL_TESTS)+' or bool(r.skipped))'
env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
r=subprocess.run(('/usr/bin/python3.11','-I','-S','-B','-c',program),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd='/',env=env,close_fds=True)
(model/'tests.stdout').write_bytes(r.stdout);(model/'tests.stderr').write_bytes(r.stderr)
print(json.dumps(dict(stage='two-copy-model-tests',returncode=r.returncode,stdout=r.stdout.decode('ascii'),stderr=r.stderr.decode('ascii','replace')),sort_keys=True),flush=True)
assert r.returncode==0
args=['--job',str(work/'job.bin'),'--library',str(work/'libdevice_usb_linux.so'),'--library-sha256',NATIVE_PIN,
      '--address',str(address),'--output',str(parent/OUTPUT_NAME)]
program='import sys;sys.path.insert(0,'+repr(str(work))+');from tools.print_copies_once import main;raise SystemExit(main('+repr(args)+'))'
preview=subprocess.run(('/usr/bin/python3.11','-I','-S','-B','-c',program),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd='/',env=env,close_fds=True)
assert preview.returncode==0 and not preview.stderr
row=json.loads(preview.stdout);assert row==dict(result='two-copy-plan-only',plan=PLAN,device_opened=False,native_library_loaded=False)
package.verify(work,pin)
print(json.dumps(dict(stage='two-copy-prepared',directory=str(work),package_sha256=pin,plan=p,model_tests=json.loads(r.stdout),
    preview=row,root_invocations=0,usb_opened=False,services_modified=False,native_library_loaded=False,execution_consumed=False),sort_keys=True),flush=True)
