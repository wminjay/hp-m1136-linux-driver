"""Isolate the receiver source and reproduce both Windows architectures."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
FILES=tuple('driver_reimplementation/native/'+n for n in ('print_zimf.c','print_zimf.h','print_zimf_memory.c','print_document.c','print_ddi.h','print_ddi_internal.h','print_sha256.h'))+(
    'test_print_zimf_cases.c','test_print_zimf_cases.h','test_print_zimf_host.c','test_print_zimf_windows.c','tools/build_print_zimf_win32.py','driver_reimplementation/licenses/JBIG-GPL-2.0.txt')


def pin(data):return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('output','clang','dlltool','linker'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--linker-library-path');a=p.parse_args();out=a.output.resolve();out.mkdir(exist_ok=False)
    payload={n:(ROOT/n).read_bytes() for n in FILES};payload['cases.bin']=(HERE/'original-01/cases.bin').read_bytes()
    payload['README.md']=b'''# Independent ZIMF receiving core

GPL-2.0-or-later. No HP DLL, Windows SDK/WDK, VM, or user image is included.
The synthetic fixture contains original framing observations and tag results.

```
cc -std=c11 -O2 -Wall -Wextra -Werror -fno-builtin -Idriver_reimplementation/native driver_reimplementation/native/print_zimf.c driver_reimplementation/native/print_document.c test_print_zimf_cases.c test_print_zimf_host.c -o model
./model cases.bin
python3 tools/build_print_zimf_win32.py --output build-x64 --arch x64 --clang /path/clang --dlltool /path/llvm-dlltool --linker /path/lld-link
```

Repeat with a new directory and --arch x86. macOS lld may require
--linker-library-path. Place cases.bin beside the Windows DLL/EXE to test.

The twelve pz_* functions implement a receiving component, not the original
Imf exports or a complete graphics driver. Generic records, raw source pixels
and parameter blocks are preserved. No rendering, FED, quantization, default
settings, ZJS mapping, spooler, printer I/O or installation is provided.
The document bridge runs the production serializer with synthetic surfaces and
an explicit receiving callback. It does not register a GDI device.
'''
    manifest={n:pin(data) for n,data in sorted(payload.items())};payload['manifest.json']=(json.dumps(manifest,indent=2)+'\n').encode()
    buffer=io.BytesIO()
    with tarfile.open(fileobj=buffer,mode='w:gz') as archive:
        for n,data in sorted(payload.items()):
            member=tarfile.TarInfo(n);member.size=len(data);member.mode=0o644;archive.addfile(member,io.BytesIO(data))
    bundle=out/'m1136-zimf-source.tar.gz';bundle.write_bytes(buffer.getvalue());source=out/'source';source.mkdir()
    with tarfile.open(bundle,'r:gz') as archive:
        for m in archive.getmembers():
            assert m.isfile() and not Path(m.name).is_absolute() and '..' not in Path(m.name).parts
            data=archive.extractfile(m).read();assert data==payload[m.name];p=source/m.name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
    builds=[]
    for arch in ('x86','x64'):
        target=out/('reproduced-'+arch);argv=['python3',str(source/'tools/build_print_zimf_win32.py'),'--arch',arch,'--output',str(target),'--clang',str(a.clang),'--dlltool',str(a.dlltool),'--linker',str(a.linker)]
        if a.linker_library_path:argv+=['--linker-library-path',a.linker_library_path]
        r=subprocess.run(argv,capture_output=True,timeout=90);(out/(arch+'.stdout')).write_bytes(r.stdout);(out/(arch+'.stderr')).write_bytes(r.stderr);assert not r.returncode,r.stderr
        reference=HERE/('x86-final-02' if arch=='x86' else 'x64-final')
        actual=json.loads((target/'build-result.json').read_text());expected=json.loads((reference/'build-result.json').read_text());assert actual==expected
        for n,wanted in actual['artifacts'].items():assert pin((target/n).read_bytes())==wanted and (target/n).read_bytes()==(reference/n).read_bytes()
        builds.append(actual)
    result=dict(result='passed-isolated-source-rebuild',members=manifest,bundle=pin(bundle.read_bytes()),builds=builds,original_binaries=False,full_driver=False)
    (out/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(result=result['result'],bundle=result['bundle'],PE_files=4)))


if __name__=='__main__':main()
