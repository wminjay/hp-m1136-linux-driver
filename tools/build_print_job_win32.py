"""Build the allocation/IO-free print core and synthetic fixture Windows client."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]
NATIVE=('print_job.c','print_job.h','print_job_tables.h')
TEST=('test_print_job_cases.c','test_print_job_cases.h','test_print_job_windows.c')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('output','clang','dlltool','linker'):
        parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--arch',choices=('x86','x64'),required=True)
    parser.add_argument('--linker-library-path')
    args=parser.parse_args()
    if any(not p.is_absolute() for p in (args.clang,args.dlltool,args.linker)):
        raise ValueError('Absolute tool paths required')
    work=args.output.resolve();work.mkdir(parents=False,exist_ok=False)
    sources={n:ROOT/'driver_reimplementation/native'/n for n in NATIVE}
    sources.update({n:ROOT/n for n in TEST})
    for n,p in sources.items():(work/n).write_bytes(p.read_bytes())
    commands=[]
    def run(label,argv,link=False):
        env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
        if link and args.linker_library_path:env['DYLD_LIBRARY_PATH']=args.linker_library_path
        argv=list(map(str,argv));p=subprocess.run(argv,cwd=work,env=env,capture_output=True,stdin=subprocess.DEVNULL,timeout=90)
        (work/(label+'.stdout')).write_bytes(p.stdout);(work/(label+'.stderr')).write_bytes(p.stderr)
        commands.append(dict(label=label,argv=argv,exit=p.returncode));(work/'commands.json').write_text(json.dumps(commands,indent=2)+'\n')
        if p.returncode:raise RuntimeError((label,p.stderr.decode(errors='replace')))
    x86=args.arch=='x86'
    flags=[args.clang,'--target='+('i686' if x86 else 'x86_64')+'-pc-windows-msvc','-std=c11','-Wall','-Wextra','-Werror','-O2',
        '-ffreestanding','-fno-builtin','-fno-ident','-fno-stack-protector',*(['-mno-sse','-mno-sse2'] if x86 else ['-fasynchronous-unwind-tables']),'-c']
    for name in ('print_job','test_print_job_cases','test_print_job_windows'):
        run('compile-'+name,flags+[name+'.c','-o',name+'.obj'])
    names=('GetModuleFileNameW@12','LoadLibraryExW@12','GetProcAddress@8','FreeLibrary@4','ExitProcess@4','GetStdHandle@4',
           'GetProcessHeap@0','HeapAlloc@12','HeapFree@12','CreateFileW@28','ReadFile@20','WriteFile@20','CloseHandle@4')
    (work/'kernel32.def').write_text('LIBRARY KERNEL32.dll\nEXPORTS\n'+''.join('    '+(n if x86 else n.split('@')[0])+'\n' for n in names))
    run('imports',[args.dlltool,'-m','i386' if x86 else 'i386:x86-64',*(['-k'] if x86 else []),'-d','kernel32.def','-l','kernel32.lib'])
    # lld applies the x86 cdecl underscore itself for undecorated exports.
    (work/'core.def').write_text('LIBRARY m1136_print_job\nEXPORTS\n'+''.join('    '+n+'\n' for n in ('pj_workspace','pj_jbig_encode','pj_build_job')))
    options=['/nodefaultlib','/machine:'+args.arch,'/dynamicbase','/nxcompat','/Brepro','/opt:ref','/opt:icf',
             *(['/safeseh'] if x86 else ['/highentropyva'])]
    run('link-core',[args.linker,*options,'/dll','/noentry','/subsystem:windows,6.00','/def:core.def',
        '/out:m1136_print_job.dll','/implib:core.lib','/map:core.map','print_job.obj'],True)
    run('link-client',[args.linker,*options,'/subsystem:console,6.00','/entry:print_job_test_main',
        '/out:m1136_print_job_test.exe','/map:client.map','test_print_job_cases.obj','test_print_job_windows.obj','kernel32.lib'],True)
    result=dict(result='cross-built-not-executed',arch=args.arch,pe_executions=0,
        artifacts={n:dict(bytes=(work/n).stat().st_size,sha256=hashlib.sha256((work/n).read_bytes()).hexdigest())
                   for n in ('m1136_print_job.dll','m1136_print_job_test.exe')},
        sources={n:hashlib.sha256((work/n).read_bytes()).hexdigest() for n in sources},
        printer_IO=False,spooler_IO=False,driver_DDI=False)
    (work/'build-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))


if __name__=='__main__':main()
