"""Build the complete GC context path from a source-only isolated archive."""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
NAMES=['driver_reimplementation/native/'+n for n in ('print_mode.c','print_mode.h','print_parameters.c','print_parameters.h','print_devparams.c','print_devparams.h','print_context.c','print_context.h','print_ddi.c','print_ddi.h','print_ddi_internal.h','print_document.c')]+['test_print_context.c','driver_reimplementation/licenses/JBIG-GPL-2.0.txt']
def pin(b):return dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output.resolve();out.mkdir(exist_ok=False)
    data={n:(ROOT/n).read_bytes() for n in NAMES};data['cases.bin']=(HERE/'original-02/cases.bin').read_bytes()
    data['README.md']=b'''# Independent GC context computation

GPL-2.0-or-later. Source and synthetic reference data only.
Run the complete context constructor, compare original A private-prefix and
744-byte image before/after, then consume computed geometry with the unchanged
PDEV parser using an explicitly converted and packaged W test carrier. The
carrier header conversion is synthetic, not the original GC packaging wrapper.
Configuration, resources and OS services are explicit fixtures. Pointer words
are reference tokens; this is not a native GC object/export ABI or full driver.
No acquired DLLs, SDK, user image or device access.

cc -std=c11 -Wall -Wextra -Werror -O2 -fno-builtin -Idriver_reimplementation/native driver_reimplementation/native/print_mode.c driver_reimplementation/native/print_parameters.c driver_reimplementation/native/print_devparams.c driver_reimplementation/native/print_context.c driver_reimplementation/native/print_ddi.c driver_reimplementation/native/print_document.c test_print_context.c -o test-parameters
./test-parameters cases.bin
'''
    members={n:pin(b) for n,b in data.items()};data['manifest.json']=(json.dumps(members,indent=2)+'\n').encode();buffer=io.BytesIO()
    with gzip.GzipFile(fileobj=buffer,mode='wb',mtime=0) as zipped:
        with tarfile.open(fileobj=zipped,mode='w') as archive:
            for name,payload in sorted(data.items()):
                member=tarfile.TarInfo(name);member.size=len(payload);member.mode=0o644;archive.addfile(member,io.BytesIO(payload))
    bundle=buffer.getvalue();(out/'m1136-context-source.tar.gz').write_bytes(bundle);source=out/'source';source.mkdir()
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
