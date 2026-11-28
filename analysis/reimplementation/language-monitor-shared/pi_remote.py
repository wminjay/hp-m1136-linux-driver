"""Ordinary-user native IPC ownership and framing model; no hardware or network API."""
import base64,hashlib,json,os,signal,stat,struct,subprocess,sys,time
from pathlib import Path
assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
assert sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and os.getcwd()=='/'
parent=Path('/home/jamie/m1136-driver-builds');info=parent.lstat()
assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid,stat.S_IMODE(info.st_mode))==(1000,1000,0o700)
work=parent/RUN_NAME;work.mkdir(mode=0o700)
for name,encoded in FILES.items():
    data=base64.b64decode(encoded,validate=True);assert hashlib.sha256(data).hexdigest()==PINS[name]
    path=work/name;path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with path.open('xb') as stream:stream.write(data)
    path.chmod(0o400)
records=[];started=time.monotonic()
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
    (work/(label+'.stdout')).write_bytes(out);(work/(label+'.stderr')).write_bytes(err)
    records.append(dict(label=label,wait=child.returncode,stdout_sha256=hashlib.sha256(out).hexdigest(),
                        timeout_seconds=limit,timed_out=timed_out))
    (work/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
    assert not timed_out and child.returncode==0 and not err,(label,child.returncode,err)
    return out
native=work/'driver_reimplementation/native'
flags=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-O2','-march=armv6',
       '-marm','-mfpu=vfp','-mfloat-abi=hard','-DLM_TEST_API','-pthread','-ffp-contract=off','-I'+str(native)]
for label,source,fixture,cases,repeat in (
    ('queue-stop',WORKER_COMPILE,'test_language_monitor_queue_stop.c',('race',),'race'),
    ('shared',SHARED_COMPILE,'test_language_monitor_shared.c',SHARED_CASES,'stress'),
    ('factory',COMPILE,'test_language_monitor_factory.c',CASES,'deferred'),
    ('ipc',IPC_COMPILE,'test_language_monitor_ipc.c',IPC_CASES,'concurrent'),
    ('system',SYSTEM_COMPILE,'test_language_monitor_system.c',SYSTEM_CASES,None),
    ('workers',WORKER_COMPILE,'test_language_monitor_workers.c',WORKER_CASES,'stress')):
    binary=work/(label+'-fixture')
    run('compile-'+label,flags+[native/n for n in source]+[work/fixture,'-latomic','-o',binary])
    for i,case in enumerate((*cases,*([repeat]*19 if repeat else []))):
        suffix='factory passed; synthetic spooler only' if label=='factory' else 'IPC passed; pthread pipe model only' if label=='ipc' else 'system passed; synthetic Win32 only' if label=='system' else 'shared passed; pthread mapping model only' if label=='shared' else 'queue stop passed; controlled pthread interleaving only' if label=='queue-stop' else 'workers passed; pthread Win32 model only'
        assert run(label+'-'+str(i)+'-'+case,[binary,case])==(case+' language monitor '+suffix+'\n').encode()
    blob=binary.read_bytes();assert blob[:5]==b'\x7fELF\x01' and int.from_bytes(blob[18:20],'little')==40
result=dict(result='ARMv6-native-shared-factory-system-IPC-worker-models-passed',directory=str(work),source_pins=PINS,
            commands=records,factory_scenarios=len(CASES),additional_factory_deferred_runs=19,ipc_scenarios=len(IPC_CASES),additional_IPC_concurrency_runs=19,
            system_scenarios=len(SYSTEM_CASES),worker_scenarios=len(WORKER_CASES),shared_scenarios=len(SHARED_CASES),queue_stop_scenarios=1,additional_queue_stop_runs=19,additional_shared_stress_runs=19,additional_worker_race_runs=19,
            seconds=time.monotonic()-started,pointer_bytes=4,real_pthreads=True,
            root_invocations=0,usb_opened=False,services_modified=False,queue_modified=False,
            named_pipe_APIs='synthetic',pe_executions=0,physical_printing=False,driver_complete=False)
print(json.dumps(result,sort_keys=True),flush=True)
