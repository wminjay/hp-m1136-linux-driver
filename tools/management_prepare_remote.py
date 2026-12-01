"""Ordinary Pi build and synthetic tests; no real USB/library/root action."""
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
model=parent/MODEL_NAME;model.mkdir(mode=0o700,exist_ok=False)
files={name:base64.b64decode(value,validate=True) for name,value in FILES.items()}
models={name:base64.b64decode(value,validate=True) for name,value in MODELS.items()}
for directory,source in ((work,files),(model,{**files,**models})):
    for name,data in source.items():
        need(not name.startswith('/') and '..' not in name.split('/'),'relative source')
        path=directory/name;path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        with path.open('xb') as stream:stream.write(data);stream.flush();os.fsync(stream.fileno())
        path.chmod(0o400)
commands=[]
def command(label,args):
    r=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
        cwd='/',close_fds=True,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},timeout=90)
    (model/(label+'.stdout')).write_bytes(r.stdout);(model/(label+'.stderr')).write_bytes(r.stderr)
    commands.append(dict(label=label,args=args,returncode=r.returncode))
    need(r.returncode==0,label+' failed: '+r.stderr[-4096:].decode('utf-8', 'replace'));return r.stdout
flags=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-O2','-g0','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard',
       '-I'+str(model/'driver_reimplementation/native'),'-I/usr/include/libusb-1.0']
source=str(model/'driver_reimplementation/native/device_usb_linux.c')
fake=model/'device-fake'
command('compile-fake',flags+['-DDU_OFFLINE_TEST',source,str(model/'test_device_usb_linux.c'),'-o',str(fake)])
need(command('run-fake',[str(fake)])==b'123 fixed-profile USB and 7 CUPS usblp scenarios passed; fake USB only\n',
     'all fixed profiles')
library=work/'libdevice_usb_linux.so'
command('compile-real',flags+['-fPIC','-shared','-Wl,-z,now','-Wl,-z,relro',source,'-lusb-1.0','-o',str(library)])
library.chmod(0o500);binary=library.read_bytes();files[library.name]=binary
elf=command('elf',['/usr/bin/readelf','-h',str(library)]).decode('ascii')
imports=command('imports',['/usr/bin/nm','-D','--undefined-only',str(library)]).decode('ascii')
needed=command('dynamic',['/usr/bin/readelf','-d',str(library)]).decode('ascii')
need('ELF32' in elf and 'ARM' in elf and 'libusb-1.0.so.0' in needed and 'libusb_bulk_transfer' in imports and
     'libusb_claim_interface' in imports and 'hpmud' not in imports and 'bb_marvell' not in imports,'independent ARM libusb linkage')
program=('import sys,json,unittest;sys.path.insert(0,'+repr(str(model))+');'
         'r=unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromNames('+repr(MODEL_MODULES)+'));'
         'print(json.dumps(dict(tests=r.testsRun,success=r.wasSuccessful(),skips=len(r.skipped))));'
         'sys.exit(not r.wasSuccessful() or r.testsRun!='+repr(MODEL_TEST_COUNT)+' or bool(r.skipped))')
tested=command('model-tests',['/usr/bin/python3.11','-I','-S','-B','-c',program])
sys.path.insert(0,str(model))
from tools import management_package as package
from driver_reimplementation.management_run import plan
usb=Path('/sys/bus/usb/devices/1-1.3');address=int((usb/'devnum').read_text().strip())
need((usb/'serial').read_text().strip()=='000000000QHDAGR6PR1a' and
     hashlib.sha256((usb/'descriptors').read_bytes()).hexdigest()=='e4969af455a2367264e76ae2a3ca9d45928224fadd4c54938ffeb212585b1f20','fresh device cache')
p=dict(address=address,library_sha256=hashlib.sha256(binary).hexdigest(),library_bytes=len(binary),
       output_name=OUTPUT_NAME,queries=plan())
manifest=package.manifest(files,p);pin=hashlib.sha256(manifest).hexdigest()
(work/'package.json').write_bytes(manifest);(work/'package.json').chmod(0o400);package.verify(work,pin)
args=['--library',str(library),'--library-sha256',p['library_sha256'],'--address',str(address),'--output',str(parent/OUTPUT_NAME)]
preview_program='import sys;sys.path.insert(0,'+repr(str(work))+');from tools.management_once import main;raise SystemExit(main('+repr(args)+'))'
preview=json.loads(command('preview',['/usr/bin/python3.11','-I','-S','-B','-c',preview_program]))
need(preview==dict(result='management-plan-only',plan=plan(),native_library_loaded=False,device_opened=False),'plan-only entry')
media_program='import sys;sys.path.insert(0,'+repr(str(work))+');from tools.management_once import main;raise SystemExit(main('+repr(args+['--media-details'])+'))'
media_preview=json.loads(command('media-preview',['/usr/bin/python3.11','-I','-S','-B','-c',media_program]))
need(media_preview==dict(result='management-plan-only',plan=plan(media_details=True),native_library_loaded=False,
                         device_opened=False) and not (parent/OUTPUT_NAME).exists(),'media plan-only entry')
package.verify(work,pin)
print(json.dumps(dict(stage='management-prepared',directory=str(work),package_sha256=pin,plan=p,model_tests=json.loads(tested),
    fake_scenarios=123,usblp_fake_scenarios=7,commands=commands,preview=preview,media_preview=media_preview,
    root_invocations=0,services_modified=False,usb_opened=False,
    native_library_loaded=False,execution_consumed=False),sort_keys=True),flush=True)
