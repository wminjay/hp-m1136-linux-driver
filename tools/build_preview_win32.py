"""Build independent preview DLLs. No execution, capture or installation."""
import argparse,hashlib,json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SOURCES=('twain_core.h','scan_shrink.h','scan_shrink.c','twain_preview.h','twain_preview.c','twain_preview.def','scan_indexed_frame.h','scan_indexed_frame.c','scan_indexed_frame.def','scan_adaptive.h','scan_adaptive.c','scan_indexed.h','scan_indexed.c','twain_resample.h','twain_resample.c','twain_color.h','twain_color.c')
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
    for stem in ('twain_preview','scan_shrink','scan_indexed_frame','scan_adaptive','scan_indexed','twain_resample','twain_color'):run('compile-'+stem,flags+[stem+'.c','-o',stem+'.obj'])
    run('link',[args.linker,'/dll','/noentry','/nodefaultlib','/machine:'+args.arch,'/subsystem:windows,'+('5.01' if x86 else '6.00'),*(['/safeseh'] if x86 else ['/highentropyva']),'/dynamicbase','/nxcompat','/Brepro','/opt:ref','/opt:icf','/def:twain_preview.def','/out:m1136_preview_partial.dll','/implib:m1136_preview_partial.lib','twain_preview.obj','scan_shrink.obj','scan_indexed_frame.obj','scan_adaptive.obj','scan_indexed.obj','twain_resample.obj','twain_color.obj'],link=True)
    raw=(work/'m1136_preview_partial.dll').read_bytes();result=dict(result='partial-preview-'+args.arch+'-cross-built-not-executed',arch=args.arch,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),sources={n:hashlib.sha256((work/n).read_bytes()).hexdigest() for n in SOURCES},commands=commands,original_SDK_ABI=False,capture_connected=False,pe_executions=0,driver_complete=False)
    (work/'build-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({n:v for n,v in result.items() if n not in ('sources','commands')},indent=2))
if __name__=='__main__':main()
