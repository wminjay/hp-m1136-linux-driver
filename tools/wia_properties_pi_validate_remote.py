"""Ordinary-user native WIA service fixture, with host-supplied FILES/PINS/RUN_NAME."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
import sys
assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
assert sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and os.getcwd()=='/'
parent=Path('/home/jamie/m1136-driver-builds');meta=parent.lstat()
assert stat.S_ISDIR(meta.st_mode) and (meta.st_uid,meta.st_gid,stat.S_IMODE(meta.st_mode))==(1000,1000,0o700)
work=parent/RUN_NAME;work.mkdir(mode=0o700)
for name,encoded in FILES.items():
    data=base64.b64decode(encoded,validate=True);assert hashlib.sha256(data).hexdigest()==PINS[name]
    path=work/name;path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with path.open('xb') as stream:stream.write(data)
    path.chmod(0o400)
native=work/'driver_reimplementation/native'
args=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-O2','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-DWA_TEST_API','-I'+str(native),str(native/'wia_properties.c'),str(native/'wia_services_win32.c'),str(work/'test_wia_properties.c'),'-o',str(work/'wia-fixture')]
env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
records=[]
for label,argv in [('compile',args),('fixture',[str(work/'wia-fixture')])]:
    r=subprocess.run(argv,cwd='/',env=env,stdin=subprocess.DEVNULL,capture_output=True,close_fds=True,timeout=90)
    (work/(label+'.stdout')).write_bytes(r.stdout);(work/(label+'.stderr')).write_bytes(r.stderr)
    records.append(dict(label=label,wait=r.returncode,stdout_sha256=hashlib.sha256(r.stdout).hexdigest()))
    (work/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
    assert r.returncode==0 and not r.stderr
    if label=='fixture':assert r.stdout==b'12 WIA property groups passed; 180 requests; synthetic services only\n'
binary=(work/'wia-fixture').read_bytes();assert binary[:5]==b'\x7fELF\x01' and int.from_bytes(binary[18:20],'little')==40
print(json.dumps(dict(result='armv6-wia-property-fixture-passed',directory=str(work),groups=12,requests=180,commands=records,pointer_bytes=4,source_pins=PINS,binary_bytes=len(binary),binary_sha256=hashlib.sha256(binary).hexdigest(),synthetic_wia_service=True,pe_executions=0,root_invocations=0,usb_opened=False,services_modified=False,physical_scan_executed=False,driver_complete=False),sort_keys=True),flush=True)
