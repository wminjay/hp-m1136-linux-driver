"""Package the default COM increment and rebuild from packaged sources only."""
from pathlib import Path,PurePosixPath
import ast,hashlib,importlib.util,json,subprocess,sys,zipfile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def main():
    spec=importlib.util.spec_from_file_location('builder',ROOT/'tools/build_image_filter_com_win32.py');builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)
    names=tuple('driver_reimplementation/native/'+n for n in builder.SOURCES)+('test_image_filter.c','test_image_filter_com.c','test_image_filter_com.py','test_image_filter_integration.c','test_image_filter_default.c','test_image_filter_default.py','test_image_filter_default_windows.c','tools/build_image_filter_win32.py','tools/build_image_filter_com_win32.py')
    payload={'source/'+n:(ROOT/n).read_bytes() for n in names};payload['source/BUILD.md']=(HERE/'BUILD.md').read_bytes();payload['source/GPL-2.0.txt']=(ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt').read_bytes()
    for arch in ('x86','x64'):
        build=read(HERE/('windows-'+arch+'-final')/'build-result.json')
        for name in build['artifacts']:payload['windows/'+arch+'/'+name]=(HERE/('windows-'+arch+'-final')/name).read_bytes()
        payload['evidence/'+arch+'-build.json']=(HERE/('windows-'+arch+'-final')/'build-result.json').read_bytes()
    for n in ('host-final-result.json','pi-summary.json','windows-audit.json','original-contract.json'):payload['evidence/'+n]=(HERE/n).read_bytes()
    pins={n:sha((ROOT/n).read_bytes()) for n in names};payload['evidence/source-pins.json']=(json.dumps(pins,indent=2)+'\n').encode()
    manifest=dict(profile='partial-default-Windows-image-filter-COM',files={n:dict(bytes=len(b),sha256=sha(b)) for n,b in sorted(payload.items())},default_Windows_services=True,RAW_conversion=True,original_exports=True,pe_executions=0,real_GDI_images=0,driver_complete=False)
    payload['manifest.json']=(json.dumps(manifest,indent=2)+'\n').encode();archive=HERE/'m1136-image-filter-default-partial.zip'
    with archive.open('xb') as stream,zipfile.ZipFile(stream,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for n,b in sorted(payload.items()):
            info=zipfile.ZipInfo(n,(2026,11,26,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o100600<<16;z.writestr(info,b,compresslevel=9)
    package=dict(path=str(archive.relative_to(ROOT)),bytes=archive.stat().st_size,sha256=sha(archive.read_bytes()),files=len(payload),source_files=len(names)+2,pe_files=4,pe_executions=0,driver_complete=False)
    (HERE/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n');(HERE/'package-result.json').write_text(json.dumps(package,indent=2)+'\n')
    work=HERE/'source-only-rebuild';work.mkdir(mode=0o700);expected={}
    with zipfile.ZipFile(archive) as z:
        for n,fact in manifest['files'].items():
            b=z.read(n);assert len(b)==fact['bytes'] and sha(b)==fact['sha256'];parts=PurePosixPath(n);assert not parts.is_absolute() and '..' not in parts.parts
            if n.startswith('source/'):
                p=work/n;p.parent.mkdir(mode=0o700,parents=True,exist_ok=True);p.write_bytes(b)
                if n.endswith('.py'):ast.parse(b)
            elif n.startswith('windows/'):expected[n]=b
    commands=[];artifacts=[]
    def run(label,argv):
        r=subprocess.run(list(map(str,argv)),cwd=work/'source',stdin=subprocess.DEVNULL,capture_output=True,close_fds=True,timeout=90)
        (work/(label+'.stdout')).write_bytes(r.stdout);(work/(label+'.stderr')).write_bytes(r.stderr);commands.append(dict(label=label,argv=list(map(str,argv)),wait=r.returncode));assert r.returncode==0,r.stderr.decode()
    for arch in ('x86','x64'):
        build=read(HERE/('windows-'+arch+'-final')/'build-result.json');clang=build['commands'][0]['argv'][0]
        dlltool=next(c['argv'][0] for c in build['commands'] if c['label']=='imports-gdiplus');linker=next(c['argv'][0] for c in build['commands'] if c['label']=='link-dll')
        run(arch,[sys.executable,'-B',work/'source/tools/build_image_filter_com_win32.py','--arch',arch,'--output',work/arch,'--clang',clang,'--dlltool',dlltool,'--linker',linker,'--linker-library-path','/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib'])
        for name in build['artifacts']:
            b=(work/arch/name).read_bytes();assert b==expected['windows/'+arch+'/'+name];artifacts.append(dict(arch=arch,name=name,bytes=len(b),sha256=sha(b),byte_identical=True))
    run('host',['python3','-m','unittest','-v','test_image_filter_default','test_image_filter_com'])
    result=dict(result='four-default-filter-PEs-byte-identical-from-packaged-source',archive_sha256=package['sha256'],artifacts=artifacts,commands=commands,host_checks=9,pe_executions=0,driver_complete=False)
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(package=package,rebuilds=len(artifacts),host_checks=9)))
if __name__=='__main__':main()
