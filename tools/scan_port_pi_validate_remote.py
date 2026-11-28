"""Fixed synthetic tests; FILES/PINS/RUN_NAME supplied by local parent."""
import base64,hashlib,json,os,stat,struct,subprocess,sys
from pathlib import Path
assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
assert sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and os.getcwd()=='/'
parent=Path('/home/jamie/m1136-driver-builds');m=parent.lstat();assert stat.S_ISDIR(m.st_mode) and (m.st_uid,m.st_gid,stat.S_IMODE(m.st_mode))==(1000,1000,0o700)
work=parent/RUN_NAME;work.mkdir(mode=0o700)
for n,b in FILES.items():
    data=base64.b64decode(b,validate=True);assert hashlib.sha256(data).hexdigest()==PINS[n]
    p=work/n;p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with p.open('xb') as f:f.write(data)
    p.chmod(0o400)
native=work/'driver_reimplementation/native';records=[]
def run(label,args,expected=None):
    r=subprocess.run(list(map(str,args)),cwd='/',env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},stdin=subprocess.DEVNULL,capture_output=True,timeout=180)
    (work/(label+'.stdout')).write_bytes(r.stdout);(work/(label+'.stderr')).write_bytes(r.stderr)
    records.append(dict(label=label,wait=r.returncode,stdout_sha256=hashlib.sha256(r.stdout).hexdigest()));(work/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
    assert r.returncode==0 and not r.stderr
    if expected is not None:assert r.stdout==expected
flags=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-O2','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-DSW_TEST_API','-I'+str(native)]
run('compile-transport',flags+[native/'scanner_usb_win32.c',work/'test_scanner_borrow_win32.c','-o',work/'transport'])
run('transport',[work/'transport'],b'16 Win32 scanner groups passed; synthetic API only\n3 borrowed scanner transport groups passed; synthetic API only\n')
run('compile-capture',flags+[native/'scanner_usb_win32.c',native/'scanner_acquire.c',native/'scanner_capture_port_win32.c',work/'test_scanner_capture_port.c','-o',work/'capture'])
cases=('gray','rgb','large-read','invalid','short-get','short-set','missing-row','pending','abort','trailing','pixel-budget','wrong-width','cancel-before','cancel-get','cancel-set','cancel-start','callback-error','late-cancel','late-error','reset-before-write','repeat',*[f'alloc-{i}' for i in range(1,6)],*[f'free-{i}' for i in range(1,6)])
for case in cases:run('capture-'+case,[work/'capture',case],(case+' existing-port capture passed; synthetic API only\n').encode())
binaries={}
for n in ('transport','capture'):
    b=(work/n).read_bytes();assert b[:5]==b'\x7fELF\x01' and int.from_bytes(b[18:20],'little')==40
    binaries[n]=dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
print(json.dumps(dict(result='armv6-existing-port-capture-fixtures-passed',directory=str(work),transport_groups=16,borrow_groups=3,capture_scenarios=len(cases),commands=records,source_pins=PINS,binaries=binaries,pointer_bytes=4,root_invocations=0,usb_opened=False,services_modified=False,pe_executions=0,physical_scan_executed=False,driver_complete=False),sort_keys=True),flush=True)
