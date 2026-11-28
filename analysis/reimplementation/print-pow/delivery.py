"""Source-only release, isolated tests and exact four-PE independent rebuild."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib,json,os,subprocess,sys,zipfile
ROOT=Path(__file__).resolve().parents[3];HERE=Path(__file__).resolve().parent
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    inputs=set(json.loads((HERE/'pi-native/source-pins.json').read_text()))
    inputs.update(('tools/build_print_math_win32.py','test_print_math_windows.c','driver_reimplementation/licenses/JBIG-GPL-2.0.txt','driver_reimplementation/licenses/FDLIBM-SUN.txt'))
    files={n:(ROOT/n).read_bytes() for n in sorted(inputs)}
    files['BUILD.md']=(HERE/'BUILD.md').read_bytes();files['README.md']=b'Independent partial power/gamma and Gray8 print integration source. Read BUILD.md; original x87 ABI, Windows runtime and complete driver remain unaccepted.\n'
    files['SOURCE-PINS.json']=(json.dumps({n:pin(b) for n,b in files.items()},indent=2)+'\n').encode()
    output=HERE/'delivery';output.mkdir(mode=0o700);archive=output/'m1136-print-math-source.zip'
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for n,b in sorted(files.items()):
            item=zipfile.ZipInfo(n,(2026,11,27,0,0,0));item.compress_type=zipfile.ZIP_DEFLATED;item.external_attr=0o100644<<16;z.writestr(item,b)
    archive.chmod(0o600);source=HERE/'source-only-rebuild';source.mkdir(mode=0o700)
    with zipfile.ZipFile(archive) as z:
        assert set(z.namelist())==set(files) and not any(n.lower().endswith(('.dll','.exe','.so','.dylib','.sys','.lib','.iso')) for n in z.namelist())
        for n in z.namelist():
            b=z.read(n);assert b==files[n];p=source/n;assert p.resolve().is_relative_to(source.resolve());p.parent.mkdir(parents=True,exist_ok=True)
            with p.open('xb') as stream:stream.write(b)
    rebuilds=HERE/'source-rebuild-builds';rebuilds.mkdir(mode=0o700)
    def rebuild(row):
        args=list(row['argv']);args[0]=sys.executable;args[1]=str(source/'tools/build_print_math_win32.py');work=rebuilds/row['arch'];args[args.index('--output')+1]=str(work)
        r=subprocess.run(args,capture_output=True,timeout=180)
        for n in ('stdout','stderr'):(rebuilds/(row['arch']+'.'+n)).write_bytes(getattr(r,n))
        assert r.returncode==0 and not r.stderr,r.stderr.decode()
        built=json.loads((work/'build-result.json').read_text());previous=json.loads((HERE/'windows-final'/row['arch']/'build-result.json').read_text())
        assert built['sources']==previous['sources'] and built['artifacts']==previous['artifacts']
        for n,p in built['artifacts'].items():assert pin((work/n).read_bytes())==p and (work/n).read_bytes()==(HERE/'windows-final'/row['arch']/n).read_bytes()
        return dict(arch=row['arch'],argv=args,wait=0,source_pins_match=True,PE_byte_identical=True,artifacts=built['artifacts'])
    with ThreadPoolExecutor(max_workers=2) as pool:rows=list(pool.map(rebuild,json.loads((HERE/'windows-final-results.json').read_text())))
    args=[sys.executable,'-s','-E','-B','-m','unittest','-v','test_print_math','test_print_math_render','test_print_render.SourceTests','test_print_render.RenderTests']
    r=subprocess.run(args,cwd=source,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},capture_output=True,timeout=180)
    for n in ('stdout','stderr'):(HERE/('source-tests.'+n)).write_bytes(getattr(r,n))
    assert r.returncode==0 and b'Ran 29 tests' in r.stderr and b'\nOK\n' in r.stderr,r.stderr.decode()
    result=dict(result='PASS-source-only-four-PE-rebuild-and-29-isolated-tests',archive=pin(archive.read_bytes()),path=str(archive.relative_to(ROOT)),files=len(files),build_groups=rows,isolated_test_argv=args,isolated_tests=29,Windows_executions=0,driver_complete=False)
    (HERE/'source-rebuild-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('build_groups','isolated_test_argv')}))
if __name__=='__main__':main()
