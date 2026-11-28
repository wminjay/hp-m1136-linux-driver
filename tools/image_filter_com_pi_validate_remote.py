"""Ordinary-user synthetic COM and fake-GDI fixture execution."""
import base64,hashlib,json,os,stat,struct,subprocess,sys
from pathlib import Path
assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
assert sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and os.getcwd()=='/'
parent=Path('/home/jamie/m1136-driver-builds');info=parent.lstat();assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid,stat.S_IMODE(info.st_mode))==(1000,1000,0o700)
work=parent/RUN_NAME;work.mkdir(mode=0o700)
for name,encoded in FILES.items():
    data=base64.b64decode(encoded,validate=True);assert hashlib.sha256(data).hexdigest()==PINS[name]
    path=work/name;path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with path.open('xb') as stream:stream.write(data)
    path.chmod(0o400)
records=[]
def run(label,argv):
    r=subprocess.run(list(map(str,argv)),cwd='/',env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},stdin=subprocess.DEVNULL,capture_output=True,close_fds=True,timeout=90)
    (work/(label+'.stdout')).write_bytes(r.stdout);(work/(label+'.stderr')).write_bytes(r.stderr)
    records.append(dict(label=label,wait=r.returncode,stdout_sha256=hashlib.sha256(r.stdout).hexdigest()));(work/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
    assert not r.returncode and not r.stderr
    return r.stdout
native=work/'driver_reimplementation/native';binary=work/'fixture';integration=work/'integration'
flags=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-DIMF_TEST_API','-I'+str(native)]
run('compile-com',flags+[native/'image_filter_com.c',work/'test_image_filter_com.c','-o',binary])
run('compile-integration',flags+[native/n for n in ('image_filter.c','image_filter_win32.c','image_filter_com.c')]+[work/'test_image_filter_integration.c','-lm','-o',integration])
for case in (*CASES,'engine'):
    assert case.replace('-','').isalnum()
    assert run('test-'+case,[integration if case=='engine' else binary,case])==(case+' image filter COM passed; synthetic services only\n').encode()
executables={}
for p in (binary,integration):
    blob=p.read_bytes();assert blob[:5]==b'\x7fELF\x01' and int.from_bytes(blob[18:20],'little')==40
    executables[p.name]=dict(bytes=len(blob),sha256=hashlib.sha256(blob).hexdigest())
print(json.dumps(dict(result='ARMv6-image-filter-COM-fixtures-passed',directory=str(work),source_pins=PINS,commands=records,
      scenarios=len(CASES),COM_to_core_integration=1,pointer_bytes=4,executables=executables,synthetic_GDI=True,
      root_invocations=0,usb_opened=False,services_modified=False,pe_executions=0,physical_image_processed=False,
      default_Windows_services=False,RAW_conversion=False,driver_complete=False),sort_keys=True),flush=True)
