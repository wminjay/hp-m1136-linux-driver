"""Upload an exact ordinary-user package and run ONLY its read-only review.

FILES, MANIFEST, PACKAGE_SHA256 and RUN_NAME are fixed by the local packager.
No controller execution, sudo, formal marker, backend, service action or USB.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import stat
import struct
import sys


def need(value,why):
    if not value:raise ValueError(why)


u=os.uname()
need((u.sysname,u.nodename,u.release,u.machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==
     ('Linux','printpi','6.12.109+rpt-rpi-v6','armv6l',1000,1000,4),'ordinary package review host')
need(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and os.getcwd()=='/','isolated interpreter')
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
need(hashlib.sha256(MANIFEST).hexdigest()==PACKAGE_SHA256 and len(MANIFEST)<=16384,'fixed package pin')
meta=json.loads(MANIFEST)
need(set(meta['files'])==set(FILES) and 1<=len(FILES)<=40,'fixed package inventory')
parent=Path('/home/jamie/m1136-driver-builds');s=parent.lstat()
need(parent.resolve(strict=True)==parent and stat.S_ISDIR(s.st_mode) and s.st_uid==1000 and not s.st_mode&0o022,'package parent')
need(re.fullmatch('first-page-package-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}',RUN_NAME),'new package namespace')
work=parent/RUN_NAME;work.mkdir(mode=0o700)
for name,raw in FILES.items():
    need(not name.startswith('/') and '..' not in Path(name).parts,'relative package file')
    data=base64.b64decode(raw,validate=True);fact=meta['files'][name]
    need(len(data)==fact['bytes'] and hashlib.sha256(data).hexdigest()==fact['sha256'],'package upload changed')
    path=work/name;path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with path.open('xb') as stream:stream.write(data);stream.flush();os.fsync(stream.fileno())
    path.chmod(0o400)
with (work/'package.json').open('xb') as stream:stream.write(MANIFEST);stream.flush();os.fsync(stream.fileno())
(work/'package.json').chmod(0o400)
print(json.dumps(dict(stage='package-deployed-review-only',directory=str(work),package_sha256=PACKAGE_SHA256),sort_keys=True),flush=True)
sys.path.insert(0,str(work))
from tools import print_first_page_entry as entry
result,_,_=entry.review(work,MANIFEST,expected_package_sha256=PACKAGE_SHA256)
with (work/'review.json').open('xb') as stream:
    stream.write(entry.client.encoded(result)+b'\n');stream.flush();os.fsync(stream.fileno())
print(entry.client.encoded(result).decode(),flush=True)
