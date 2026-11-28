"""Audit, package and independently rebuild the current processing core."""
from pathlib import Path, PurePosixPath
import ast
import hashlib
import importlib.util
import json
import subprocess
import sys
import zipfile
import pefile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
spec=importlib.util.spec_from_file_location('unwind_helpers',HERE.parent/'windows-unwind/audit.py')
helpers=importlib.util.module_from_spec(spec);spec.loader.exec_module(helpers)
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def audit():
    records=[]
    for arch in ('x86','x64'):
        directory=HERE/('windows-'+arch+'-final');build=read(directory/'build-result.json')
        assert all(c['wait']==0 for c in build['commands'])
        for n,h in build['sources'].items():
            path=ROOT/n if n=='test_image_filter_windows.c' else ROOT/'driver_reimplementation/native'/n
            assert sha(path.read_bytes())==h
        for n,fact in build['artifacts'].items():
            data=(directory/n).read_bytes();assert len(data)==fact['bytes'] and sha(data)==fact['sha256'];pe=pefile.PE(data=data)
            assert pe.FILE_HEADER.Machine==(0x14c if arch=='x86' else 0x8664)
            assert not pe.OPTIONAL_HEADER.DATA_DIRECTORY[9].Size and not pe.OPTIONAL_HEADER.DATA_DIRECTORY[13].Size
            assert not any(s.Characteristics&0xa0000000==0xa0000000 for s in pe.sections)
            imports=helpers.imports(pe);exports=helpers.exports(pe);ds=n.endswith('.dll')
            assert set(imports)==({'GDIPLUS.dll','KERNEL32.dll','MSVCRT.dll'} if ds else {'KERNEL32.dll'})
            assert sum(map(len,imports.values()))==(29 if ds else 6)
            if ds:
                assert not pe.OPTIONAL_HEADER.AddressOfEntryPoint
                assert {k:v['ordinal'] for k,v in exports.items()}=={'M1136FilterProcess':1,'M1136FilterClose':2,'M1136FilterTone':3,'M1136FilterGeometry':4}
            entries=getattr(pe,'DIRECTORY_ENTRY_EXCEPTION',[]);coverage=[]
            if arch=='x64':
                assert len(entries)==(9 if ds else 1)
                targets={v['rva'] for v in exports.values()}
                if pe.OPTIONAL_HEADER.AddressOfEntryPoint:targets.add(pe.OPTIONAL_HEADER.AddressOfEntryPoint)
                starts=targets|{e.struct.BeginAddress for e in entries}
                for target in sorted(targets):
                    if any(e.struct.BeginAddress<=target<e.struct.EndAddress for e in entries):coverage.append(dict(rva=target,classification='unwind-table'))
                    else:
                        instructions,tails=helpers.leaf_paths(pe,target,starts);assert not tails
                        coverage.append(dict(rva=target,classification='leaf',instructions=instructions))
                previous=0
                for e in entries:
                    assert previous<=e.struct.BeginAddress<e.struct.EndAddress and e.unwindinfo.Version==1 and e.unwindinfo.Flags==0
                    info=pe.get_section_by_rva(e.struct.UnwindData);assert info and not info.Characteristics&0x80000000
                    previous=e.struct.EndAddress
            records.append(dict(arch=arch,name=n,bytes=len(data),sha256=sha(data),imports=imports,exports=exports,
                                unwind_entries=len(entries),entry_coverage=coverage,pe_executions=0))
    result=dict(result='four-image-filter-core-PEs-statically-checked',artifacts=records,pe_executions=0,driver_complete=False)
    (HERE/'windows-audit.json').write_text(json.dumps(result,indent=2)+'\n');return result
