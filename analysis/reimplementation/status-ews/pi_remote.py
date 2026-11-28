"""Execute native ARM C models; the real libusb-bound library is never executed."""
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
records=[];started=time.monotonic();binaries={}
def run(label,argv):
    limit=300 if label.startswith('compile-') else 45
    child=subprocess.Popen(list(map(str,argv)),cwd='/',env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,stderr=subprocess.PIPE,close_fds=True,start_new_session=True)
    timed_out=False
    try:out,err=child.communicate(timeout=limit)
    except subprocess.TimeoutExpired:
        timed_out=True
        try:os.killpg(child.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        out,err=child.communicate()
    for suffix,b in (('stdout',out),('stderr',err)):(work/(label+'.'+suffix)).write_bytes(b)
    records.append(dict(label=label,wait=child.returncode,stdout_sha256=hashlib.sha256(out).hexdigest(),timeout_seconds=limit,timed_out=timed_out))
    (work/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
    assert not timed_out and not child.returncode and not err,(label,child.returncode,err)
    return out
native=work/'driver_reimplementation/native'
flags=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-O2','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-DLM_TEST_API','-pthread','-ffp-contract=off','-I'+str(native)]
groups=(('EWS',('status_ews.c',),'test_status_ews.c',EWS_CASES,'status EWS passed'),
    ('Linux',('status_ews.c','status_ews_linux.c'),'test_status_ews_linux.c',LINUX_CASES,'status EWS Linux passed; synthetic DU only'),
    ('controller',('status_controller.c',),'test_status_controller.c',CONTROLLER_CASES,'status controller passed'),
    ('services',('status_ews.c','status_controller.c','status_controller_win32.c'),'test_status_controller_win32.c',SERVICES_CASES,'status Windows services passed; synthetic APIs only'),
    ('GUI',('status_ews.c','status_controller.c','status_controller_win32.c','status_gui_win32.c'),'test_status_gui_win32.c',GUI_CASES,'status native GUI passed; synthetic callbacks only'),
    ('application',('status_ews.c','status_runtime.c','status_controller.c','status_controller_win32.c','status_gui_win32.c','status_application_win32.c'),'test_status_application_win32.c',APP_CASES,'status application passed; synthetic runtime and GUI boundary only'))
prior=Path(PRIOR['directory']);assert prior.parent==parent and prior.name=='status-ews-20261127-045810-f3ff23'
assert len(PRIOR['pins'])==41
for n,pin in PRIOR['pins'].items():assert pin==PINS[n]==hashlib.sha256((prior/n).read_bytes()).hexdigest()
prior_records=json.loads((prior/'commands.json').read_text());prior_labels=[]
for label,sources,fixture,cases,suffix in groups:
    prior_labels.append('compile-'+label);prior_labels.extend(label+'-'+str(i)+'-'+case for i,case in enumerate(cases))
prior_labels.append('original-request-oracles')
assert [c['label'] for c in prior_records]==prior_labels and len(prior_records)==180
for c in prior_records:
    assert c['wait']==0 and not c['timed_out']
    assert not (prior/(c['label']+'.stderr')).read_bytes()
    assert hashlib.sha256((prior/(c['label']+'.stdout')).read_bytes()).hexdigest()==c['stdout_sha256']
for label,sources,fixture,cases,suffix in groups:
    for i,case in enumerate(cases):assert (prior/(label+'-'+str(i)+'-'+case+'.stdout')).read_bytes()==(case+' '+suffix+'\n').encode()
prior_verified=dict(directory=str(prior),commands=180,model_scenarios=173,source_files=41,commands_sha256=hashlib.sha256((prior/'commands.json').read_bytes()).hexdigest())
for label,sources,fixture,cases,suffix in groups:
    binary=work/(label+'-fixture')
    run('compile-'+label,flags+[native/n for n in sources]+[work/fixture,'-latomic','-o',binary])
    for i,case in enumerate(cases):assert run(label+'-'+str(i)+'-'+case,[binary,case])==(case+' '+suffix+'\n').encode()
    b=binary.read_bytes();assert b[:5]==b'\x7fELF\x01' and int.from_bytes(b[18:20],'little')==40
    binaries[label]=dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest(),ELF_bits=32,machine='ARM',executed=True)
run('original-request-oracles',[work/'EWS-fixture','request-files',work/'serial-request.bin',work/'cancel-request.bin'])
for operation in ('serial','cancel'):
    assert (work/(operation+'-request.bin')).read_bytes()==(work/('analysis/focused/fixtures/status-ews-'+operation+'-request.bin')).read_bytes()
sys.path.insert(0,str(work))
from driver_reimplementation.management_protocol import http_reply
captured=(work/CAPTURED).read_bytes();decoded=http_reply(captured);assert decoded['status']==200
body=decoded['body'];tree=ET.fromstring(body)
serial=tree.find('.//{http://www.hp.com/schemas/imaging/con/ledm/consumableconfigdyn/2007/11/19}ConsumableInfo/{http://www.hp.com/schemas/imaging/con/dictionaries/1.0/}SerialNumber').text
expected=max(-2147483648,min(2147483647,int(serial)))&0xffffffff
for step in (1,7,512,4096):
    got=json.loads(run('captured-'+str(step),[work/'EWS-fixture','file',work/CAPTURED,str(step)]))
    assert got==dict(result=1,status=200,body_bytes=len(body),serial_ok=1,present=1,value=expected)
library=work/'libstatus_ews_linux.so'
run('compile-real-Linux-EWS',flags+['-shared','-fPIC','-I/usr/include/libusb-1.0',native/'status_ews.c',native/'status_ews_linux.c',native/'device_usb_linux.c','-Wl,-z,defs','-lusb-1.0','-latomic','-o',library])
b=library.read_bytes();assert b[:5]==b'\x7fELF\x01' and int.from_bytes(b[18:20],'little')==40
binaries['real_Linux_EWS']=dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest(),ELF_bits=32,machine='ARM',executed=False)
assert all(hashlib.sha256((work/n).read_bytes()).hexdigest()==pin for n,pin in PINS.items())
print(json.dumps(dict(result='ARMv6-EWS-and-current-status-models-passed',directory=str(work),source_pins=PINS,binaries=binaries,commands=records,
    scenarios={label:len(cases) for label,sources,fixture,cases,suffix in groups},captured_reply_checks=4,captured_reply_sha256=hashlib.sha256(captured).hexdigest(),
    seconds=time.monotonic()-started,prior_partial_results_verified=prior_verified,pointer_bytes=4,OS_and_runtime_boundary='synthetic',real_Linux_EWS_library='compiled-linked-not-executed',
    root_invocations=0,usb_opened=False,services_modified=False,queue_modified=False,pe_executions=0,physical_printing=False,driver_complete=False),sort_keys=True),flush=True)
