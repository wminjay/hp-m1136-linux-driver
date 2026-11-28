"""Prepare an independent source bundle and reproduce both Windows builds."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
FILES=tuple('driver_reimplementation/native/'+n for n in ('print_ddi.c','print_ddi.h','print_ddi_internal.h','print_ddi_win32.c'))+(
    'test_print_ddi_cases.c','test_print_ddi_cases.h','test_print_ddi_host.c','test_print_ddi_windows.c',
    'tools/build_print_ddi_win32.py','driver_reimplementation/licenses/JBIG-GPL-2.0.txt')


def pin(data):return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('output','clang','dlltool','linker'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--linker-library-path');a=p.parse_args();out=a.output.resolve();out.mkdir(exist_ok=False)
    payload={name:(ROOT/name).read_bytes() for name in FILES};payload['cases.bin']=(HERE/'original-01/cases.bin').read_bytes()
    payload['README.md']=('''# Partial printer device DDI source bundle

GPL-2.0-or-later. Includes independent C sources, build tool, synthetic DEVMODE
fixtures with observed public capability bytes, and the GPL license text.
No acquired HP DLL, Windows SDK/WDK implementation, VM, or captured document.

Portable core/failure model (does not call Windows GDI):
```
cc -std=c11 -O2 -Wall -Wextra -Werror -fno-builtin -Idriver_reimplementation/native driver_reimplementation/native/print_ddi.c test_print_ddi_cases.c test_print_ddi_host.c -o model
./model cases.bin
```

Windows cross-build, with paths to installed LLVM clang, llvm-dlltool and lld-link:
```
python3 tools/build_print_ddi_win32.py --output build-x64 --arch x64 --clang /path/clang --dlltool /path/llvm-dlltool --linker /path/lld-link
```
Repeat with a fresh output and --arch x86. On macOS a keg-only lld may require
--linker-library-path. Copy cases.bin beside the test EXE and DLL when testing.

This DLL has only six PDEV/surface entries and three named/ordinal exports.
It is not an installable/full driver. No StartDoc/SendPage, rendering pipeline,
INF, signed package or spooler validation is supplied. The Windows client uses
real Heap/GDI resources only for the explicitly reported native PDEV section;
the portable model uses fake GDI. Readback failure is reported, never counted
as native pixel verification. A real registered HDEV is not supplied.
''').encode()
    manifest={name:pin(data) for name,data in sorted(payload.items())};payload['manifest.json']=(json.dumps(manifest,indent=2)+'\n').encode()
    buffer=io.BytesIO()
    with tarfile.open(fileobj=buffer,mode='w:gz') as archive:
        for name,data in sorted(payload.items()):
            member=tarfile.TarInfo(name);member.size=len(data);member.mode=0o644;archive.addfile(member,io.BytesIO(data))
    bundle=out/'m1136-print-ddi-source.tar.gz';bundle.write_bytes(buffer.getvalue())
    isolated=out/'source';isolated.mkdir()
    with tarfile.open(bundle,'r:gz') as archive:
        for member in archive.getmembers():
            assert member.isfile() and not Path(member.name).is_absolute() and '..' not in Path(member.name).parts
            data=archive.extractfile(member).read();assert data==payload[member.name]
            destination=isolated/member.name;destination.parent.mkdir(parents=True,exist_ok=True);destination.write_bytes(data)
    runs=[]
    for arch,reference in (('x86','x86-final'),('x64','x64-final-04')):
        target=out/('reproduced-'+arch)
        argv=['python3',str(isolated/'tools/build_print_ddi_win32.py'),'--arch',arch,'--output',str(target),
              '--clang',str(a.clang),'--dlltool',str(a.dlltool),'--linker',str(a.linker)]
        if a.linker_library_path:argv+=['--linker-library-path',a.linker_library_path]
        r=subprocess.run(argv,capture_output=True,timeout=90)
        (out/(arch+'.stdout')).write_bytes(r.stdout);(out/(arch+'.stderr')).write_bytes(r.stderr);assert not r.returncode,r.stderr
        actual=json.loads((target/'build-result.json').read_text());expected=json.loads((HERE/reference/'build-result.json').read_text())
        assert actual==expected
        for name,wanted in expected['artifacts'].items():
            assert pin((target/name).read_bytes())==wanted and (target/name).read_bytes()==(HERE/reference/name).read_bytes()
        runs.append(dict(arch=arch,source_only_rebuild=True,artifacts=actual['artifacts']))
    result=dict(result='passed-isolated-source-rebuild',bundle=pin(bundle.read_bytes()),members=manifest,builds=runs,
        acquired_binaries=False,SDK_headers=False,full_driver=False)
    (out/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(result=result['result'],bundle=result['bundle'],PE_files=4)))


if __name__=='__main__':main()
