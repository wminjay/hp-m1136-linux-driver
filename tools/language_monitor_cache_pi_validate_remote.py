"""Ordinary-user PJL reply/reader, system, stream/base fixtures and independent oracles."""
import base64,hashlib,json,os,signal,stat,struct,subprocess,sys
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
    limit=240 if label=='compile-cache' else 90
    child=subprocess.Popen(list(map(str,argv)),cwd='/',env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,close_fds=True,start_new_session=True)
    timed_out=False
    try:out,err=child.communicate(timeout=limit)
    except subprocess.TimeoutExpired:
        timed_out=True
        try:os.killpg(child.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        out,err=child.communicate()
    r=subprocess.CompletedProcess(child.args,child.returncode,out,err)
    (work/(label+'.stdout')).write_bytes(r.stdout);(work/(label+'.stderr')).write_bytes(r.stderr)
    records.append(dict(label=label,wait=r.returncode,stdout_sha256=hashlib.sha256(r.stdout).hexdigest(),timeout_seconds=limit,timed_out=timed_out));(work/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
    assert not timed_out and not r.returncode and not r.stderr
    return r.stdout
native=work/'driver_reimplementation/native';binary=work/'fixture'
flags=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-O2','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-DLM_TEST_API','-I'+str(native)]
cache_binary=work/'cache-fixture'
run('compile-cache',flags+['-pthread','-ffp-contract=off']+[native/n for n in ('language_monitor_base.c','language_monitor_win32.c','language_monitor_pjl.c','language_monitor_stream.c','language_monitor_stream_win32.c','language_monitor_end.c','language_monitor_system.c','language_monitor_reply.c','language_monitor_reader.c','language_monitor_workers.c','language_monitor_cache.c','language_monitor_cache_win32.c')]+[work/'test_language_monitor_cache.c','-latomic','-o',cache_binary])
for case in CACHE_CASES:
    assert case.replace('-','').isalnum()
    assert run('cache-'+case,[cache_binary,case])==(case+' language monitor cache passed; synthetic files only\n').encode()
assert run('cache-oracles',[cache_binary,'oracles',work/'cache-vectors.bin'])==b'1458 independent cache vectors passed\n'
worker_binary=work/'worker-fixture'
run('compile-workers',flags+['-pthread','-ffp-contract=off']+[native/n for n in ('language_monitor_base.c','language_monitor_win32.c','language_monitor_pjl.c','language_monitor_stream.c','language_monitor_stream_win32.c','language_monitor_end.c','language_monitor_system.c','language_monitor_reply.c','language_monitor_reader.c','language_monitor_workers.c')]+[work/'test_language_monitor_workers.c','-latomic','-o',worker_binary])
for index,case in enumerate((*WORKER_CASES,*(['stress']*19))):
    assert case.replace('-','').isalnum()
    assert run('workers-'+str(index)+'-'+case,[worker_binary,case])==(case+' language monitor workers passed; pthread Win32 model only\n').encode()
run('compile-stream',flags+[native/n for n in ('language_monitor_base.c','language_monitor_win32.c','language_monitor_pjl.c','language_monitor_stream.c','language_monitor_stream_win32.c')]+[work/'test_language_monitor_stream.c','-o',binary])
for case in CASES:
    assert case.replace('-','').isalnum()
    assert run('stream-'+case,[binary,case])==(case+' language monitor stream passed; synthetic APIs only\n').encode()
assert run('prefix-vectors',[binary,'vectors',work/'vectors.bin'])==b'1600 independent PJL vectors passed\n'
base=work/'base-fixture'
run('compile-base',flags+[native/'language_monitor_base.c',native/'language_monitor_win32.c',work/'test_language_monitor.c','-o',base])
for case in BASE_CASES:
    assert case.replace('-','').isalnum()
    assert run('base-'+case,[base,case])==(case+' language monitor base passed; synthetic port/spooler only\n').encode()
end_binary=work/'end-fixture'
run('compile-end',flags+[native/n for n in ('language_monitor_base.c','language_monitor_win32.c','language_monitor_pjl.c','language_monitor_stream.c','language_monitor_stream_win32.c','language_monitor_end.c')]+[work/'test_language_monitor_end.c','-o',end_binary])
for case in END_CASES:
    assert case.replace('-','').isalnum()
    assert run('end-'+case,[end_binary,case])==(case+' language monitor EndDoc passed; synthetic services only\n').encode()
assert run('end-vectors',[end_binary,'vectors',work/'end-vectors.bin'])==b'1600 independent EOJ vectors passed\n'
system_binary=work/'system-fixture'
run('compile-system',flags+[native/n for n in ('language_monitor_base.c','language_monitor_win32.c','language_monitor_pjl.c','language_monitor_stream.c','language_monitor_stream_win32.c','language_monitor_end.c','language_monitor_system.c')]+[work/'test_language_monitor_system.c','-latomic','-o',system_binary])
for case in SYSTEM_CASES:
    assert case.replace('-','').isalnum()
    assert run('system-'+case,[system_binary,case])==(case+' language monitor system passed; synthetic Win32 only\n').encode()
reply_binary=work/'reply-fixture'
run('compile-reply',flags+['-ffp-contract=off',native/'language_monitor_reply.c',native/'language_monitor_reader.c',work/'test_language_monitor_reply.c','-o',reply_binary])
for case in REPLY_CASES:
    assert case.replace('-','').isalnum()
    assert run('reply-'+case,[reply_binary,case])==(case+' language monitor reply passed; synthetic effects only\n').encode()
assert run('reply-oracles',[reply_binary,'oracles'])==REPLY_ORACLE_OUTPUT
blob=binary.read_bytes();assert blob[:5]==b'\x7fELF\x01' and int.from_bytes(blob[18:20],'little')==40
print(json.dumps(dict(result='ARMv6-language-monitor-cache-native-workers-reply-reader-system-end-stream-base-fixtures-passed',directory=str(work),source_pins=PINS,commands=records,
      cache_scenarios=len(CACHE_CASES),cache_oracles=1458,worker_scenarios=len(WORKER_CASES),worker_race_repeats=19,real_pthreads=True,reply_scenarios=len(REPLY_CASES),reply_status_oracles=196608,reply_duplex_oracles=16105,system_scenarios=len(SYSTEM_CASES),arm_atomic_library="libatomic",end_scenarios=len(END_CASES),EOJ_vectors=1600,stream_scenarios=len(CASES),base_scenarios=len(BASE_CASES),PJL_vectors=1600,pointer_bytes=4,executable=dict(bytes=len(blob),sha256=hashlib.sha256(blob).hexdigest()),synthetic_port_spooler=True,
      root_invocations=0,usb_opened=False,services_modified=False,queue_modified=False,pe_executions=0,physical_printing=False,
      original_monitor_exports=False,PJL_startup=True,upper_EndDoc_core=True,upper_factory=False,status_workers=False,native_system_policy=True,reply_dispatch=True,portable_reader_loop=True,native_reader=True,native_completion_queue=True,native_IPC_broker=False,cache_storage_owner=True,cache_formats=[1,2,3],default_lifecycle_services=False,driver_complete=False),sort_keys=True),flush=True)
