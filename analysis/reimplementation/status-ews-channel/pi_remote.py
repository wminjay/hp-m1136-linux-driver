"""One compilation per source; native ARM model execution, no device I/O."""
import base64,hashlib,json,os,signal,stat,struct,subprocess,sys,time,xml.etree.ElementTree as ET
from pathlib import Path
assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
assert sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and os.getcwd()=='/'
parent=Path('/home/jamie/m1136-driver-builds');info=parent.lstat()
assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid,stat.S_IMODE(info.st_mode))==(1000,1000,0o700)
work=parent/RUN_NAME;work.mkdir(mode=0o700)
for n,encoded in FILES.items():
    b=base64.b64decode(encoded,validate=True);assert hashlib.sha256(b).hexdigest()==PINS[n]
    p=work/n;p.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    with p.open('xb') as f:f.write(b)
    p.chmod(0o400)
records=[];started=time.monotonic();binaries={};objects={}
def run(label,argv):
    limit=300 if label.startswith(('compile-','link-')) else 45
    argv=list(map(str,argv))
    child=subprocess.Popen(argv,cwd='/',env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,stderr=subprocess.PIPE,close_fds=True,start_new_session=True)
    timed_out=False
    try:out,err=child.communicate(timeout=limit)
    except subprocess.TimeoutExpired:
        timed_out=True
        try:os.killpg(child.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        out,err=child.communicate()
    for suffix,b in (('stdout',out),('stderr',err)):(work/(label+'.'+suffix)).write_bytes(b)
    records.append(dict(label=label,argv=argv,wait=child.returncode,stdout_sha256=hashlib.sha256(out).hexdigest(),timeout_seconds=limit,timed_out=timed_out))
    (work/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
    assert not timed_out and not child.returncode and not err,(label,child.returncode,err)
    return out
native=work/'driver_reimplementation/native'
flags=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-O2','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard',
    '-fPIC','-DLM_TEST_API','-pthread','-ffp-contract=off','-I'+str(native)]
common=('status_ews','status_ews_linux','status_controller','status_controller_win32','status_ews_win32','status_gui_win32','status_runtime','status_application_win32')
for name in common:
    out=work/(name+'.o');run('compile-'+name,flags+['-c',native/(name+'.c'),'-o',out]);objects[name]=out
core=('status_ews','status_controller','status_controller_win32','status_ews_win32')
groups=(('EWS',('status_ews',),'test_status_ews','status EWS passed'),
    ('Linux',('status_ews','status_ews_linux'),'test_status_ews_linux','status EWS Linux passed; synthetic DU only'),
    ('controller',('status_controller',),'test_status_controller','status controller passed'),
    ('services',core,'test_status_controller_win32','status Windows services passed; synthetic APIs only'),
    ('GUI',(*core,'status_gui_win32'),'test_status_gui_win32','status native GUI passed; synthetic callbacks only'),
    ('application',(*core,'status_gui_win32','status_runtime','status_application_win32'),'test_status_application_win32','status application passed; synthetic runtime and GUI boundary only'),
    ('native',core,'test_status_ews_win32','status EWS native Windows passed; synthetic APIs only'))
for label,sources,fixture,suffix in groups:
    obj=work/(fixture+'.o');binary=work/(label+'-fixture')
    run('compile-fixture-'+label,flags+['-c',work/(fixture+'.c'),'-o',obj])
    run('link-fixture-'+label,['/usr/bin/gcc','-pthread',*(objects[n] for n in sources),obj,'-latomic','-o',binary])
    for i,case in enumerate(CASES[label]):assert run(label+'-'+str(i)+'-'+case,[binary,case])==(case+' '+suffix+'\n').encode()
    b=binary.read_bytes();assert b[:5]==b'\x7fELF\x01' and int.from_bytes(b[18:20],'little')==40
    binaries[label]=dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest(),ELF_bits=32,machine='ARM',executed=True)
run('original-request-oracles',[work/'EWS-fixture','request-files',work/'serial-request.bin',work/'cancel-request.bin'])
for operation in ('serial','cancel'):
    assert (work/(operation+'-request.bin')).read_bytes()==(work/('analysis/focused/fixtures/status-ews-'+operation+'-request.bin')).read_bytes()
sys.path.insert(0,str(work))
from driver_reimplementation.management_protocol import http_reply
captured=(work/'analysis/focused/fixtures/captured-consumables-http.bin').read_bytes();body=http_reply(captured)['body'];tree=ET.fromstring(body)
serial=tree.find('.//{http://www.hp.com/schemas/imaging/con/ledm/consumableconfigdyn/2007/11/19}ConsumableInfo/{http://www.hp.com/schemas/imaging/con/dictionaries/1.0/}SerialNumber').text
expected=max(-2147483648,min(2147483647,int(serial)))&0xffffffff
for step in (1,7,512,4096):
    got=json.loads(run('captured-'+str(step),[work/'EWS-fixture','file',work/'analysis/focused/fixtures/captured-consumables-http.bin',str(step)]))
    assert got==dict(result=1,status=200,body_bytes=len(body),serial_ok=1,present=1,value=expected)
du=work/'device_usb_linux.o';run('compile-real-du',flags+['-I/usr/include/libusb-1.0','-c',native/'device_usb_linux.c','-o',du])
library=work/'libstatus_ews_linux.so'
run('link-real-Linux-EWS',['/usr/bin/gcc','-shared',objects['status_ews'],objects['status_ews_linux'],du,'-Wl,-z,defs','-lusb-1.0','-latomic','-o',library])
b=library.read_bytes();assert b[:5]==b'\x7fELF\x01' and int.from_bytes(b[18:20],'little')==40
binaries['real_Linux_EWS']=dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest(),ELF_bits=32,machine='ARM',executed=False)
assert all(hashlib.sha256((work/n).read_bytes()).hexdigest()==pin for n,pin in PINS.items())
print(json.dumps(dict(result='ARMv6-default-Windows-EWS-models-passed',directory=str(work),source_pins=PINS,binaries=binaries,commands=records,
    scenarios={n:len(v) for n,v in CASES.items()},captured_reply_checks=4,original_request_oracles=2,
    seconds=time.monotonic()-started,pointer_bytes=4,OS_and_runtime_boundary='synthetic',real_Linux_EWS_library='compiled-linked-not-executed',
    root_invocations=0,usb_opened=False,services_modified=False,queue_modified=False,pe_executions=0,physical_printing=False,driver_complete=False),sort_keys=True),flush=True)
