"""Cross-build the partial default HPImgFlt COM implementation; do not run PE."""
import argparse,hashlib,importlib.util,json
from pathlib import Path
import subprocess
ROOT=Path(__file__).resolve().parents[1]
SOURCES=('image_filter.h','image_filter.c','image_filter_win32.h','image_filter_win32.c','image_filter_api.h','image_filter_com.h','image_filter_com.c','image_filter_raw.h','image_filter_raw_header.c','image_filter_raw.c','image_filter_com_win32.h','image_filter_com_win32.c')
SOURCES+=('image_filter_identity.h',)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('output','clang','dlltool','linker'):p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--arch',choices=('x86','x64'),required=True);p.add_argument('--linker-library-path');a=p.parse_args()
    if any(not q.is_absolute() for q in (a.clang,a.dlltool,a.linker)):raise ValueError('Absolute tool paths required')
    work=a.output.absolute();work.mkdir(mode=0o700,parents=False,exist_ok=False)
    for n in SOURCES:(work/n).write_bytes((ROOT/'driver_reimplementation/native'/n).read_bytes())
    (work/'test_image_filter_default_windows.c').write_bytes((ROOT/'test_image_filter_default_windows.c').read_bytes());records=[]
    spec=importlib.util.spec_from_file_location('image_core_builder',ROOT/'tools/build_image_filter_win32.py');old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
    imports={**old.IMPORTS,'ole32':('CreateStreamOnHGlobal@12','PropVariantClear@4'),'oleaut32':('SysAllocString@4','SysFreeString@4')}
    def run(label,argv,link=False):
        argv=list(map(str,argv));env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
        if link and a.linker_library_path:env['DYLD_LIBRARY_PATH']=a.linker_library_path
        r=subprocess.run(argv,cwd=work,env=env,stdin=subprocess.DEVNULL,capture_output=True,close_fds=True,timeout=90)
        (work/(label+'.stdout')).write_bytes(r.stdout);(work/(label+'.stderr')).write_bytes(r.stderr);records.append(dict(label=label,argv=argv,wait=r.returncode));(work/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
        if r.returncode:raise RuntimeError(label+': '+r.stderr.decode(errors='replace')[:1800])
    x86=a.arch=='x86';target='i686-pc-windows-msvc' if x86 else 'x86_64-pc-windows-msvc';machine='i386' if x86 else 'i386:x86-64'
    flags=[a.clang,'--target='+target,'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding',*([] if x86 else ['-fasynchronous-unwind-tables']),'-mno-incremental-linker-compatible','-ffp-contract=off','-fno-builtin','-fno-stack-protector','-fno-ident','-c']
    stems=[Path(n).stem for n in SOURCES if n.endswith('.c')]
    for stem in stems:run('compile-'+stem,flags+[stem+'.c','-o',stem+'.obj'])
    for library,names in {**imports,'client_kernel32':('LoadLibraryW@4','GetProcAddress@8','FreeLibrary@4','ExitProcess@4','GetStdHandle@4','WriteFile@20')}.items():
        if not x86:names=tuple(n.split('@')[0] for n in names)
        (work/(library+'.def')).write_text('LIBRARY '+('KERNEL32' if library=='client_kernel32' else library.upper())+'.dll\nEXPORTS\n'+''.join('    '+n+'\n' for n in names))
        run('imports-'+library,[a.dlltool,'-m',machine,*(['-k'] if x86 else []),'-d',library+'.def','-l',library+'.lib'])
    exports=['DllCanUnloadNow','DllGetClassObject','DllRegisterServer','DllUnregisterServer'];lines=[]
    for ordinal,name in enumerate(exports,1):
        alias='_'+name+'@'+str(12 if name=='DllGetClassObject' else 0) if x86 else name
        lines.append('    '+name+'='+alias+' @'+str(ordinal))
    (work/'filter.def').write_text('LIBRARY m1136_image_filter_partial\nEXPORTS\n'+'\n'.join(lines)+'\n')
    link=['/nodefaultlib','/machine:'+a.arch,'/subsystem:windows,6.00','/dynamicbase','/nxcompat','/Brepro',*(['/safeseh'] if x86 else ['/highentropyva'])]
    run('link-dll',[a.linker,*link,'/dll','/noentry','/opt:ref','/opt:icf','/def:filter.def','/out:m1136_image_filter_partial.dll','/implib:m1136_image_filter_partial.lib',*(n+'.obj' for n in stems),*(n+'.lib' for n in imports)],True)
    run('compile-client',flags+['test_image_filter_default_windows.c','-o','client.obj'])
    run('link-client',[a.linker,*link,'/subsystem:console,6.00','/entry:ifw_probe_main','/out:test-image-filter-com.exe',
                       'client.obj','image_filter.obj','image_filter_win32.obj','image_filter_raw_header.obj','image_filter_raw.obj',
                       'client_kernel32.lib','kernel32.lib','gdiplus.lib','msvcrt.lib','ole32.lib'],True)
    artifacts={}
    for n in ('m1136_image_filter_partial.dll','test-image-filter-com.exe'):
        b=(work/n).read_bytes();artifacts[n]=dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
    result=dict(result='partial-default-image-filter-COM-cross-built-not-executed',arch=a.arch,artifacts=artifacts,sources={n:hashlib.sha256((work/n).read_bytes()).hexdigest() for n in (*SOURCES,'test_image_filter_default_windows.c')},commands=records,default_Windows_services=True,RAW_conversion=True,original_export_names_and_ordinals=True,system_dependencies=['GDIPLUS.dll','KERNEL32.dll','MSVCRT.dll','OLE32.dll','OLEAUT32.dll'],pe_executions=0,driver_complete=False)
    (work/'build-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('commands','sources')}))
if __name__=='__main__':main()
