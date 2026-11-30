"""Ordinary-user package preparation and model tests; no scan or root action."""
import base64
import hashlib
import json
import os
from pathlib import Path
import stat
import struct
import subprocess
import sys


def need(value,reason):
    if not value:raise ValueError(reason)


need((os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==
     ('printpi','armv6l',1000,1000,4),'fixed ordinary Pi preparer')
parent=Path('/home/jamie/m1136-driver-builds');s=parent.lstat()
need(stat.S_ISDIR(s.st_mode) and (s.st_uid,s.st_gid)==(1000,1000) and not s.st_mode&0o022,'build parent')
work=parent/RUN_NAME;work.mkdir(mode=0o700,exist_ok=False)
library=Path(NATIVE_DIRECTORY)/'libscan_usb_linux.so';s=library.lstat()
need(library.resolve(strict=True)==library and stat.S_ISREG(s.st_mode) and
     (s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode),s.st_nlink,s.st_size)==(1000,1000,0o500,1,NATIVE_BYTES),'reviewed native library')
native=library.read_bytes();need(hashlib.sha256(native).hexdigest()==NATIVE_PIN,'native library changed')
files={name:base64.b64decode(value,validate=True) for name,value in FILES.items()};files['libscan_usb_linux.so']=native
for name,data in files.items():
    need(not name.startswith('/') and '..' not in name.split('/'),'relative package source')
    path=work/name;path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with path.open('xb') as stream:stream.write(data);stream.flush();os.fsync(stream.fileno())
    path.chmod(0o500 if name.endswith('.so') else 0o400)
models=parent/MODEL_NAME;models.mkdir(mode=0o700,exist_ok=False)
model_files={**files,**{name:base64.b64decode(value,validate=True) for name,value in MODELS.items()}}
for name,data in model_files.items():
    path=models/name;path.parent.mkdir(mode=0o700,parents=True,exist_ok=True);path.write_bytes(data);path.chmod(0o400)
sys.path.insert(0,str(models))
from tools import scan_capture_package as package
manifest=package.manifest(files,PLAN);package_pin=hashlib.sha256(manifest).hexdigest()
(work/'package.json').write_bytes(manifest);(work/'package.json').chmod(0o400)
package.verify(work,package_pin)
program='import sys,json,unittest;sys.path.insert(0,'+repr(str(models))+');r=unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromNames(("test_scanner_capture","test_scanner_capture_run","test_scan_capture_verify")));print(json.dumps(dict(tests=r.testsRun,success=r.wasSuccessful(),skips=len(r.skipped))));sys.exit(not r.wasSuccessful() or r.testsRun!='+str(MODEL_TEST_COUNT)+' or bool(r.skipped))'
tested=subprocess.run(('/usr/bin/python3.11','-I','-S','-B','-c',program),stdin=subprocess.DEVNULL,
    stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd='/',close_fds=True,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
(models/'tests.stdout').write_bytes(tested.stdout);(models/'tests.stderr').write_bytes(tested.stderr)
print(json.dumps(dict(stage='capture-entry-model-tests',returncode=tested.returncode,stdout=tested.stdout.decode('ascii'),
                     stderr=tested.stderr.decode('ascii','replace')),sort_keys=True),flush=True)
need(tested.returncode==0,'capture entry model tests')
args=['--template',str(work/'template.bin'),'--template-sha256',PLAN['capture']['template_sha256'],
      '--library',str(work/'libscan_usb_linux.so'),'--library-sha256',NATIVE_PIN,
      '--address',str(PLAN['address']),'--output',str(parent/PLAN['output_name']),'--roi',*map(str,PLAN['capture']['rect'])]
if PLAN['capture']['mode']=='RGB8':args.extend(('--mode','RGB8'))
if PLAN['capture']['resolution_dpi']!=150:args.extend(('--dpi',str(PLAN['capture']['resolution_dpi'])))
if PLAN['capture'].get('profile') is not None:args.extend(('--profile',PLAN['capture']['profile']))
preview_program='import sys;sys.path.insert(0,'+repr(str(work))+');from tools.scan_capture_once import main;raise SystemExit(main('+repr(args)+'))'
preview=subprocess.run(('/usr/bin/python3.11','-I','-S','-B','-c',preview_program),stdin=subprocess.DEVNULL,
    stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd='/',close_fds=True,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
need(preview.returncode==0 and not preview.stderr,'entry dry run')
row=json.loads(preview.stdout);need(row['result']=='scan-plan-only' and row['plan']==PLAN['capture'] and
    row['native_library_loaded'] is False and row['device_opened'] is False,'dry-run facts')
package.verify(work,package_pin)
usb=Path('/sys/bus/usb/devices/1-1.3')
need((usb/'devnum').read_text().strip()==str(PLAN['address']) and (usb/'serial').read_text().strip()=='000000000QHDAGR6PR1a' and
     hashlib.sha256((usb/'descriptors').read_bytes()).hexdigest()=='e4969af455a2367264e76ae2a3ca9d45928224fadd4c54938ffeb212585b1f20','fresh device cache')
print(json.dumps(dict(stage='capture-entry-prepared',directory=str(work),package_sha256=package_pin,plan=PLAN,
    model_tests=json.loads(tested.stdout),preview=row,root_invocations=0,services_modified=False,usb_opened=False,
    native_library_loaded=False,scan_started=False,execution_consumed=False),sort_keys=True),flush=True)