def package(audit_result):
    names=tuple('driver_reimplementation/native/'+n for n in ('image_filter.h','image_filter.c','image_filter_win32.h','image_filter_win32.c','image_filter_api.h'))+('tools/build_image_filter_win32.py','test_image_filter.c','test_image_filter.py','test_image_filter_windows.c')
    payload={'source/'+n:(ROOT/n).read_bytes() for n in names}
    payload['source/BUILD.md']=(HERE/'BUILD.md').read_bytes();payload['source/GPL-2.0.txt']=(ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt').read_bytes()
    for r in audit_result['artifacts']:payload['windows/'+r['arch']+'/'+r['name']]=(HERE/('windows-'+r['arch']+'-final')/r['name']).read_bytes()
    for arch in ('x86','x64'):payload['evidence/'+arch+'-build.json']=(HERE/('windows-'+arch+'-final')/'build-result.json').read_bytes()
    for n in ('host-final-result.json','pi-summary.json','windows-audit.json','original-contract.json'):payload['evidence/'+n]=(HERE/n).read_bytes()
    pins={n:sha((ROOT/n).read_bytes()) for n in names};payload['evidence/source-pins.json']=(json.dumps(pins,indent=2)+'\n').encode()
    manifest=dict(profile='partial-image-filter-processing-core',files={n:dict(bytes=len(b),sha256=sha(b)) for n,b in sorted(payload.items())},COM_filter_connected=False,RAW_stream_glue=False,pe_executions=0,driver_complete=False)
    payload['manifest.json']=(json.dumps(manifest,indent=2)+'\n').encode();archive=HERE/'m1136-image-filter-core-partial.zip'
    with archive.open('xb') as stream,zipfile.ZipFile(stream,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for n,b in sorted(payload.items()):
            info=zipfile.ZipInfo(n,(2026,11,26,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o100600<<16;z.writestr(info,b,compresslevel=9)
    result=dict(path=str(archive.relative_to(ROOT)),bytes=archive.stat().st_size,sha256=sha(archive.read_bytes()),files=len(payload),source_files=len(names)+2,pe_files=4,pe_executions=0,driver_complete=False)
    (HERE/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n');(HERE/'package-result.json').write_text(json.dumps(result,indent=2)+'\n');return result
def rebuild(package_result):
    work=HERE/'source-only-rebuild';work.mkdir(mode=0o700);expected={}
    with zipfile.ZipFile(ROOT/package_result['path']) as z:
        manifest=json.loads(z.read('manifest.json'));assert set(z.namelist())==set(manifest['files'])|{'manifest.json'}
        for n,fact in manifest['files'].items():
            b=z.read(n);assert len(b)==fact['bytes'] and sha(b)==fact['sha256'];parts=PurePosixPath(n);assert not parts.is_absolute() and '..' not in parts.parts
            if n.startswith('source/'):
                p=work/n;p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
                with p.open('xb') as stream:stream.write(b)
                if n.endswith('.py'):ast.parse(b)
            elif n.startswith('windows/'):expected[n]=b
    records=[];artifacts=[]
    for arch in ('x86','x64'):
        build=read(HERE/('windows-'+arch+'-final')/'build-result.json');first=build['commands'][0]['argv'];clang=first[0]
        dlltool=next(c['argv'][0] for c in build['commands'] if c['label']=='imports-gdiplus');linker=next(c['argv'][0] for c in build['commands'] if c['label']=='link-dll')
        output=work/arch;argv=[sys.executable,'-B',str(work/'source/tools/build_image_filter_win32.py'),'--arch',arch,'--output',str(output),'--clang',clang,'--dlltool',dlltool,'--linker',linker,
            '--linker-library-path','/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib']
        r=subprocess.run(argv,cwd=work/'source',stdin=subprocess.DEVNULL,capture_output=True,close_fds=True,timeout=90);(work/(arch+'.stdout')).write_bytes(r.stdout);(work/(arch+'.stderr')).write_bytes(r.stderr);records.append(dict(arch=arch,argv=argv,wait=r.returncode));assert r.returncode==0 and not r.stderr,r.stderr
        for n in build['artifacts']:
            b=(output/n).read_bytes();assert b==expected['windows/'+arch+'/'+n];artifacts.append(dict(arch=arch,name=n,bytes=len(b),sha256=sha(b),byte_identical=True))
    result=dict(result='four-image-filter-PEs-byte-identical-from-packaged-source',archive_sha256=package_result['sha256'],source_files=package_result['source_files'],artifacts=artifacts,commands=records,pe_executions=0,driver_complete=False)
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');return result
if __name__=='__main__':
    a=audit();p=package(a);r=rebuild(p);print(json.dumps(dict(package=p,independent_rebuilds=len(r['artifacts']))))
