"""Cross-build a partial x86/x64 TWAIN DS; no PE execution or installation."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]
SOURCES=('twain_core.h','twain_core.c','twain_scan_settings.h','twain_scan_settings.c', 'twain_dib.h', 'twain_dib.c','twain_file.h','twain_file.c','twain_win32.c','twain_win32.def','twain_kernel32.def','twain_user32.def','twain_palette.h','twain_palette_win32.h','twain_palette_win32.c','twain_palette_gdi32.def')
SOURCES+=('twain_events_win32.h','twain_events_win32.c')
SOURCES+=('scan_edit_order.h',)
SOURCES+=('scan_output_scale.h',)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('output','clang','dlltool','linker'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--arch',choices=('x86','x64'),default='x86')
    p.add_argument('--client',action='store_true',help='Also build an unbound ABI test client; does not execute it')
    p.add_argument('--linker-library-path');a=p.parse_args()
    if any(not tool.is_absolute() for tool in (a.clang,a.dlltool,a.linker)):raise ValueError('Explicit tool paths required')
    work=a.output.absolute();work.mkdir(mode=0o700,parents=False,exist_ok=False)
    for name in SOURCES:(work/name).write_bytes((ROOT/'driver_reimplementation/native'/name).read_bytes())
    commands=[]
    def command(label,args,link=False):
        env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
        if link and a.linker_library_path:env['DYLD_LIBRARY_PATH']=a.linker_library_path
        args=list(map(str,args));r=subprocess.run(args,cwd=work,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,close_fds=True,timeout=90)
        (work/(label+'.stdout')).write_bytes(r.stdout);(work/(label+'.stderr')).write_bytes(r.stderr)
        commands.append(dict(label=label,args=args,returncode=r.returncode));(work/'commands.json').write_text(json.dumps(commands,indent=2)+'\n')
        if r.returncode:raise RuntimeError(label+': '+r.stderr.decode('ascii','replace')[:1500])
    x86=a.arch=='x86'
    target='i686-pc-windows-msvc' if x86 else 'x86_64-pc-windows-msvc'
    machine='i386' if x86 else 'i386:x86-64'
    flags=[a.clang,'--target='+target,'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding',
        *(['-mno-sse','-mno-sse2'] if x86 else ['-fasynchronous-unwind-tables']),
        '-fno-builtin','-fno-stack-protector','-fno-ident','-c']
    for stem in ('twain_core','twain_scan_settings', 'twain_dib','twain_file','twain_win32','twain_palette_win32','twain_events_win32'):command('compile-'+stem,flags+[stem+'.c','-o',stem+'.obj'])
    for stem in ('kernel32','user32','gdi32'):
        definition='twain_palette_gdi32.def' if stem=='gdi32' else 'twain_'+stem+'.def'
        if not x86:
            active='active-'+definition
            (work/active).write_text('\n'.join(line.split('@')[0] for line in (work/definition).read_text().splitlines())+'\n')
            definition=active
        command('import-'+stem,[a.dlltool,'-m',machine,*(['-k'] if x86 else []),'-d',definition,'-l',stem+'.lib'])
    exports='twain_win32.def'
    if not x86:
        exports='active-twain_win32.def'
        (work/exports).write_text((work/'twain_win32.def').read_text().replace('DS_Entry=_DS_Entry@20','DS_Entry'))
    command('link',[a.linker,'/dll','/noentry','/nodefaultlib','/machine:'+a.arch,'/subsystem:windows,'+('5.01' if x86 else '6.00'),
        *(['/safeseh'] if x86 else ['/highentropyva']),'/dynamicbase','/nxcompat','/opt:ref','/opt:icf','/Brepro','/def:'+exports,
        '/out:m1136_twain_partial.ds','/implib:m1136_twain_partial.lib','twain_core.obj','twain_scan_settings.obj','twain_dib.obj','twain_file.obj','twain_win32.obj','twain_palette_win32.obj','twain_events_win32.obj','kernel32.lib','user32.lib','gdi32.lib'],link=True)
    binary=(work/'m1136_twain_partial.ds').read_bytes()
    client=None
    if a.client:
        (work/'test_twain_windows.c').write_bytes((ROOT/'test_twain_windows.c').read_bytes())
        command('compile-client',flags+['test_twain_windows.c','-o','client.obj'])
        functions=('LoadLibraryW@4','GetProcAddress@8','FreeLibrary@4','GlobalLock@4','GlobalUnlock@4','GlobalFree@4',
                   'GetStdHandle@4','WriteFile@20','ExitProcess@4')
        if not x86:functions=tuple(name.split('@')[0] for name in functions)
        (work/'client-kernel.def').write_text('LIBRARY KERNEL32.dll\nEXPORTS\n'+''.join('    '+n+'\n' for n in functions))
        command('import-client',[a.dlltool,'-m',machine,*(['-k'] if x86 else []),'-d','client-kernel.def','-l','client-kernel.lib'])
        client_name='test-twain-'+a.arch+'.exe'
        command('link-client',[a.linker,'/nodefaultlib','/machine:'+a.arch,'/subsystem:console,'+('5.01' if x86 else '6.00'),'/entry:m1136_twain_test_main',
            '/dynamicbase','/nxcompat',*(['/safeseh'] if x86 else ['/highentropyva']),'/Brepro','/out:'+client_name,'client.obj','client-kernel.lib'],link=True)
        data=(work/client_name).read_bytes();client=dict(path=client_name,bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
    source_names=SOURCES+(('test_twain_windows.c',) if a.client else ())
    result=dict(result='partial-twain-'+a.arch+'-cross-built-not-executed',arch=a.arch,bytes=len(binary),sha256=hashlib.sha256(binary).hexdigest(),
        sources={n:hashlib.sha256((work/n).read_bytes()).hexdigest() for n in source_names},commands=commands,
        client=client,physical_scan_backend_connected=False,dsm_notification_connected=True,real_UI_connected=False,pe_executions=0,driver_complete=False)
    (work/'build-result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('sources','commands')},indent=2))


if __name__=='__main__':main()
