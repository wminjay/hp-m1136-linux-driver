"""Compile the dedicated real-backend child, measure it at READY, deny by EOF.

All files are fixed source/test assets supplied by the local runner. Never
issues authority, sends an admission request, pauses services or opens USB.
"""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
import resource
import secrets
import stat
import struct
import subprocess
import sys
import tempfile
import unittest


def need(value, reason):
    if not value:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


u = os.uname()
need((u.sysname,u.nodename,u.release,u.machine,os.getuid(),os.geteuid(),struct.calcsize('P')) ==
     ('Linux','printpi','6.12.109+rpt-rpi-v6','armv6l',1000,1000,4), 'test host')
need(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and os.getcwd() == '/', 'interpreter')
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
parent = Path('/home/jamie/m1136-driver-builds')
need(parent.resolve(strict=True)==parent and parent.stat().st_uid==1000 and not parent.stat().st_mode&0o022, 'build parent')
need(re.fullmatch(r'first-page-supervised-[0-9-]+[a-f0-9]{6}',RUN_NAME), 'run namespace')
work = parent/RUN_NAME
work.mkdir(mode=0o700)
os.chdir(work)
need(set(FILES)==set(ALLOWED_FILES) and len(FILES)<=40, 'source/asset allowlist')
for name,encoded in FILES.items():
    need(not name.startswith('/') and '..' not in Path(name).parts, 'relative source path')
    path = work/name
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with path.open('xb') as stream:
        stream.write(base64.b64decode(encoded,validate=True))
sys.path.insert(0,str(work))
from driver_reimplementation import print_first_page_prelaunch as page
from driver_reimplementation import print_first_page_authority as wire
from driver_reimplementation import print_runtime_text as rt
from tools.print_first_page_arm_static import USB

log = io.StringIO()
tested = unittest.TextTestRunner(stream=log,verbosity=2).run(
    unittest.defaultTestLoader.loadTestsFromName('tools.test_print_first_page_authority'))
(work/'native-refusal-tests.txt').write_text(log.getvalue())
print(json.dumps(dict(stage='native-refusal-tests',tests=tested.testsRun,success=tested.wasSuccessful())),flush=True)
need(tested.wasSuccessful(),log.getvalue())

# These constants are independent of paths reported by the process's maps.
library_pins = {
    'ld-linux-armhf.so.3':'ff87e5bd53fecc164dc499c5bccdef960b9c057f30ad0a601378c8bbdb9afca7',
    'libarmmem-v6l.so':'aab4f3f21955a90103056c5c9fe09685fe4d81320fa8a5b62d279c5135d7cc8d',
    'libc.so.6':'431c4b437fefaee3f5bd149cd57cabd5742fbeffc45a1ae018c40301b7feaff9',
    'libpthread.so.0':'f768540fa394a483922fe984bc0434968c88200b57dda6e7e38c2785c76e396e',
    'libudev.so.1.7.5':'8e40965f3b82407f3ccf176c949a7a104a8446d22ac3592f8ce8a1ed987ee4c7',
    'libusb-1.0.so.0.3.0':'3d8f27a2e7fcf3ea3ada5ddc18b89912490d704a43eb89b3ae2691a22a1059ba',
}
preload = Path('/etc/ld.so.preload').read_bytes()
need(sha(preload)=='c9e8d08ca797596f66cf389983cc0a630f2a9332c41922635eaadad24154268a','preload pin')
libraries = []
for name,pin in library_pins.items():
    path=Path('/usr/lib/arm-linux-gnueabihf')/name; s=path.lstat()
    need(path.resolve(strict=True)==path and stat.S_ISREG(s.st_mode) and s.st_uid==0 and
         stat.S_IMODE(s.st_mode) in (0o644,0o755) and sha(path.read_bytes())==pin,'library pin: '+name)
    libraries.append(rt.FileSpec(str(path),s.st_size,pin,0,stat.S_IMODE(s.st_mode)))

native = work/'driver_reimplementation/native'
sources = ('print_first_page_main','print_first_page_admission','print_first_page_authority',
           'print_first_page_transaction','print_first_page_handoff','print_first_page_inputs','print_usb_journal','print_usb_linux')
exe = work/'first-page-supervised'
command = ['/usr/bin/cc','-std=c11','-D_POSIX_C_SOURCE=200809L','-O1','-Wall','-Wextra','-Werror',
           '-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-I'+str(native),'-I/usr/include/libusb-1.0',
           *(str(native/(n+'.c')) for n in sources),'-Wl,-z,now','-lusb-1.0','-o',str(exe)]
