"""Package and independently rebuild the injected COM layer source."""
from pathlib import Path
import hashlib,importlib.util,json,subprocess,zipfile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def sha(b):return hashlib.sha256(b).hexdigest()
def save(name,value):(HERE/name).write_text(json.dumps(value,indent=2)+'\n')
def main():
    names=tuple('driver_reimplementation/native/'+n for n in ('image_filter.h','image_filter.c','image_filter_win32.h','image_filter_win32.c','image_filter_api.h','image_filter_com.h','image_filter_com.c'))+('test_image_filter.c','test_image_filter_com.c','test_image_filter_integration.c','test_image_filter_com.py')
    payload={'source/'+n:(ROOT/n).read_bytes() for n in names};payload['source/BUILD.md']=(HERE/'BUILD.md').read_bytes();payload['source/GPL-2.0.txt']=(ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt').read_bytes()
    manifest=dict(kind='portable-COM-with-injected-services-source-only',files={n:dict(bytes=len(b),sha256=sha(b)) for n,b in payload.items()},default_Windows_services=False,RAW_conversion=False,pe_files=0,pe_executions=0,driver_complete=False)
    payload['manifest.json']=(json.dumps(manifest,indent=2)+'\n').encode();archive=HERE/'m1136-image-filter-com-injected-partial.zip'
    with archive.open('xb') as stream,zipfile.ZipFile(stream,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for n,b in sorted(payload.items()):
            info=zipfile.ZipInfo(n,(2026,11,26,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o100600<<16;z.writestr(info,b,compresslevel=9)
    package=dict(path=str(archive.relative_to(ROOT)),bytes=archive.stat().st_size,sha256=sha(archive.read_bytes()),files=len(payload),source_files=len(payload)-1,pe_files=0,driver_complete=False);save('package-result.json',package)
    rebuild=HERE/'source-only-rebuild';source=rebuild/'source';source.mkdir(mode=0o700,parents=True,exist_ok=False)
    with zipfile.ZipFile(archive) as z:
        for n,fact in manifest['files'].items():
            assert n.startswith('source/') and '..' not in Path(n).parts;b=z.read(n);assert len(b)==fact['bytes'] and sha(b)==fact['sha256']
            p=rebuild/n;p.parent.mkdir(mode=0o700,parents=True,exist_ok=True);p.write_bytes(b)
    args=['python3','-m','unittest','-v','test_image_filter_com'];r=subprocess.run(args,cwd=source,capture_output=True,timeout=60)
    (rebuild/'host.stdout').write_bytes(r.stdout);(rebuild/'host.stderr').write_bytes(r.stderr);assert r.returncode==0,r.stderr.decode()
    spec=importlib.util.spec_from_file_location('com_audit',HERE/'audit.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    compiled=module.compile_objects(source,rebuild/'objects');original=json.loads((HERE/'windows-objects/result.json').read_text());objects=[]
    for arch in ('x86','x64'):
        a=original['objects'][arch];b=compiled['objects'][arch];assert (a['bytes'],a['sha256'])==(b['bytes'],b['sha256'])
        objects.append(dict(arch=arch,bytes=b['bytes'],sha256=b['sha256'],byte_identical=True))
    result=dict(result='packaged-COM-source-fixtures-and-two-COFF-rebuilds-passed',archive_sha256=package['sha256'],objects=objects,host_command=dict(argv=args,wait=r.returncode),pe_executions=0,driver_complete=False)
    (rebuild/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(package=package,rebuild=result)))
if __name__=='__main__':main()
