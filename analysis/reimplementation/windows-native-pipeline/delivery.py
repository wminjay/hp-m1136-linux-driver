"""Deliver source-only native test lab and independently rebuild all six PEs."""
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
    parser.add_argument('--x86-build',type=Path,required=True)
    parser.add_argument('--x64-build',type=Path,required=True)
    args=parser.parse_args()
    sys.path.insert(0,str(ROOT))
    from tools.build_twain_native_pipeline_lab import LAB, PRODUCTION_SOURCES
    work=HERE/'delivery-01';work.mkdir(mode=0o700,exist_ok=False)
    names={'driver_reimplementation/native/'+n for n in PRODUCTION_SOURCES}
    names.update(str(p.relative_to(ROOT)) for p in (ROOT/'driver_reimplementation/native').glob('*.h'))
    names.update(LAB)
    names.update(('tools/build_twain_native_pipeline_lab.py','tools/build_capture_win32.py',
        'analysis/reimplementation/windows-native-pipeline/REPORT.md'))
    license_name='driver_reimplementation/licenses/JBIG-GPL-2.0.txt'
    names.add(license_name)
    files={n:(ROOT/n).read_bytes() for n in sorted(names)}
    files['COPYING']=files[license_name]
    files['README.md']=b'Synthetic Windows TWAIN test lab, not an installable driver. The production frontend, scanner protocol, async/stream workers and DSM loader are compiled unchanged. USB is an in-memory peer; TWAIN_32.DLL is a test notification sink. Never install or copy these fixtures into system locations. Native x64 results and exclusions: analysis/reimplementation/windows-native-pipeline/REPORT.md. Cross-build using tools/build_twain_native_pipeline_lab.py with explicit --arch, --output, --clang, --dlltool, --linker and optional --linker-library-path. No Microsoft binaries are included.\n'
    files['SOURCE-PINS.json']=(json.dumps({n:pin(b) for n,b in files.items()},indent=2)+'\n').encode()
    archive=work/'m1136-native-pipeline-source.zip'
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
        original=getattr(args,arch+'_build')
        dest=work/('rebuild-'+arch)
        r=subprocess.run([sys.executable,str(source/'tools/build_twain_native_pipeline_lab.py'),
            '--arch',arch,'--output',str(dest),*options],cwd=source,
            stdin=subprocess.DEVNULL,capture_output=True,timeout=180)
        (work/(arch+'.stdout')).write_bytes(r.stdout);(work/(arch+'.stderr')).write_bytes(r.stderr)
        assert not r.returncode and not r.stderr,(arch,r.stderr.decode())
        before=json.loads((original/'build-result.json').read_text())
        after=json.loads((dest/'build-result.json').read_text())
        assert before['sources']==after['sources'] and before['artifacts']==after['artifacts']
        for name,wanted in before['artifacts'].items():assert pin((dest/name).read_bytes())==wanted
        return dict(arch=arch,artifacts=after['artifacts'],byte_identical=True)

    with ThreadPoolExecutor(max_workers=2) as pool:
        builds=list(pool.map(rebuild,('x86','x64')))
    for name in names:assert (ROOT/name).read_bytes()==files[name]==(source/name).read_bytes(),name
    result=dict(result='PASS-isolated-six-PE-rebuild',source_archive=str(archive.relative_to(ROOT)),
        source_pin=pin(archive.read_bytes()),source_files=len(files),builds=builds,
        PE_executions_by_delivery=0,physical_USB=False,installation=False,driver_complete=False)
    (HERE/'delivery-result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
