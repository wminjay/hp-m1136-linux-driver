"""Cross-build provisional base, stream and injectable EndDoc APIs; never register or run."""
import argparse,hashlib,json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SOURCES=('language_monitor_base.h','language_monitor_base.c','language_monitor_win32.h','language_monitor_win32.c','language_monitor_stream.h','language_monitor_pjl.c','language_monitor_stream.c','language_monitor_stream_win32.h','language_monitor_stream_win32.c','language_monitor_end.h','language_monitor_end.c')
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('output','clang','dlltool','linker'):p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--arch',choices=('x86','x64'),required=True);p.add_argument('--linker-library-path');a=p.parse_args()
    if any(not q.is_absolute() for q in (a.clang,a.dlltool,a.linker)):raise ValueError('Absolute tool paths required')
    work=a.output.absolute();work.mkdir(mode=0o700,parents=False,exist_ok=False)
    for n in SOURCES:(work/n).write_bytes((ROOT/'driver_reimplementation/native'/n).read_bytes())
    (work/'test_language_monitor_end_windows.c').write_bytes((ROOT/'test_language_monitor_end_windows.c').read_bytes());records=[]
    def run(label,argv,link=False):
        argv=list(map(str,argv));env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
        if link and a.linker_library_path:env['DYLD_LIBRARY_PATH']=a.linker_library_path
        r=subprocess.run(argv,cwd=work,env=env,stdin=subprocess.DEVNULL,capture_output=True,close_fds=True,timeout=90)
        (work/(label+'.stdout')).write_bytes(r.stdout);(work/(label+'.stderr')).write_bytes(r.stderr);records.append(dict(label=label,argv=argv,wait=r.returncode));(work/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
        if r.returncode:raise RuntimeError(label+': '+r.stderr.decode(errors='replace')[:1800])
    x86=a.arch=='x86';target='i686-pc-windows-msvc' if x86 else 'x86_64-pc-windows-msvc';machine='i386' if x86 else 'i386:x86-64'
    flags=[a.clang,'--target='+target,'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding',*([] if x86 else ['-fasynchronous-unwind-tables']),'-mno-incremental-linker-compatible','-fno-builtin','-fno-stack-protector','-fno-ident','-c']
    for n in ('language_monitor_base','language_monitor_win32','language_monitor_pjl','language_monitor_stream','language_monitor_stream_win32','language_monitor_end'):run('compile-'+n,flags+[n+'.c','-o',n+'.obj'])
    imports={'kernel32':('GetModuleHandleA@4','GetProcAddress@8','GetCurrentThreadId@0','SetLastError@4','WideCharToMultiByte@32','GetLastError@0','GetTickCount@0','GetLocalTime@4'),'client_kernel32':('LoadLibraryW@4','GetProcAddress@8','FreeLibrary@4','ExitProcess@4','GetStdHandle@4','WriteFile@20','GetLastError@0')}
    for library,names in imports.items():
        if not x86:names=tuple(n.split('@')[0] for n in names)
        (work/(library+'.def')).write_text('LIBRARY KERNEL32.dll\nEXPORTS\n'+''.join('    '+n+'\n' for n in names));run('imports-'+library,[a.dlltool,'-m',machine,*(['-k'] if x86 else []),'-d',library+'.def','-l',library+'.lib'])
    exports=[('Open','lm_open_win32',16),('Start','lm_start_win32',20),('Write','lm_write_win32',16),('Read','lm_read_win32',16),('End','lm_end_win32',4),('Close','lm_close_win32',4),('Data','lm_data_win32',32),('StreamBegin','lms_begin_win32',20),('StreamWrite','lms_write_win32',16),('StreamRead','lms_read_win32',16),('Prefix','lms_prefix',24),('EndConfigure','lme_initialize',16),('Finish','lme_finish',4),('EOJ','lme_eoj',16)];lines=[]
    for ordinal,(name,symbol,stack) in enumerate(exports,1):lines.append('    M1136LM'+name+'='+('_'+symbol+'@'+str(stack) if x86 else symbol)+' @'+str(ordinal))
    (work/'base.def').write_text('LIBRARY m1136_language_monitor_end_partial\nEXPORTS\n'+'\n'.join(lines)+'\n')
    link=['/nodefaultlib','/machine:'+a.arch,'/subsystem:windows,6.00','/dynamicbase','/nxcompat','/Brepro',*(['/safeseh'] if x86 else ['/highentropyva'])]
    run('link-dll',[a.linker,*link,'/dll','/noentry','/opt:ref','/opt:icf','/def:base.def','/out:m1136_language_monitor_end_partial.dll','/implib:m1136_language_monitor_end_partial.lib','language_monitor_base.obj','language_monitor_win32.obj','language_monitor_pjl.obj','language_monitor_stream.obj','language_monitor_stream_win32.obj','language_monitor_end.obj','kernel32.lib'],True)
    run('compile-client',flags+['test_language_monitor_end_windows.c','-o','client.obj']);run('link-client',[a.linker,*link,'/subsystem:console,6.00','/entry:lm_probe_main','/out:test-language-monitor-end.exe','client.obj','client_kernel32.lib'],True)
    artifacts={}
    for n in ('m1136_language_monitor_end_partial.dll','test-language-monitor-end.exe'):
        b=(work/n).read_bytes();artifacts[n]=dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
    result=dict(result='partial-language-monitor-end-cross-built-not-executed',arch=a.arch,artifacts=artifacts,sources={n:hashlib.sha256((work/n).read_bytes()).hexdigest() for n in (*SOURCES,'test_language_monitor_end_windows.c')},commands=records,original_monitor_exports=False,PJL_startup=True,upper_EndDoc_core=True,upper_factory=False,status_workers=False,default_lifecycle_services=False,system_dependencies=['KERNEL32.dll; dynamically resolved spooler functions'],pe_executions=0,driver_complete=False)
    (work/'build-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('commands','sources')}))
if __name__=='__main__':main()
