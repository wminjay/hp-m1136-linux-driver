"""Build the partial status application runtime DLL and isolated Windows pipe probe; never run or register."""
import argparse,hashlib,json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SOURCES=('language_monitor_base.h','language_monitor_win32.h','language_monitor_stream.h',
         'language_monitor_stream_win32.h','language_monitor_end.h','language_monitor_system.h',
         'language_monitor_reply.h','language_monitor_workers.h','language_monitor_ipc.h',
         'status_message.h','status_message.c','status_message_win32.h','status_message_win32.c','status_runtime.h','status_runtime.c','status_runtime_win32.h','status_runtime_win32.c')
EXPORTS=(('NSMHeader','nsm_header',20),('NSMRequestHeader','nsm_request_header',12),
         ('NSMInitialize','nsm_initialize',24),('NSMFeed','nsm_feed',16),('NSMFinish','nsm_finish',4),
         ('NSMClientOpen','nsm_client_open',8),('NSMClientNext','nsm_client_next',4),
         ('NSMClientRequest','nsm_client_request',12),('NSMClientStop','nsm_client_stop',4),
         ('NSMClientSettle','nsm_client_settle',12),('NSMClientClose','nsm_client_close',4))
EXPORTS=(*EXPORTS,('NSAParseTokens','nsa_parse_tokens',12),('NSAParseLine','nsa_parse_line',12),
         ('NSAOption','nsa_option',12),('NSAMessageSize','nsa_message_size',8),('NSAMessageClone','nsa_message_clone',16),
         ('NSARuntimeOpen','nsa_runtime_open',12),('NSARuntimeTake','nsa_runtime_take',8),
         ('NSARuntimeRelease','nsa_runtime_release',8),('NSARuntimeRequest','nsa_runtime_request',12),
         ('NSARuntimeStop','nsa_runtime_stop',4),('NSARuntimeJoin','nsa_runtime_join',8),('NSARuntimeClose','nsa_runtime_close',4))
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('output','clang','dlltool','linker'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--arch',choices=('x86','x64'),required=True);p.add_argument('--linker-library-path');a=p.parse_args()
    if any(not q.is_absolute() for q in (a.clang,a.dlltool,a.linker)):raise ValueError('Absolute tool paths required')
    work=a.output.absolute();work.mkdir(mode=0o700,parents=False,exist_ok=False)
    for name in SOURCES:(work/name).write_bytes((ROOT/'driver_reimplementation/native'/name).read_bytes())
    probe='test_status_runtime_windows.c';(work/probe).write_bytes((ROOT/probe).read_bytes());records=[]
    def run(label,argv,link=False):
        argv=list(map(str,argv));env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
        if link and a.linker_library_path:env['DYLD_LIBRARY_PATH']=a.linker_library_path
        r=subprocess.run(argv,cwd=work,env=env,stdin=subprocess.DEVNULL,capture_output=True,close_fds=True,timeout=90)
        for stream in ('stdout','stderr'):(work/(label+'.'+stream)).write_bytes(getattr(r,stream))
        records.append(dict(label=label,argv=argv,wait=r.returncode));(work/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
        if r.returncode:raise RuntimeError(label+': '+r.stderr.decode(errors='replace')[:3000])
    x86=a.arch=='x86';target='i686-pc-windows-msvc' if x86 else 'x86_64-pc-windows-msvc'
    flags=[a.clang,'--target='+target,'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding',
           *([] if x86 else ['-fasynchronous-unwind-tables']),'-mno-incremental-linker-compatible',
           '-ffp-contract=off','-fno-builtin','-fno-stack-protector','-fno-ident','-c']
    for name in ('status_message','status_message_win32','status_runtime','status_runtime_win32'):run('compile-'+name,flags+[name+'.c','-o',name+'.obj'])
    imports={
      'kernel32':('SetLastError@4','GetLastError@0','WaitNamedPipeW@8','CreateFileW@28','SetNamedPipeHandleState@16',
                  'CreateEventW@16','ResetEvent@4','SetEvent@4','CloseHandle@4','ReadFile@20','WriteFile@20',
                  'WaitForMultipleObjects@16','WaitForSingleObject@8','GetOverlappedResult@16','CancelIo@4',
                  'LocalAlloc@8','LocalFree@4','GetCurrentThreadId@0','GetModuleHandleA@4','GetProcAddress@8','InitializeCriticalSectionAndSpinCount@8','EnterCriticalSection@4','LeaveCriticalSection@4','DeleteCriticalSection@4','CreateThread@24','GetExitCodeThread@8'),
      'probe_kernel32':('LoadLibraryW@4','FreeLibrary@4','GetModuleFileNameW@12','GetCurrentProcessId@0',
                        'ExitProcess@4','GetStdHandle@4','GetProcAddress@8','CreateEventW@16','SetEvent@4',
                        'CloseHandle@4','CreateNamedPipeW@32','ConnectNamedPipe@8','CreateThread@24',
                        'WriteFile@20','ReadFile@20','WaitForSingleObject@8','GetExitCodeThread@8','GetLastError@0')}
    for library,names in imports.items():
        if not x86:names=tuple(n.split('@')[0] for n in names)
        (work/(library+'.def')).write_text('LIBRARY KERNEL32.dll\nEXPORTS\n'+''.join('    '+n+'\n' for n in names))
        run('imports-'+library,[a.dlltool,'-m','i386' if x86 else 'i386:x86-64',*(['-k'] if x86 else []),'-d',library+'.def','-l',library+'.lib'])
    lines=['    '+name+'='+('_'+symbol+'@'+str(stack) if x86 else symbol)+' @'+str(i) for i,(name,symbol,stack) in enumerate(EXPORTS,1)]
    (work/'status.def').write_text('LIBRARY m1136_status_runtime_partial\nEXPORTS\n'+'\n'.join(lines)+'\n')
    link=['/nodefaultlib','/machine:'+a.arch,'/subsystem:windows,6.00','/dynamicbase','/nxcompat','/Brepro',*(['/safeseh'] if x86 else ['/highentropyva'])]
    run('link-dll',[a.linker,*link,'/dll','/noentry','/opt:ref','/opt:icf','/def:status.def','/out:m1136_status_runtime_partial.dll',
                    '/implib:m1136_status_runtime_partial.lib','status_message.obj','status_message_win32.obj','status_runtime.obj','status_runtime_win32.obj','kernel32.lib'],True)
    run('compile-probe',flags+[probe,'-o','probe.obj'])
    run('link-probe',[a.linker,*link,'/subsystem:console,6.00','/entry:nsa_probe_main','/out:test-status-runtime.exe','probe.obj','probe_kernel32.lib'],True)
    artifacts={}
    for name in ('m1136_status_runtime_partial.dll','test-status-runtime.exe'):
        blob=(work/name).read_bytes();artifacts[name]=dict(bytes=len(blob),sha256=hashlib.sha256(blob).hexdigest())
    result=dict(result='partial-status-runtime-cross-built-not-executed',arch=a.arch,artifacts=artifacts,
                sources={n:hashlib.sha256((work/n).read_bytes()).hexdigest() for n in (*SOURCES,probe)},commands=records,
                wire_protocol='ZLMS',provisional_C_ABI=True,original_CPP_ABI=False,GUI=False,launcher=False,
                pe_executions=0,driver_complete=False)
    (work/'build-result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('sources','commands')}))
if __name__=='__main__':main()
