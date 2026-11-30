"""Build x86/x64 existing-port capture DLL/probe; never execute/install a PE."""
import argparse,hashlib,json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SOURCES=('scanner_acquire.h','scanner_acquire.c','scanner_usb_win32.h','scanner_usb_win32.c','scanner_win32_api.h','scanner_capture_port_win32.h','scanner_capture_port_win32.c','scanner_kernel32.def','scanner_setupapi.def','scanner_advapi32.def')
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('output','clang','dlltool','linker'):p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--arch',choices=('x86','x64'),required=True);p.add_argument('--linker-library-path');a=p.parse_args()
    assert all(x.is_absolute() for x in (a.clang,a.dlltool,a.linker))
    work=a.output.absolute();work.mkdir(mode=0o700,parents=False,exist_ok=False);records=[]
    for n in SOURCES:(work/n).write_bytes((ROOT/'driver_reimplementation/native'/n).read_bytes())
    (work/'test_scanner_port_windows.c').write_bytes((ROOT/'test_scanner_port_windows.c').read_bytes())
    def run(label,args,link=False):
        argv=list(map(str,args));env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
        if link and a.linker_library_path:env['DYLD_LIBRARY_PATH']=a.linker_library_path
        r=subprocess.run(argv,cwd=work,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=90)
        (work/(label+'.stdout')).write_bytes(r.stdout);(work/(label+'.stderr')).write_bytes(r.stderr)
        records.append(dict(label=label,argv=argv,wait=r.returncode));(work/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
        assert r.returncode==0,r.stderr.decode()
    x86=a.arch=='x86';target='i686-pc-windows-msvc' if x86 else 'x86_64-pc-windows-msvc';machine='i386' if x86 else 'i386:x86-64'
    # Freestanding disables unwind tables; Windows x64 non-leaf code needs them.
    flags=[a.clang,'--target='+target,'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding',
           *([] if x86 else ['-fasynchronous-unwind-tables']),
           '-fno-builtin','-fno-stack-protector','-fno-ident','-c']
    stems=('scanner_acquire','scanner_usb_win32','scanner_capture_port_win32')
    for s in stems:run('compile-'+s,flags+[s+'.c','-o',s+'.obj'])
    for lib in ('kernel32','setupapi','advapi32','client_kernel32'):
        if lib=='client_kernel32':names=['LoadLibraryW@4','GetProcAddress@8','FreeLibrary@4','ExitProcess@4']
        else:
            names=[s.strip() for s in (work/('scanner_'+lib+'.def')).read_text().splitlines() if '@' in s]
            if lib=='kernel32':names+=['GetTickCount@0']
        if not x86:names=[s.split('@')[0] for s in names]
        (work/(lib+'.def')).write_text('LIBRARY '+('KERNEL32' if lib=='client_kernel32' else lib.upper())+'.dll\nEXPORTS\n'+''.join('    '+s+'\n' for s in names))
        run('imports-'+lib,[a.dlltool,'-m',machine,*(['-k'] if x86 else []),'-d',lib+'.def','-l',lib+'.lib'])
    (work/'capture.def').write_text('LIBRARY m1136_scanner_port_partial\nEXPORTS\n    cp_acquire @1\n    cp_release @2\n')
    link=['/nodefaultlib','/machine:'+a.arch,'/subsystem:windows,6.00','/dynamicbase','/nxcompat','/Brepro',*(['/safeseh'] if x86 else ['/highentropyva'])]
    run('link-dll',[a.linker,*link,'/dll','/noentry','/opt:ref','/opt:icf','/def:capture.def','/out:m1136_scanner_port_partial.dll','/implib:m1136_scanner_port_partial.lib',*[s+'.obj' for s in stems],'kernel32.lib','setupapi.lib','advapi32.lib'],True)
    run('compile-probe',flags+['test_scanner_port_windows.c','-o','probe.obj'])
    run('link-probe',[a.linker,*link,'/subsystem:console,6.00','/entry:scanner_port_probe','/out:test-scanner-port.exe','probe.obj','client_kernel32.lib'],True)
    artifacts={n:dict(bytes=(work/n).stat().st_size,sha256=hashlib.sha256((work/n).read_bytes()).hexdigest()) for n in ('m1136_scanner_port_partial.dll','test-scanner-port.exe')}
    result=dict(result='existing-port-capture-cross-built-not-executed',arch=a.arch,artifacts=artifacts,commands=records,sources={n:hashlib.sha256((work/n).read_bytes()).hexdigest() for n in (*SOURCES,'test_scanner_port_windows.c')},existing_port_capture=True,wia_stream_connected=False,pe_executions=0,physical_scan_executed=False,driver_complete=False)
    (work/'build-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('sources','commands')}))
if __name__=='__main__':main()
