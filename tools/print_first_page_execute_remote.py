"""Execute the exact already-reviewed fixed-page package once, collect receipts.

DIRECTORY, PACKAGE_SHA256 and ENTRY_SHA256 are fixed by the local runner after
it verifies a completed review. Unlike deploy/review, THIS IS DEVICE WORK: the
entry owns formal reservation, root maintenance/issuance and one real gate.
No retry or repair is implemented. Only synthetic fixed-page files leave Pi.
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
     ('Linux','printpi','6.12.109+rpt-rpi-v6','armv6l',1000,1000,4),'ordinary execution parent host')
need(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and os.getcwd()=='/','isolated execution interpreter')
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
work=Path(DIRECTORY)
need(work.parent==Path('/home/jamie/m1136-driver-builds') and
     re.fullmatch('first-page-package-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}',work.name) and work.resolve(strict=True)==work,'fixed reviewed package directory')
s=work.lstat();need(stat.S_ISDIR(s.st_mode) and (s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))==(1000,1000,0o700),'private package')
path=work/'tools/print_first_page_entry.py';s=path.lstat()
need(path.resolve(strict=True)==path and stat.S_ISREG(s.st_mode) and
     (s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode),s.st_nlink)==(1000,1000,0o400,1),'pinned entry file')
need(hashlib.sha256(path.read_bytes()).hexdigest()==ENTRY_SHA256,'reviewed entry changed')
manifest=(work/'package.json').read_bytes()
need(hashlib.sha256(manifest).hexdigest()==PACKAGE_SHA256,'reviewed package changed')
sys.path.insert(0,str(work))
from tools import print_first_page_entry as entry
print(entry.client.encoded(dict(stage='reviewed-first-page-entry',package_sha256=PACKAGE_SHA256)).decode(),flush=True)
result=entry.execute(work,manifest,expected_package_sha256=PACKAGE_SHA256)
with (work/'execution-result.json').open('xb') as stream:
    stream.write(entry.client.encoded(result)+b'\n');stream.flush();os.fsync(stream.fileno())
print(entry.client.encoded(dict(stage='controller-returned',result=result)).decode(),flush=True)

# Known private synthetic-page evidence only, after the controller has done
# its owned-process cleanup. Each read checks metadata/identity before/after.
evidence={};problems=[]
def collect(directory,label,leaf,maximum,mode=0o600):
    fd=None
    try:
        entry.control.private_directory(directory)
        fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
        data=entry.control.read_private(fd,leaf,maximum,mode)
        evidence[label]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),base64=base64.b64encode(data).decode())
        return data
    except FileNotFoundError:
        evidence[label]=dict(absent=True)
    except BaseException as exc:
        problems.append(dict(file=label,error=type(exc).__name__))
    finally:
        if fd is not None:
            try:os.close(fd)
            except BaseException as exc:problems.append(dict(file=label,error=type(exc).__name__,phase='close'))
    return None

root=Path('/var/lib/m1136-first-page/registry')
for leaf,maximum in (('parent.once',68),('parent.control',131072),('admission.intent',192)):
    collect(root,'registry/'+leaf,leaf,maximum)
artifact=result.get('artifacts')
if type(artifact) is str:
    artifact=Path(artifact)
    need(artifact.parent==work.parent and re.fullmatch('first-page-run-[0-9a-f]{24}',artifact.name),'known controller artifact path')
    for leaf in ('stdout','stderr'):collect(artifact,'child/'+leaf,leaf,8192)
    capsule=collect(artifact/'bundle','bundle/plan.bin','plan.bin',280,0o400)
    if capsule is not None and len(capsule)==280:
        collect(root,'native/journal',capsule[168:200].hex()+'.pjt',2_097_152)
collect(work,'entry.once','entry.once',4096)
print(entry.client.encoded(dict(stage='fixed-page-evidence',files=evidence,problems=problems)).decode(),flush=True)
units=entry.window.snapshot()
print(entry.client.encoded(dict(stage='unit-metadata-after',units=units,paper_verified=False,retry_allowed=False)).decode(),flush=True)
success=(result.get('result')=='first-page-host-flow-returned' and result.get('classification')=='matching-host-return-reports-only' and
         type(result.get('child_wait')) is int and result['child_wait']==0 and type(result.get('root_wait')) is int and result['root_wait']==0 and
         result.get('services_restored') is True and not problems)
raise SystemExit(0 if success else 2)
