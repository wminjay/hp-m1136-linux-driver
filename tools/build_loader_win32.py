"""Cross-build the three-entry-point x86 lifecycle DLL without executing PE.

Uses explicit tool paths and a caller-supplied linker-only dylib search path.
Never installs software, changes default tool links, loads vendor DLLs or runs
Windows code. Output must be a fresh directory, including for failed builds.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

from tools.generate_loader_native import ROOT,generate

SOURCES=('loader_core.h','loader_core.c','loader_tables.inc','loader_win32.c','loader_win32.def','loader_kernel32.def')


def build(output,clang,dlltool,linker,linker_library_path=None):
    if any(not Path(tool).is_absolute() for tool in (clang,dlltool,linker)):raise ValueError('Absolute tool paths required')
    source=ROOT/'driver_reimplementation/native'
    if (source/'loader_tables.inc').read_bytes()!=generate():raise ValueError('Stale native interface table')
    output=Path(output).absolute();output.mkdir(mode=0o700,parents=False,exist_ok=False)
    for name in SOURCES:(output/name).write_bytes((source/name).read_bytes())
    base_env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'};commands=[]
    def command(label,args,*,link=False):
        args=list(map(str,args))
        env=dict(base_env)
        if link and linker_library_path:env['DYLD_LIBRARY_PATH']=linker_library_path
        r=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
            cwd=output,close_fds=True,env=env,timeout=90)
        (output/(label+'.stdout')).write_bytes(r.stdout);(output/(label+'.stderr')).write_bytes(r.stderr)
        row=dict(label=label,args=args,returncode=r.returncode);commands.append(row)
        (output/'commands.json').write_text(json.dumps(commands,indent=2)+'\n')
        if r.returncode:raise RuntimeError(label+' failed: '+r.stderr.decode('ascii','replace')[:1000])
        return r.stdout
    versions={name:command(name+'-version',[tool,'--version'],link=name=='linker').decode('ascii','replace')
              for name,tool in (('compiler',clang),('linker',linker))}
    flags=[str(clang),'--target=i686-pc-windows-msvc','-std=c11','-Wall','-Wextra','-Werror','-O2',
           '-ffreestanding','-fno-builtin','-fno-stack-protector','-fno-ident','-c']
    for stem in ('loader_core','loader_win32'):
        command('compile-'+stem,flags+[stem+'.c','-o',stem+'.obj'])
    command('kernel32-import',[str(dlltool),'-m','i386','-k','-d','loader_kernel32.def','-l','kernel32.lib'])
    command('link',[str(linker),'/dll','/noentry','/nodefaultlib','/machine:x86','/subsystem:windows,5.01',
        '/osversion:5.1','/safeseh','/dynamicbase','/nxcompat','/opt:ref','/opt:icf','/Brepro',
        '/def:loader_win32.def','/out:m1136_loader_compat.dll','/implib:m1136_loader_compat.lib',
        'loader_core.obj','loader_win32.obj','kernel32.lib'],link=True)
    binary=(output/'m1136_loader_compat.dll').read_bytes()
    result=dict(result='cross-built-not-executed',target='windows-x86-three-lifecycle-exports',
        dll_bytes=len(binary),dll_sha256=hashlib.sha256(binary).hexdigest(),commands=commands,versions=versions,
        sources={n:hashlib.sha256((output/n).read_bytes()).hexdigest() for n in SOURCES},
        tool_paths=dict(compiler=str(clang),dlltool=str(dlltool),linker=str(linker)),pe_executions=0)
    (output/'build-result.json').write_text(json.dumps(result,indent=2)+'\n');return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('output','clang','dlltool','linker'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--linker-library-path');args=p.parse_args()
    result=build(args.output,args.clang,args.dlltool,args.linker,args.linker_library_path)
    print(json.dumps({k:result[k] for k in ('result','target','dll_bytes','dll_sha256','pe_executions')},indent=2))


if __name__=='__main__':main()
