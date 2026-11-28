"""Cross-build x86/x64 WIA property helpers and ABI clients; never execute/install."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]
SOURCES=('wia_properties.h','wia_properties.c','wia_services_win32.h','wia_services_win32.c')
IMPORTS={'wiaservc':('wiasGetItemType@8','wiasReadPropGuid@20','wiasReadPropLong@20','wiasCreatePropContext@20','wiasFreePropContext@4',
                   'wiasGetChangedValueLong@20','wiasWritePropLong@12','wiasWriteMultiple@16','wiasSetPropChanged@12','wiasSetValidListLong@20',
                   'wiasUpdateValidFormat@12','wiasUpdateScanRect@16','wiasReadPropStr@20','wiasWritePropStr@12','wiasValidateItemProperties@12'),
         'oleaut32':('SysAllocString@4','SysFreeString@4')}
CLIENT_IMPORTS=('LoadLibraryW@4','GetProcAddress@8','FreeLibrary@4','GetStdHandle@4','WriteFile@20','ExitProcess@4')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('output','clang','dlltool','linker'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--arch',choices=('x86','x64'),required=True)
    parser.add_argument('--linker-library-path');args=parser.parse_args()
    assert all(path.is_absolute() for path in (args.clang,args.dlltool,args.linker))
    work=args.output.absolute();work.mkdir(mode=0o700,parents=False,exist_ok=False)
    for name in SOURCES:(work/name).write_bytes((ROOT/'driver_reimplementation/native'/name).read_bytes())
    (work/'test_wia_windows.c').write_bytes((ROOT/'test_wia_windows.c').read_bytes())
    records=[]

    def command(label,argv,link=False):
        argv=list(map(str,argv));env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
        if link and args.linker_library_path:env['DYLD_LIBRARY_PATH']=args.linker_library_path
        result=subprocess.run(argv,cwd=work,env=env,stdin=subprocess.DEVNULL,capture_output=True,close_fds=True,timeout=90)
        (work/(label+'.stdout')).write_bytes(result.stdout);(work/(label+'.stderr')).write_bytes(result.stderr)
        records.append(dict(label=label,argv=argv,wait=result.returncode));(work/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
        if result.returncode:raise RuntimeError(label+': '+result.stderr.decode(errors='replace')[:1800])

    x86=args.arch=='x86';target='i686-pc-windows-msvc' if x86 else 'x86_64-pc-windows-msvc';machine='i386' if x86 else 'i386:x86-64'
    # Freestanding disables unwind tables; Windows x64 non-leaf code needs them.
    flags=[args.clang,'--target='+target,'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding',
           *([] if x86 else ['-fasynchronous-unwind-tables']),
           '-fno-builtin','-fno-stack-protector','-fno-ident','-c']
    for stem in ('wia_properties','wia_services_win32'):command('compile-'+stem,flags+[stem+'.c','-o',stem+'.obj'])
    imports={**IMPORTS,'kernel32':CLIENT_IMPORTS}
    for library,functions in imports.items():
        names=functions if x86 else tuple(name.split('@')[0] for name in functions)
        (work/(library+'.def')).write_text('LIBRARY '+library.upper()+'.dll\nEXPORTS\n'+''.join('    '+name+'\n' for name in names))
        command('imports-'+library,[args.dlltool,'-m',machine,*(['-k'] if x86 else []),'-d',library+'.def','-l',library+'.lib'])
    (work/'wia-properties.def').write_text('LIBRARY m1136_wia_properties_partial\nEXPORTS\n    M1136WiaValidate'+('=_M1136WiaValidate@28' if x86 else '')+' @1\n')
    link_flags=['/nodefaultlib','/machine:'+args.arch,'/subsystem:windows,6.00','/dynamicbase','/nxcompat','/Brepro',*(['/safeseh'] if x86 else ['/highentropyva'])]
    command('link-dll',[args.linker,*link_flags,'/dll','/noentry','/opt:ref','/opt:icf','/def:wia-properties.def','/out:m1136_wia_properties_partial.dll','/implib:m1136_wia_properties_partial.lib','wia_properties.obj','wia_services_win32.obj','wiaservc.lib','oleaut32.lib'],link=True)
    command('compile-client',flags+['test_wia_windows.c','-o','client.obj'])
    command('link-client',[args.linker,*link_flags,'/subsystem:console,6.00','/entry:m1136_wia_probe_main','/out:test-wia-properties.exe','client.obj','kernel32.lib'],link=True)
    artifacts={}
    for name in ('m1136_wia_properties_partial.dll','test-wia-properties.exe'):
        data=(work/name).read_bytes();artifacts[name]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
    result=dict(result='partial-wia-properties-cross-built-not-executed',arch=args.arch,artifacts=artifacts,
                sources={name:hashlib.sha256((work/name).read_bytes()).hexdigest() for name in (*SOURCES,'test_wia_windows.c')},commands=records,
                com_server=False,wia_device_tree=False,acquisition_connected=False,windows_service_executions=0,pe_executions=0,physical_scan_executed=False,driver_complete=False)
    (work/'build-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('sources','commands')},indent=2))


if __name__=='__main__':main()
