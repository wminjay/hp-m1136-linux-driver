"""Current row/indexed sharpening, host sanitizers and import-free Windows math PEs."""
from pathlib import Path
import datetime,hashlib,json,os,secrets,subprocess,sys
import pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
NATIVE=('scan_sharpen.h','scan_sharpen.c','scan_sharpen_indexed.h','scan_sharpen_indexed.c','scan_indexed.h','scan_indexed.c','twain_core.h')
EXPORTS=('sh_workspace','sh_apply','sh_filter_row','shi_workspace','shi_apply')
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    work=HERE/('indexed-host-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700);names=['driver_reimplementation/native/'+n for n in NATIVE]+['test_scan_sharpen.c','test_scan_sharpen.py','test_scan_sharpen_indexed.c','test_scan_sharpen_indexed.py']+['analysis/reimplementation/twain-sharpen/'+n for n in ('image-cases.json','original-image-vectors.bin','indexed-cases.json','original-indexed-vectors.bin')];pins={n:pin((ROOT/n).read_bytes()) for n in names};commands=[]
    for n in names:p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((ROOT/n).read_bytes())
    def run(label,args,cwd=ROOT,env=None):
        r=subprocess.run(args,cwd=cwd,env=env,capture_output=True,timeout=180)
        for n in ('stdout','stderr'):(work/(label+'.'+n)).write_bytes(getattr(r,n))
        commands.append(dict(label=label,argv=list(map(str,args)),wait=r.returncode,stdout=pin(r.stdout),stderr=pin(r.stderr)));assert not r.returncode,(label,r.stderr[-3000:]);return r
    tests=run('tests',[sys.executable,'-m','unittest','-v','test_scan_sharpen','test_scan_sharpen_indexed']);assert b'Ran 4 tests' in tests.stderr and b'\nOK\n' in tests.stderr
    artifacts={}
    for arch in ('x86','x64'):
        output=work/arch;output.mkdir(mode=0o700)
        for n in NATIVE:(output/n).write_bytes((ROOT/'driver_reimplementation/native'/n).read_bytes())
        x86=arch=='x86';flags=['/opt/homebrew/Cellar/llvm/20.1.2/bin/clang','--target='+('i686-pc-windows-msvc' if x86 else 'x86_64-pc-windows-msvc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding','-ffp-contract=off','-fno-builtin','-fno-stack-protector','-fno-ident',*(['-mno-sse','-mno-sse2'] if x86 else ['-fasynchronous-unwind-tables']),'-c'];stems=('scan_sharpen','scan_sharpen_indexed','scan_indexed')
        for stem in stems:assert not run(arch+'-compile-'+stem,flags+[stem+'.c','-o',stem+'.obj'],output).stderr
        (output/'sharpen.def').write_text('LIBRARY m1136_sharpen_partial\nEXPORTS\n'+''.join('    '+n+'\n' for n in EXPORTS));env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C','DYLD_LIBRARY_PATH':'/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib'}
        assert not run(arch+'-link',['/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link','/dll','/noentry','/nodefaultlib','/machine:'+arch,'/subsystem:windows,'+('5.01' if x86 else '6.00'),*(['/safeseh'] if x86 else ['/highentropyva']),'/dynamicbase','/nxcompat','/Brepro','/opt:ref','/opt:icf','/def:sharpen.def','/out:m1136_sharpen_partial.dll','/implib:m1136_sharpen_partial.lib',*[s+'.obj' for s in stems]],output,env).stderr
        raw=(output/'m1136_sharpen_partial.dll').read_bytes();p=pefile.PE(data=raw);assert not getattr(p,'DIRECTORY_ENTRY_IMPORT',[]) and {s.name.decode() for s in p.DIRECTORY_ENTRY_EXPORT.symbols}==set(EXPORTS);artifacts[arch]=dict(**pin(raw),exports=list(EXPORTS),imports=[],machine=hex(p.FILE_HEADER.Machine))
    assert all(pin((ROOT/n).read_bytes())==p for n,p in pins.items());result=dict(result='PASS-current-sharpen-row-and-indexed-host-and-two-math-PEs',source_pins=pins,commands=commands,artifacts=artifacts,host_methods=4,raw_original_cases=4128,indexed_original_cases=562,raw_padded_cases_per_build=12384,indexed_padded_cases_per_build=1686,in_place_and_disjoint=True,driver_wiring_complete=False,Windows_execution=False,USB_opened=False,driver_complete=False);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts')},indent=2));print(str(work))
if __name__=='__main__':main()
