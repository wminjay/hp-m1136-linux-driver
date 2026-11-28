"""Run current portable PDEV source against original observations and guards."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output.resolve();out.mkdir(exist_ok=False)
    fixture=HERE/'original-01/cases.bin';commands=[];native={}
    sources=[ROOT/'driver_reimplementation/native/print_ddi.c',ROOT/'test_print_ddi_cases.c',ROOT/'test_print_ddi_host.c']
    def run(label,cmd):
        cmd=list(map(str,cmd));r=subprocess.run(cmd,capture_output=True,timeout=90)
        (out/(label+'.stdout')).write_bytes(r.stdout);(out/(label+'.stderr')).write_bytes(r.stderr)
        commands.append(dict(label=label,argv=cmd,exit=r.returncode));(out/'commands.json').write_text(json.dumps(commands,indent=2)+'\n')
        assert not r.returncode,(label,r.stderr.decode(errors='replace'));return r.stdout
    for name,flags in (('optimized',['-O2']),('sanitized',['-O1','-g','-fno-omit-frame-pointer','-fsanitize=address,undefined'])):
        executable=out/name;run('compile-'+name,['cc','-std=c11','-Wall','-Wextra','-Werror','-fno-builtin',*flags,'-I'+str(ROOT/'driver_reimplementation/native'),*sources,'-o',executable])
        native[name]=json.loads(run('run-'+name,[executable,fixture]))
    assert native['optimized']==native['sanitized']==dict(result='passed',oracle_cases=160,scenarios=113,allocations=566,bitmaps=1302,palettes=186,guard_checks=566)
    pins=sources+[ROOT/'driver_reimplementation/native/print_ddi.h',ROOT/'driver_reimplementation/native/print_ddi_internal.h',ROOT/'test_print_ddi_cases.h']
    result=dict(native=native,fixture_sha256=hashlib.sha256(fixture.read_bytes()).hexdigest(),source_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in pins})
    (out/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))


if __name__=='__main__':main()
