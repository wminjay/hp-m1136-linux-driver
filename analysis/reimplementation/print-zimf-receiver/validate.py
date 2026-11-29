"""Build/run the receiver, original observations and production document bridge."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
NATIVE=('print_zimf.c','print_zimf.h','print_document.c','print_ddi.h','print_ddi_internal.h','print_sha256.h')
TEST=('test_print_zimf_cases.c','test_print_zimf_cases.h','test_print_zimf_host.c')
EXPECTED=dict(result='passed',documents=10,streams=48,records=2298,rasters=256,tags=46,bridges=7,bridge_pages=29,rejections=927,contracts=20,guards=4164)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output.resolve();out.mkdir(exist_ok=False)
    sources={n:ROOT/'driver_reimplementation/native'/n for n in NATIVE};sources.update({n:ROOT/n for n in TEST})
    for n,path in sources.items():(out/n).write_bytes(path.read_bytes())
    commands=[];native={}
    for mode,flags in (('optimized',['-O2']),('sanitized',['-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer'])):
        for action,argv in [('compile',['cc','-std=c11','-Wall','-Wextra','-Werror','-fno-builtin',*flags,'print_zimf.c','print_document.c','test_print_zimf_cases.c','test_print_zimf_host.c','-o',mode]),('run',[str(out/mode),str(HERE/'original-01/cases.bin')])]:
            r=subprocess.run(argv,cwd=out,capture_output=True,timeout=90);label=mode+'-'+action
            (out/(label+'.stdout')).write_bytes(r.stdout);(out/(label+'.stderr')).write_bytes(r.stderr)
            commands.append(dict(label=label,argv=argv,exit=r.returncode));(out/'commands.json').write_text(json.dumps(commands,indent=2)+'\n')
            assert not r.returncode,(label,r.stderr.decode(errors='replace'))
            if action=='run':native[mode]=json.loads(r.stdout);assert native[mode]==EXPECTED
    result=dict(result='passed',native=native,sources={n:hashlib.sha256(p.read_bytes()).hexdigest() for n,p in sources.items()},fixture_sha256=hashlib.sha256((HERE/'original-01/cases.bin').read_bytes()).hexdigest())
    (out/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))


if __name__=='__main__':main()
