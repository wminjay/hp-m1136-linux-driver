"""Deliver source-only native test lab and independently rebuild all eight PEs."""
from concurrent.futures import ThreadPoolExecutor
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]


def pin(data):
    return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    args=parser.parse_args()
    sys.path.insert(0,str(ROOT))
    from tools.build_twain_native_pipeline_lab import LAB, PRODUCTION_SOURCES
    from tools.build_twain_win32 import SOURCES as UNBOUND_SOURCES
    work=HERE/'delivery-01';work.mkdir(mode=0o700,exist_ok=False)
    names={'driver_reimplementation/native/'+n for n in (*PRODUCTION_SOURCES,*UNBOUND_SOURCES)}
    names.update(str(p.relative_to(ROOT)) for p in (ROOT/'driver_reimplementation/native').glob('*.h'))
    names.update(LAB)
    names.update(('test_twain_real_dsm_windows.c','test_twain_events.c','test_twain_events.py'))
    names.update(('tools/build_twain_native_pipeline_lab.py','tools/build_capture_win32.py',
        'tools/build_twain_win32.py','analysis/reimplementation/windows-real-dsm/REPORT.md'))
    license_name='driver_reimplementation/licenses/JBIG-GPL-2.0.txt'
    names.add(license_name)
    files={n:(ROOT/n).read_bytes() for n in sorted(names)}
    files['COPYING']=files[license_name]
    files['README.md']=b'Independent partial TWAIN source and official-DSM lab client. Production notification selects TWAINDSM.DLL when the saved application identity has DF_DSM2; otherwise it uses TWAIN_32.DLL. The native lab uses an in-memory USB peer; do not install its DS. Official DSM binaries are not included. Read analysis/reimplementation/windows-real-dsm/REPORT.md for scope and artifact hashes. Cross-build the lab with tools/build_twain_native_pipeline_lab.py --real-dsm-client and explicit tool paths. Production DS builders: tools/build_capture_win32.py and tools/build_twain_win32.py. Host regression: python3 -m unittest -v test_twain_events. No complete-driver or physical-scan qualification.\n'
    files['SOURCE-PINS.json']=(json.dumps({n:pin(b) for n,b in files.items()},indent=2)+'\n').encode()
    archive=work/'m1136-real-dsm-source.zip'
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for name,data in sorted(files.items()):
            item=zipfile.ZipInfo(name,(2026,11,28,0,0,0));item.compress_type=zipfile.ZIP_DEFLATED
            item.external_attr=0o100644 << 16;z.writestr(item,data)
    source=work/'source-only';source.mkdir(mode=0o700)
    with zipfile.ZipFile(archive) as z:
        assert len(z.namelist())==len(files)
        for name in z.namelist():
            assert not name.endswith(('.exe','.dll','.DLL','.ds','.sys','.obj','.lib','.cat'))
            p=source/name;assert p.resolve().is_relative_to(source.resolve())
            p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(z.read(name))
    options=['--clang','/opt/homebrew/Cellar/llvm/20.1.2/bin/clang',
        '--dlltool','/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-dlltool',
        '--linker','/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link',
        '--linker-library-path','/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib']

    def rebuild(arch):
        artifacts={}
        for label,tool,extra,filename in (
            ('build-r2','build_twain_native_pipeline_lab.py',['--real-dsm-client'],None),
            ('capture','build_capture_win32.py',[],'m1136_twain_capture_partial.ds'),
            ('unbound','build_twain_win32.py',[],'m1136_twain_partial.ds')):
            original=HERE/(label+'-'+arch);dest=work/('rebuild-'+label+'-'+arch)
            r=subprocess.run([sys.executable,str(source/'tools'/tool),'--arch',arch,*extra,
                '--output',str(dest),*options],cwd=source,stdin=subprocess.DEVNULL,capture_output=True,timeout=180)
            (work/(label+'-'+arch+'.stdout')).write_bytes(r.stdout)
            (work/(label+'-'+arch+'.stderr')).write_bytes(r.stderr)
            assert not r.returncode and not r.stderr,(label,arch,r.stderr.decode())
            before=json.loads((original/'build-result.json').read_text());after=json.loads((dest/'build-result.json').read_text())
            assert before['sources']==after['sources']
            first=before['artifacts'] if filename is None else {filename:{k:before[k] for k in ('bytes','sha256')}}
            second=after['artifacts'] if filename is None else {filename:{k:after[k] for k in ('bytes','sha256')}}
            assert first==second
            for name,wanted in first.items():assert pin((dest/name).read_bytes())==wanted
            artifacts[label]=first
        return dict(arch=arch,artifacts=artifacts,byte_identical=True)

    with ThreadPoolExecutor(max_workers=2) as pool:
        builds=list(pool.map(rebuild,('x86','x64')))
    for name in names:assert (ROOT/name).read_bytes()==files[name]==(source/name).read_bytes(),name
    r=subprocess.run([sys.executable,'-s','-E','-B','-m','unittest','-v','test_twain_events'],cwd=source,stdin=subprocess.DEVNULL,capture_output=True,timeout=60)
    (work/'isolated-events.stdout').write_bytes(r.stdout);(work/'isolated-events.stderr').write_bytes(r.stderr)
    assert not r.returncode and not r.stdout and b'Ran 3 tests' in r.stderr and r.stderr.endswith(b'\nOK\n')
    result=dict(result='PASS-isolated-eight-PE-rebuild',source_archive=str(archive.relative_to(ROOT)),
        source_pin=pin(archive.read_bytes()),source_files=len(files),builds=builds,isolated_event_methods=3,rebuilt_PEs=8,
        PE_executions_by_delivery=0,physical_USB=False,installation=False,driver_complete=False)
    (HERE/'delivery-result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
