"""Build the complete GC standard defaults and context chain from a source-only isolated archive."""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
NAMES=['driver_reimplementation/native/print_defaults.c', 'driver_reimplementation/native/print_defaults.h', 'driver_reimplementation/native/print_parameters.c', 'driver_reimplementation/native/print_parameters.h', 'driver_reimplementation/native/print_mode.c', 'driver_reimplementation/native/print_mode.h', 'driver_reimplementation/native/print_devparams.c', 'driver_reimplementation/native/print_devparams.h', 'driver_reimplementation/native/print_context.c', 'driver_reimplementation/native/print_context.h', 'test_print_defaults.c', 'driver_reimplementation/licenses/JBIG-GPL-2.0.txt']
def pin(b):return dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output.resolve();out.mkdir(exist_ok=False)
    data={n:(ROOT/n).read_bytes() for n in NAMES};data['cases.bin']=(HERE/'original-02/cases.bin').read_bytes()
    data['README.md']=b'''# Independent M1136 GC standard defaults

GPL-2.0-or-later. Source and synthetic reference data only. Configuration,
resource/OS/file-version/TLS services are explicit reference fixtures.
The implementation computes both profile passes, paper slots, unsigned hex and
field lists, SD defaults, timeouts and physical dimensions, then compares full
images. Selected zero-initialized modern A inputs also run the unchanged
context/validation/SD-parameter cores against the full original sequence.
No acquired DLLs, SDK, user data or device access. This is not the original
GC object/export ABI, W wrapper, configuration loader, renderer or full driver.

cc -std=c11 -Wall -Wextra -Werror -O2 -fno-builtin -Idriver_reimplementation/native driver_reimplementation/native/print_defaults.c driver_reimplementation/native/print_parameters.c driver_reimplementation/native/print_mode.c driver_reimplementation/native/print_devparams.c driver_reimplementation/native/print_context.c test_print_defaults.c -o test-parameters
./test-parameters cases.bin
'''
    members={n:pin(b) for n,b in data.items()};data['manifest.json']=(json.dumps(members,indent=2)+'\n').encode();buffer=io.BytesIO()
    with gzip.GzipFile(fileobj=buffer,mode='wb',mtime=0) as zipped:
        with tarfile.open(fileobj=zipped,mode='w') as archive:
            for name,payload in sorted(data.items()):
                member=tarfile.TarInfo(name);member.size=len(payload);member.mode=0o644;archive.addfile(member,io.BytesIO(payload))
    bundle=buffer.getvalue();(out/'m1136-defaults-source.tar.gz').write_bytes(bundle);source=out/'source';source.mkdir()
    with tarfile.open(fileobj=io.BytesIO(bundle),mode='r:gz') as archive:
        for m in archive.getmembers():
            assert m.isfile() and not Path(m.name).is_absolute() and '..' not in Path(m.name).parts
            path=source/m.name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(archive.extractfile(m).read())
    commands=[]
    for label,cmd in [('build',['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-fno-builtin','-Idriver_reimplementation/native',*[n for n in NAMES if n.endswith('.c')],'-o','test-parameters']),('run',['./test-parameters','cases.bin'])]:
        r=subprocess.run(cmd,cwd=source,capture_output=True,timeout=90);(out/(label+'.stdout')).write_bytes(r.stdout);(out/(label+'.stderr')).write_bytes(r.stderr)
        commands.append(dict(label=label,argv=cmd,exit=r.returncode));(out/'commands.json').write_text(json.dumps(commands,indent=2)+'\n');assert r.returncode==0,(label,r.stderr)
    result=dict(result='passed-isolated-source-build',members=members,bundle=pin(bundle),native=json.loads(r.stdout),original_binaries=False,Windows_native=False,full_driver=False)
    (out/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
if __name__=='__main__':main()