compiled = subprocess.run(command,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                          env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'})
(work/'compile.stdout').write_bytes(compiled.stdout); (work/'compile.stderr').write_bytes(compiled.stderr)
need(compiled.returncode==0 and compiled.stdout==compiled.stderr==b'','production child compilation')
exe.chmod(0o500); image=exe.read_bytes(); image_pin=sha(image); rt.elf_segments(image)
symbols=subprocess.check_output(['/usr/bin/nm','-g',str(exe)],text=True,stdin=subprocess.DEVNULL)
dynamic=subprocess.check_output(['/usr/bin/readelf','-dW',str(exe)],text=True,stdin=subprocess.DEVNULL)
(work/'symbols.txt').write_text(symbols); (work/'dynamic.txt').write_text(dynamic)
defined={m[2] for m in re.finditer(r'^[0-9a-f]+\s+([A-Z])\s+(\S+)$',symbols,re.M) if m[1]=='T'}
imports={m[1] for m in re.finditer(r'^\s+U\s+(libusb_\w+)(?:@\S+)?$',symbols,re.M)}
need({'main','pfp_first_page_transaction','pfp_require_first_page_admission','pfa_authorize','pu_send_checked'}<=defined and
     imports==USB and not re.search(r'\b(?:pu_fake|pu_test_|PU_OFFLINE_TEST)',symbols),'real strong linkage')
need(not re.search(r'\((?:RPATH|RUNPATH|TEXTREL|AUDIT|DEPAUDIT)\)',dynamic),'dynamic modifier')
print(json.dumps(dict(stage='compiled-real-supervised-child',image_sha256=image_pin,bytes=len(image),
                      usb_imports=len(imports),strong_admission_defined=True)),flush=True)

bundle_source = work/'analysis/reimplementation/print-usb/first-paper/20261115-042641/candidate/bundle'
manifest=(bundle_source/'manifest.json').read_bytes(); job=(bundle_source/'offline-only.job').read_bytes()
fixed=page.VerifiedJob(manifest,job,page.MANIFEST,page.JOB,2807)
registry=work/'test-registry'; bundle=work/'test-bundle'
registry.mkdir(mode=0o700); bundle.mkdir(mode=0o700)
root=os.open(registry,os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC)
bundle_fd=os.open(bundle,os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC)
session=secrets.token_bytes(32)
# A deliberately non-device address and a test-only approval ID. These inputs
# cannot obtain the root-issued authority required by the real child.
prepared=page._bind(fixed,root,page.NativeTarget(1,23,(1,3),'000000000QHDAGR6PR1a',100,1000),
                    hashlib.sha256(b'NOT APPROVAL: real child READY and EOF only').digest())
for name,data in (('plan.bin',prepared.capsule),('manifest.json',manifest),('offline-only.job',job)):
    with (bundle/name).open('xb') as stream: stream.write(data)
    (bundle/name).chmod(0o400)
identity=os.fstat(root)


def recheck():
    now=os.fstat(root)
    need(os.path.samestat(identity,now) and os.path.samestat(now,registry.lstat()) and
         now.st_uid==1000 and stat.S_IMODE(now.st_mode)==0o700,'private registry changed')


ready_read=ready_write=decision_read=decision_write=None
child=None
result={}
try:
    with page._reserved(prepared,recheck) as check:
        ready_read,ready_write=os.pipe(); decision_read,decision_write=os.pipe()
        with (work/'child.stdout').open('xb') as stdout,(work/'child.stderr').open('xb') as stderr:
            check()
            child=subprocess.Popen([str(exe),'--first-page-supervised',str(root),str(bundle_fd),
                                    str(ready_write),str(decision_read),session.hex()],
                                   pass_fds=(root,bundle_fd,ready_write,decision_read),close_fds=True,
                                   stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,
                                   env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'})
            try:
                os.close(ready_write); ready_write=None
                os.close(decision_read); decision_read=None
                pieces=[]; length=0
                for _ in range(wire.PACKET.size+1):
                    block=os.read(ready_read,wire.PACKET.size+1-length)
                    if not block: break
                    pieces.append(block); length+=len(block)
                    need(length<=wire.PACKET.size,'extra READY bytes')
                ready=b''.join(pieces)
                expected=wire.ready_packet(child_pid=child.pid,parent_pid=os.getpid(),registry_dev=identity.st_dev,
                                           registry_ino=identity.st_ino,capsule=prepared.capsule,session=session)
                need(ready==expected,'actual READY binding')
                os.close(ready_read); ready_read=None
                check()
                specs=(rt.FileSpec(str(exe),len(image),image_pin,1000,0o500),*libraries)
                result['runtime']=rt.observe_child_text(child,specs,executable=str(exe))
                check()
                result['ready_sha256']=sha(ready)
                result['ready_bytes']=len(ready)
                result['decision_bytes_written']=0
            finally:
                # EOF is a denial. No request is ever constructed or sent here.
                ends=(decision_write,ready_write,decision_read,ready_read)
                decision_write=ready_write=decision_read=ready_read=None
                cleanup_errors=[]
                try:
                    for fd in ends:
                        if fd is not None:
                            try: os.close(fd)
                            except BaseException as exc: cleanup_errors.append(type(exc).__name__)
                finally:
                    result['child_wait']=child.wait()
                need(not cleanup_errors,'pipe cleanup uncertain: '+repr(cleanup_errors))
        output=(work/'child.stdout').read_bytes(); errors=(work/'child.stderr').read_bytes()
        result['child_report']=json.loads(output)
        need(result['child_wait']==2 and errors==b'' and
             result['child_report']['stage']=='admission' and result['child_report']['transport_called'] is False and
             result['child_report']['journal_created']==0 and result['child_report']['bulk_calls']==0,'child refusal result')
        need(sorted(p.name for p in registry.iterdir())==['parent.once'],'unexpected registry changes')
    other=page._bind(fixed,root,page.NativeTarget(1,23,(1,3),'000000000QHDAGR6PR1a',100,1000),hashlib.sha256(b'other ID').digest())
    try:
        with page._reserved(other,recheck): raise ValueError('same root incorrectly released')
    except FileExistsError:
        result['same_root_other_id_refused_before_spawn']=True
    need(exe.read_bytes()==image and Path('/etc/ld.so.preload').read_bytes()==preload,'image/preload changed')
    result.update(stage='complete',image_sha256=image_pin,production_child_executions=1,usb_attempted=False,
                  paper_verified=False,authority_issued=False,services_modified=False)
    (work/'results.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,sort_keys=True),flush=True)
finally:
    os.close(bundle_fd); os.close(root)
