"""Build partial PDEV DDI and a synthetic/real-GDI-resource Windows client."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]
NATIVE=('print_ddi.c','print_ddi.h','print_ddi_internal.h','print_ddi_win32.c','print_document.c')
TEST=('test_print_ddi_cases.c','test_print_ddi_cases.h','test_print_ddi_windows.c')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('output','clang','dlltool','linker'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--arch',choices=('x86','x64'),required=True);p.add_argument('--linker-library-path')
    p.add_argument('--independent-imf',action='store_true');a=p.parse_args()
    out=a.output.resolve();out.mkdir(exist_ok=False);sources={n:ROOT/'driver_reimplementation/native'/n for n in NATIVE};sources.update({n:ROOT/n for n in TEST})
    for n,s in sources.items():(out/n).write_bytes(s.read_bytes())
    commands=[]
    def run(label,argv,link=False):
        env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
        if link and a.linker_library_path:env['DYLD_LIBRARY_PATH']=a.linker_library_path
        argv=list(map(str,argv));r=subprocess.run(argv,cwd=out,env=env,capture_output=True,timeout=90)
        (out/(label+'.stdout')).write_bytes(r.stdout);(out/(label+'.stderr')).write_bytes(r.stderr);commands.append(dict(label=label,argv=argv,exit=r.returncode))
        (out/'commands.json').write_text(json.dumps(commands,indent=2)+'\n');assert not r.returncode,(label,r.stderr.decode(errors='replace'))
    x86=a.arch=='x86';flags=[a.clang,'--target='+('i686' if x86 else 'x86_64')+'-pc-windows-msvc','-std=c11','-O2','-Wall','-Wextra','-Werror','-ffreestanding','-fno-builtin','-fno-ident','-fno-stack-protector',*(['-mno-sse','-mno-sse2'] if x86 else ['-fasynchronous-unwind-tables']),'-c']
    for name in ('print_ddi','print_document','print_ddi_win32','test_print_ddi_cases','test_print_ddi_windows'):
        defines = ['-DPD_INDEPENDENT_IMF'] if a.independent_imf and name == 'print_ddi_win32' else []
        run('compile-'+name,flags+defines+[name+'.c','-o',name+'.obj'])
    libraries={
        'kernel32':('KERNEL32.dll',{'GetProcessHeap':0,'HeapAlloc':12,'HeapFree':12,'ExitProcess':4,'GetStdHandle':4,'WriteFile':20,'ReadFile':20,'CreateFileW':28,'GetFileSizeEx':8,'CloseHandle':4,'GetModuleFileNameW':12,'LoadLibraryExW':12,'GetProcAddress':8,'FreeLibrary':4,'GetLastError':0,'SetLastError':4}),
        'gdi32':('GDI32.dll',{'EngCreatePalette':24,'EngDeletePalette':4,'EngCreateBitmap':24,'EngAssociateSurface':12,'EngDeleteSurface':4,'EngCheckAbort':4}),
        'winspool':('WINSPOOL.DRV',{'GetPrinterDataA':24}),
        'gc':('HPM1210GC.dll',{'WritePrinter':16})}
    if a.independent_imf:
        libraries['winspool'][1].update({'GetPrinterW':20,'WritePrinter':16})
        del libraries['gc']
    for label,(dll,names) in libraries.items():
        (out/(label+'.def')).write_text('LIBRARY '+dll+'\nEXPORTS\n'+''.join('    '+n+('@'+str(stack) if x86 else '')+'\n' for n,stack in names.items()))
        run('imports-'+label,[a.dlltool,'-m','i386' if x86 else 'i386:x86-64',*(['-k'] if x86 else []),'-d',label+'.def','-l',label+'.lib'])
    (out/'core.def').write_text('LIBRARY m1136_print_device\nEXPORTS\n'+''.join('    '+n+('=_'+n+'@'+str(stack) if x86 else '')+' @'+str(ordinal)+'\n' for n,stack,ordinal in (('DrvDisableDriver',0,6),('DrvEnableDriver',12,7),('DrvQueryDriverInfo',16,8))))
    options=['/nodefaultlib','/machine:'+a.arch,'/dynamicbase','/nxcompat','/Brepro','/opt:ref','/opt:icf',*(['/safeseh'] if x86 else ['/highentropyva'])]
    run('link-core',[a.linker,*options,'/dll','/noentry','/subsystem:windows,6.00','/def:core.def','/out:m1136_print_device.dll','/implib:core.lib','/map:core.map','print_ddi.obj','print_document.obj','print_ddi_win32.obj','kernel32.lib','gdi32.lib','winspool.lib',*(['gc.lib'] if not a.independent_imf else [])],True)
    run('link-client',[a.linker,*options,'/subsystem:console,6.00','/entry:print_ddi_test_main','/out:m1136_print_ddi_test.exe','/map:client.map','print_ddi.obj','print_document.obj','test_print_ddi_cases.obj','test_print_ddi_windows.obj','kernel32.lib'],True)
    result=dict(result='cross-built-not-executed',arch=a.arch,artifacts={n:dict(bytes=(out/n).stat().st_size,sha256=hashlib.sha256((out/n).read_bytes()).hexdigest()) for n in ('m1136_print_device.dll','m1136_print_ddi_test.exe')},sources={n:hashlib.sha256(s.read_bytes()).hexdigest() for n,s in sources.items()},DDI_entries=10,full_print_DDI=False,spooler_jobs=False,original_binary_included=False,downstream_original_GC_required=not a.independent_imf)
    (out/'build-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))


if __name__=='__main__':main()
