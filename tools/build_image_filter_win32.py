"""Build the partial image processing engine and ABI probe; never execute PE."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]
SOURCES=('image_filter.h','image_filter.c','image_filter_win32.h','image_filter_win32.c','image_filter_api.h')
IMPORTS={
 'gdiplus':('GdiplusStartup@12','GdiplusShutdown@4','GdipCreateBitmapFromStreamICM@8','GdipGetImageRawFormat@8',
  'GdipGetImageEncodersSize@8','GdipGetImageEncoders@12','GdipGetImageWidth@8','GdipGetImageHeight@8','GdipGetImagePixelFormat@8',
  'GdipCreateBitmapFromScan0@24','GdipGetImageGraphicsContext@8','GdipCreateImageAttributes@4','GdipTranslateWorldTransform@16',
  'GdipRotateWorldTransform@12','GdipSetImageAttributesColorMatrix@24','GdipDrawImageRectRectI@56','GdipImageRotateFlip@8',
  'GdipBitmapLockBits@20','GdipBitmapUnlockBits@8','GdipDeleteGraphics@4','GdipDisposeImageAttributes@4','GdipDisposeImage@4'),
 'kernel32':('GetLastError@0','GetProcessHeap@0','HeapAlloc@12','HeapFree@12'),
 'msvcrt':('cos','sqrt','atan2')}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('output','clang','dlltool','linker'):p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--arch',choices=('x86','x64'),required=True);p.add_argument('--linker-library-path');a=p.parse_args()
    if any(not path.is_absolute() for path in (a.clang,a.dlltool,a.linker)):raise ValueError('Absolute tool paths required')
    work=a.output.absolute();work.mkdir(mode=0o700,parents=False,exist_ok=False)
    for n in SOURCES:(work/n).write_bytes((ROOT/'driver_reimplementation/native'/n).read_bytes())
    (work/'test_image_filter_windows.c').write_bytes((ROOT/'test_image_filter_windows.c').read_bytes());records=[]
    def run(label,args,link=False):
        argv=list(map(str,args));env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
        if link and a.linker_library_path:env['DYLD_LIBRARY_PATH']=a.linker_library_path
        r=subprocess.run(argv,cwd=work,env=env,stdin=subprocess.DEVNULL,capture_output=True,close_fds=True,timeout=90)
        (work/(label+'.stdout')).write_bytes(r.stdout);(work/(label+'.stderr')).write_bytes(r.stderr)
        records.append(dict(label=label,argv=argv,wait=r.returncode));(work/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
        if r.returncode:raise RuntimeError(label+': '+r.stderr.decode(errors='replace')[:1800])
    x86=a.arch=='x86';machine='i386' if x86 else 'i386:x86-64';target='i686-pc-windows-msvc' if x86 else 'x86_64-pc-windows-msvc'
    flags=[a.clang,'--target='+target,'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding',
           *([] if x86 else ['-fasynchronous-unwind-tables']),'-ffp-contract=off','-fno-builtin','-fno-stack-protector','-fno-ident','-c']
    for stem in ('image_filter','image_filter_win32'):run('compile-'+stem,flags+[stem+'.c','-o',stem+'.obj'])
    imports={**IMPORTS,'client_kernel32':('LoadLibraryW@4','GetProcAddress@8','FreeLibrary@4','ExitProcess@4','GetStdHandle@4','WriteFile@20','GetLastError@0'),
             'ole32':('CreateStreamOnHGlobal@12',)}
    for library,names in imports.items():
        if not x86:names=tuple(n.split('@')[0] for n in names)
        (work/(library+'.def')).write_text('LIBRARY '+('KERNEL32' if library=='client_kernel32' else library.upper())+'.dll\nEXPORTS\n'+''.join('    '+n+'\n' for n in names))
        run('imports-'+library,[a.dlltool,'-m',machine,*(['-k'] if x86 else []),'-d',library+'.def','-l',library+'.lib'])
    exported=[('M1136FilterProcess','imf_process',20),('M1136FilterClose','imf_close',4),('M1136FilterTone','imf_tone',None),('M1136FilterGeometry','imf_geometry',None)]
    lines=[]
    for ordinal,(public,symbol,stack) in enumerate(exported,1):
        alias=('_'+symbol+'@'+str(stack)) if x86 and stack is not None else symbol
        lines.append('    '+public+'='+alias+' @'+str(ordinal))
    (work/'engine.def').write_text('LIBRARY m1136_image_filter_core_partial\nEXPORTS\n'+'\n'.join(lines)+'\n')
    link=['/nodefaultlib','/machine:'+a.arch,'/subsystem:windows,6.00','/dynamicbase','/nxcompat','/Brepro',*(['/safeseh'] if x86 else ['/highentropyva'])]
    run('link-dll',[a.linker,*link,'/dll','/noentry','/opt:ref','/opt:icf','/def:engine.def','/out:m1136_image_filter_core_partial.dll',
                    '/implib:m1136_image_filter_core_partial.lib','image_filter.obj','image_filter_win32.obj','gdiplus.lib','kernel32.lib','msvcrt.lib'],True)
    run('compile-client',flags+['test_image_filter_windows.c','-o','client.obj'])
    run('link-client',[a.linker,*link,'/subsystem:console,6.00','/entry:imf_probe_main','/out:test-image-filter.exe','client.obj','client_kernel32.lib','ole32.lib'],True)
    artifacts={}
    for n in ('m1136_image_filter_core_partial.dll','test-image-filter.exe'):
        data=(work/n).read_bytes();artifacts[n]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
    result=dict(result='partial-image-filter-processing-core-cross-built-not-executed',arch=a.arch,artifacts=artifacts,
                sources={n:hashlib.sha256((work/n).read_bytes()).hexdigest() for n in (*SOURCES,'test_image_filter_windows.c')},commands=records,
                image_processing_engine=True,COM_filter_connected=False,RAW_stream_glue=False,
                system_dependencies=['GDIPLUS.dll','KERNEL32.dll','MSVCRT.dll'],pe_executions=0,driver_complete=False)
    (work/'build-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('sources','commands')}))

if __name__=='__main__':main()
