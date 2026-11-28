"""Build a native original-GC codec probe, never a system or printer install."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('output','clang','dlltool','linker'):p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--linker-library-path');a=p.parse_args();work=a.output.resolve();work.mkdir(exist_ok=False)
    sources={n:ROOT/'driver_reimplementation/native'/n for n in ('print_job.c','print_job.h','print_job_tables.h','print_jbig_internal.h','print_jbig_abi.h','print_sha256.h')}
    sources['test_print_jbig_original_windows.c']=ROOT/'test_print_jbig_original_windows.c'
    sources['print_jbig_reference_call_x64.s']=ROOT/'tools/print_jbig_reference_call_x64.s'
    for n,s in sources.items():(work/n).write_bytes(s.read_bytes())
    records=[]
    def run(label,cmd,link=False):
        env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
        if link and a.linker_library_path:env['DYLD_LIBRARY_PATH']=a.linker_library_path
        cmd=list(map(str,cmd));r=subprocess.run(cmd,cwd=work,env=env,capture_output=True,timeout=90)
        (work/(label+'.stdout')).write_bytes(r.stdout);(work/(label+'.stderr')).write_bytes(r.stderr)
        records.append(dict(label=label,argv=cmd,exit=r.returncode));(work/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
        if r.returncode:raise RuntimeError((label,r.stderr.decode(errors='replace')))
    for n in ('print_job','test_print_jbig_original_windows'):
        run('compile-'+n,[a.clang,'--target=x86_64-pc-windows-msvc','-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding','-fno-builtin','-fno-ident','-fno-stack-protector','-fasynchronous-unwind-tables','-c',n+'.c','-o',n+'.obj'])
    run('compile-caller',[a.clang,'--target=x86_64-pc-windows-msvc','-c','print_jbig_reference_call_x64.s','-o','reference_call.obj'])
    names=('GetModuleFileNameW','LoadLibraryExW','GetProcAddress','FreeLibrary','ExitProcess','GetStdHandle','WriteFile','GetLastError','GetModuleHandleW','GetEnvironmentVariableW','HeapValidate')
    (work/'kernel32.def').write_text('LIBRARY KERNEL32.dll\nEXPORTS\n'+''.join('    '+n+'\n' for n in names))
    run('imports',[a.dlltool,'-m','i386:x86-64','-d','kernel32.def','-l','kernel32.lib'])
    run('link',[a.linker,'/nodefaultlib','/machine:x64','/subsystem:console,6.00','/dynamicbase','/nxcompat','/highentropyva','/Brepro','/opt:ref','/opt:icf','/entry:print_jbig_original_main','/out:m1136_original_jbig_test.exe','print_job.obj','test_print_jbig_original_windows.obj','reference_call.obj','kernel32.lib'],True)
    name='m1136_original_jbig_test.exe';data=(work/name).read_bytes()
    result=dict(result='cross-built-not-executed',artifacts={name:dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())},
        sources={n:hashlib.sha256(s.read_bytes()).hexdigest() for n,s in sources.items()},original_binary_included=False,printer_API_calls=0)
    (work/'build-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))


if __name__=='__main__':main()
