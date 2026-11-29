"""Build the independent receiving DLL and synthetic document bridge client."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]
NATIVE=('print_zimf.c','print_zimf.h','print_zimf_memory.c','print_document.c','print_ddi.h','print_ddi_internal.h','print_sha256.h')
TEST=('test_print_zimf_cases.c','test_print_zimf_cases.h','test_print_zimf_windows.c')
EXPORTS=('pz_create','pz_destroy','pz_write','pz_finish','pz_abort','pz_status','pz_vector','pz_tag_next','pz_tag_find','pz_tag_uint','pz_tag_int','pz_raster24')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('output','clang','dlltool','linker'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--arch',choices=('x86','x64'),required=True);p.add_argument('--linker-library-path');a=p.parse_args();out=a.output.resolve();out.mkdir(exist_ok=False)
    sources={n:ROOT/'driver_reimplementation/native'/n for n in NATIVE};sources.update({n:ROOT/n for n in TEST})
    for n,path in sources.items():(out/n).write_bytes(path.read_bytes())
    commands=[]
    def run(label,argv,link=False):
        env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
        if link and a.linker_library_path:env['DYLD_LIBRARY_PATH']=a.linker_library_path
        argv=list(map(str,argv));r=subprocess.run(argv,cwd=out,env=env,capture_output=True,timeout=90)
        (out/(label+'.stdout')).write_bytes(r.stdout);(out/(label+'.stderr')).write_bytes(r.stderr);commands.append(dict(label=label,argv=argv,exit=r.returncode))
        (out/'commands.json').write_text(json.dumps(commands,indent=2)+'\n');assert not r.returncode,(label,r.stderr.decode(errors='replace'))
    x86=a.arch=='x86';flags=[a.clang,'--target='+('i686' if x86 else 'x86_64')+'-pc-windows-msvc','-std=c11','-O2','-Wall','-Wextra','-Werror','-ffreestanding','-fno-builtin','-fno-ident','-fno-stack-protector',*(['-mno-sse','-mno-sse2'] if x86 else ['-fasynchronous-unwind-tables']),'-c']
    for n in ('print_zimf','print_zimf_memory','print_document','test_print_zimf_cases','test_print_zimf_windows'):run('compile-'+n,flags+[n+'.c','-o',n+'.obj'])
    names={'GetModuleFileNameW':12,'LoadLibraryExW':12,'GetProcAddress':8,'FreeLibrary':4,'ExitProcess':4,'GetStdHandle':4,'GetProcessHeap':0,'HeapAlloc':12,'HeapFree':12,'CreateFileW':28,'ReadFile':20,'WriteFile':20,'CloseHandle':4}
    (out/'kernel32.def').write_text('LIBRARY KERNEL32.dll\nEXPORTS\n'+''.join('    '+n+('@'+str(stack) if x86 else '')+'\n' for n,stack in names.items()))
    run('imports',[a.dlltool,'-m','i386' if x86 else 'i386:x86-64',*(['-k'] if x86 else []),'-d','kernel32.def','-l','kernel32.lib'])
    (out/'core.def').write_text('LIBRARY m1136_zimf_receiver\nEXPORTS\n'+''.join('    '+n+'\n' for n in EXPORTS))
    options=['/nodefaultlib','/machine:'+a.arch,'/dynamicbase','/nxcompat','/Brepro','/opt:ref','/opt:icf',*(['/safeseh'] if x86 else ['/highentropyva'])]
    run('link-core',[a.linker,*options,'/dll','/noentry','/subsystem:windows,6.00','/def:core.def','/out:m1136_zimf_receiver.dll','/implib:core.lib','/map:core.map','print_zimf.obj','print_zimf_memory.obj'],True)
    run('link-client',[a.linker,*options,'/subsystem:console,6.00','/entry:print_zimf_test_main','/out:m1136_zimf_test.exe','/map:client.map','print_document.obj','test_print_zimf_cases.obj','test_print_zimf_windows.obj','kernel32.lib'],True)
    result=dict(result='cross-built-not-executed',arch=a.arch,sources={n:hashlib.sha256(p.read_bytes()).hexdigest() for n,p in sources.items()},
        artifacts={n:dict(bytes=(out/n).stat().st_size,sha256=hashlib.sha256((out/n).read_bytes()).hexdigest()) for n in ('m1136_zimf_receiver.dll','m1136_zimf_test.exe')},original_binary_included=False,renderer=False,spooler_jobs=False,original_Imf_ABI=False,independent_receiver=True)
    (out/'build-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))


if __name__=='__main__':main()
