"""Ordinary-user ARMv6 message decoder and synthetic WinAPI/pthread client tests."""
import base64,hashlib,json,os,signal,stat,struct,subprocess,sys,time
from pathlib import Path
assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
assert sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and os.getcwd()=='/'
parent=Path('/home/jamie/m1136-driver-builds');info=parent.lstat()
assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid,stat.S_IMODE(info.st_mode))==(1000,1000,0o700)
work=parent/RUN_NAME;work.mkdir(mode=0o700)
for name,encoded in FILES.items():
    blob=base64.b64decode(encoded,validate=True);assert hashlib.sha256(blob).hexdigest()==PINS[name]
    path=work/name;path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with path.open('xb') as stream:stream.write(blob)
    path.chmod(0o400)
records=[];started=time.monotonic();binaries={}
def run(label,argv):
    limit=300 if label.startswith('compile-') else 45
    child=subprocess.Popen(list(map(str,argv)),cwd='/',env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},
        stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,close_fds=True,start_new_session=True)
    timed_out=False
    try:out,err=child.communicate(timeout=limit)
    except subprocess.TimeoutExpired:
        timed_out=True
        try:os.killpg(child.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        out,err=child.communicate()
    for suffix,blob in (('stdout',out),('stderr',err)):(work/(label+'.'+suffix)).write_bytes(blob)
    records.append(dict(label=label,wait=child.returncode,stdout_sha256=hashlib.sha256(out).hexdigest(),timeout_seconds=limit,timed_out=timed_out))
    (work/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
    assert not timed_out and not child.returncode and not err,(label,child.returncode,err)
    return out
native=work/'driver_reimplementation/native'
flags=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-O2','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard',
       '-DLM_TEST_API','-pthread','-ffp-contract=off','-I'+str(native)]
for label,sources,fixture,cases in (
    ('message',('status_message.c',),'test_status_message.c',MESSAGE_CASES),
    ('client',('status_message.c','status_message_win32.c'),'test_status_message_win32.c',CLIENT_CASES),
    ('core',('status_message.c','status_runtime.c'),'test_status_runtime.c',CORE_CASES),
    ('owner',('status_message.c','status_message_win32.c','status_runtime.c','status_runtime_win32.c'),'test_status_runtime_win32.c',OWNER_CASES)):
    binary=work/(label+'-fixture')
    run('compile-'+label,flags+[native/n for n in sources]+[work/fixture,'-latomic','-o',binary])
    # Repeat real concurrent operations and retained unknown completions, rather
    # than treating repeated observation of one SSH process as a new test run.
    extra=('two-consumers','wake-race','stop-wake-race','lease-budget')*19 if label=='owner' else ()
    for i,case in enumerate((*cases,*extra)):
        suffix={'message':'status message passed; byte model only','client':'status pipe client passed; synthetic Win32 and real pthreads only','core':'status runtime core passed','owner':'status runtime owner passed; pthread WinAPI model only'}[label]
        assert run(label+'-'+str(i)+'-'+case,[binary,case])==(case+' '+suffix+'\n').encode()
    blob=binary.read_bytes();assert blob[:5]==b'\x7fELF\x01' and int.from_bytes(blob[18:20],'little')==40
    binaries[label]=dict(bytes=len(blob),sha256=hashlib.sha256(blob).hexdigest(),ELF_bits=32,machine='ARM')
assert all(hashlib.sha256((work/n).read_bytes()).hexdigest()==h for n,h in PINS.items())
print(json.dumps(dict(result='ARMv6-status-runtime-and-pipe-models-passed',directory=str(work),source_pins=PINS,
    binaries=binaries,commands=records,core_scenarios=len(CORE_CASES),message_scenarios=len(MESSAGE_CASES),client_scenarios=len(CLIENT_CASES),owner_scenarios=len(OWNER_CASES),additional_owner_runs=76,
    seconds=time.monotonic()-started,pointer_bytes=4,real_pthreads=True,root_invocations=0,usb_opened=False,
    services_modified=False,queue_modified=False,named_pipe_APIs='synthetic',pe_executions=0,physical_printing=False,driver_complete=False),sort_keys=True),flush=True)
