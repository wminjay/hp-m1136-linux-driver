"""Validate current document/device production core, oracles and memory guards."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
SOURCES=('driver_reimplementation/native/print_ddi.c','driver_reimplementation/native/print_document.c','test_print_ddi_cases.c','test_print_document_host.c')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output.resolve();out.mkdir(exist_ok=False)
    commands=[];results={}
    for mode,flags in (('optimized',['-O2']),('sanitized',['-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer'])):
        target=out/mode
        operations=[('compile',['cc','-std=c11','-Wall','-Wextra','-Werror','-fno-builtin',*flags,'-I'+str(ROOT/'driver_reimplementation/native'),*[str(ROOT/n) for n in SOURCES],'-o',str(target)]),
            ('run',[str(target),str(HERE.parent/'print-ddi-device/original-01/cases.bin'),str(HERE/'original-01/cases.bin')])]
        for action,argv in operations:
            r=subprocess.run(argv,capture_output=True,timeout=90);label=mode+'-'+action
            (out/(label+'.stdout')).write_bytes(r.stdout);(out/(label+'.stderr')).write_bytes(r.stderr)
            commands.append(dict(label=label,argv=argv,exit=r.returncode));(out/'commands.json').write_text(json.dumps(commands,indent=2)+'\n')
            assert not r.returncode,(label,r.stderr.decode(errors='replace'))
            if action=='run':results[mode]=json.loads(r.stdout)
    assert results['optimized']==results['sanitized']
    pins=SOURCES+('driver_reimplementation/native/print_ddi.h','driver_reimplementation/native/print_ddi_internal.h','test_print_ddi_cases.h')
    result=dict(result='passed-host-document-device',native=results,sources={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in pins},fixture_sha256=hashlib.sha256((HERE/'original-01/cases.bin').read_bytes()).hexdigest())
    (out/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))


if __name__=='__main__':main()
