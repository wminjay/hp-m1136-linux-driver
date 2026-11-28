"""Cross-build the independent binary64 math component; never run or install."""
from pathlib import Path
import argparse,hashlib,json,subprocess
ROOT=Path(__file__).resolve().parents[1]
SOURCES=('print_math.h','print_math.c','print_math_power.c')
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('output','clang','dlltool','linker'):p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--arch',choices=('x86','x64'),required=True);p.add_argument('--linker-library-path');a=p.parse_args()
    assert all(q.is_absolute() for q in (a.clang,a.dlltool,a.linker));work=a.output.absolute();work.mkdir(mode=0o700,parents=False,exist_ok=False)
    for n in SOURCES:(work/n).write_bytes((ROOT/'driver_reimplementation/native'/n).read_bytes())
    (work/'test_print_math_windows.c').write_bytes((ROOT/'test_print_math_windows.c').read_bytes());commands=[]
    def run(label,args,link=False):
        args=list(map(str,args));env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
        if link and a.linker_library_path:env['DYLD_LIBRARY_PATH']=a.linker_library_path
        r=subprocess.run(args,cwd=work,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=90)
        for stream in ('stdout','stderr'):(work/(label+'.'+stream)).write_bytes(getattr(r,stream))
        commands.append(dict(label=label,argv=args,wait=r.returncode));(work/'commands.json').write_text(json.dumps(commands,indent=2)+'\n')
        if r.returncode:raise RuntimeError(label+': '+r.stderr.decode(errors='replace')[:2000])
    x86=a.arch=='x86';target='i686-pc-windows-msvc' if x86 else 'x86_64-pc-windows-msvc'
    flags=[a.clang,'--target='+target,'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding','-ffp-contract=off','-fno-builtin','-fno-ident','-fno-stack-protector','-mno-incremental-linker-compatible',*([] if x86 else ['-fasynchronous-unwind-tables']),'-c']
    for n in ('print_math','print_math_power'):run('compile-'+n,flags+[n+'.c','-o',n+'.obj'])
    (work/'math.def').write_text('LIBRARY m1136_print_math_partial\nEXPORTS\n'+''.join('    '+n+'='+('_'+n+'@'+str(stack) if x86 else n)+' @'+str(i)+'\n' for i,(n,stack) in enumerate((('npm_power',20),('npm_gamma',12)),1)))
    link=['/nodefaultlib','/machine:'+a.arch,'/subsystem:windows,6.00','/dynamicbase','/nxcompat','/Brepro',*(['/safeseh'] if x86 else ['/highentropyva'])]
    run('link-dll',[a.linker,*link,'/dll','/noentry','/opt:ref','/opt:icf','/def:math.def','/out:m1136_print_math_partial.dll','/implib:m1136_print_math_partial.lib','print_math.obj','print_math_power.obj'],True)
    names=('LoadLibraryW@4','GetProcAddress@8','FreeLibrary@4','ExitProcess@4','GetStdHandle@4','WriteFile@20')
    if not x86:names=tuple(n.split('@')[0] for n in names)
    (work/'kernel32.def').write_text('LIBRARY KERNEL32.dll\nEXPORTS\n'+''.join('    '+n+'\n' for n in names));run('imports',[a.dlltool,'-m','i386' if x86 else 'i386:x86-64',*(['-k'] if x86 else []),'-d','kernel32.def','-l','kernel32.lib'])
    run('compile-probe',flags+['test_print_math_windows.c','-o','probe.obj']);run('link-probe',[a.linker,*link,'/subsystem:console,6.00','/entry:math_probe_main','/out:test-print-math.exe','probe.obj','kernel32.lib'],True)
    artifacts={}
    for n in ('m1136_print_math_partial.dll','test-print-math.exe'):
        raw=(work/n).read_bytes();artifacts[n]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
    result=dict(result='partial-print-math-cross-built-not-executed',arch=a.arch,artifacts=artifacts,sources={n:hashlib.sha256((work/n).read_bytes()).hexdigest() for n in (*SOURCES,'test_print_math_windows.c')},commands=commands,numerical_kernel='adapted Netlib fdlibm, no host libm/HP runtime',minimum_x86_CPU='SSE2; not the original x87 fallback',original_CIpow_ABI=False,original_FPU_environment=False,Windows_executions=0,driver_complete=False)
    (work/'build-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('commands','sources')}))
if __name__=='__main__':main()
