"""Build independent cubic-kernel DLLs. No execution, capture or installation."""
import argparse,hashlib,json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SOURCES=('twain_core.h','twain_resample.h','twain_resample.c','twain_color.h','twain_color.c')
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('output','clang','linker'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--arch',choices=('x86','x64'),required=True);p.add_argument('--linker-library-path');args=p.parse_args()
    if not args.clang.is_absolute() or not args.linker.is_absolute():raise ValueError('Explicit tool paths required')
    work=args.output.absolute();work.mkdir(mode=0o700,exist_ok=False);commands=[]
    for name in SOURCES:(work/name).write_bytes((ROOT/'driver_reimplementation/native'/name).read_bytes())
    def run(label,argv,link=False):
        env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
        if link and args.linker_library_path:env['DYLD_LIBRARY_PATH']=args.linker_library_path
        argv=list(map(str,argv));r=subprocess.run(argv,cwd=work,env=env,capture_output=True,timeout=90)
        for n in ('stdout','stderr'):(work/(label+'.'+n)).write_bytes(getattr(r,n))
        commands.append(dict(label=label,args=argv,returncode=r.returncode));(work/'commands.json').write_text(json.dumps(commands,indent=2)+'\n')
        if r.returncode:raise RuntimeError(label+': '+r.stderr.decode(errors='replace')[:2000])
    x86=args.arch=='x86';target='i686-pc-windows-msvc' if x86 else 'x86_64-pc-windows-msvc'
    flags=[args.clang,'--target='+target,'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding','-ffp-contract=off','-fno-builtin','-fno-stack-protector','-fno-ident',*(['-mno-sse','-mno-sse2'] if x86 else ['-fasynchronous-unwind-tables']),'-c']
    for stem in ('twain_resample','twain_color'):run('compile-'+stem,flags+[stem+'.c','-o',stem+'.obj'])
    exports=('tw_cubic_workspace','tw_cubic_row8','tw_cubic_vertical8','tw_cubic_enlarge8','tw_scan_enlarge_output','tw_scan_enlarge_workspace','tw_scan_enlarge','tw_color_gray_to_bgr24','tw_color_bw_to_bgr24','tw_color_bgr_to_gray8','tw_color_swap24','tw_bw_dither_size','tw_bw_dither_init','tw_bw_dither_row')
    (work/'resample.def').write_text('LIBRARY m1136_resample_partial\nEXPORTS\n'+''.join('    '+n+'\n' for n in exports))
    run('link',[args.linker,'/dll','/noentry','/nodefaultlib','/machine:'+args.arch,'/subsystem:windows,'+('5.01' if x86 else '6.00'),*(['/safeseh'] if x86 else ['/highentropyva']),'/dynamicbase','/nxcompat','/Brepro','/opt:ref','/opt:icf','/def:resample.def','/out:m1136_resample_partial.dll','/implib:m1136_resample_partial.lib','twain_resample.obj','twain_color.obj'],link=True)
    raw=(work/'m1136_resample_partial.dll').read_bytes();result=dict(result='partial-cubic-'+args.arch+'-cross-built-not-executed',arch=args.arch,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),sources={n:hashlib.sha256((work/n).read_bytes()).hexdigest() for n in SOURCES},commands=commands,original_SDK_ABI=False,capture_connected=False,pe_executions=0,driver_complete=False)
    (work/'build-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({n:v for n,v in result.items() if n not in ('sources','commands')},indent=2))
if __name__=='__main__':main()
