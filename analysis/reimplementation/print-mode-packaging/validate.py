"""Validate complete original SU mode packaging and PDEV consumption."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
NATIVE=('print_packaging.c', 'print_packaging.h', 'print_context.c', 'print_context.h', 'print_mode.c', 'print_mode.h', 'print_devparams.c', 'print_devparams.h', 'print_parameters.c', 'print_parameters.h', 'print_ddi.c', 'print_ddi.h', 'print_ddi_internal.h', 'print_document.c')
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--fixture',type=Path,default=HERE/'original-03/cases.bin');a=p.parse_args();fixture=a.fixture.resolve();assert fixture.is_file();out=a.output.resolve();out.mkdir(exist_ok=False)
    paths={n:ROOT/'driver_reimplementation/native'/n for n in NATIVE};paths['test_print_packaging.c']=ROOT/'test_print_packaging.c'
    for n,path in paths.items():(out/n).write_bytes(path.read_bytes())
    native={};commands=[]
    for name,flags in (('optimized',['-O2']),('sanitized',['-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer'])):
        build=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-fno-builtin',*flags,'print_mode.c','print_parameters.c','print_devparams.c','print_context.c','print_ddi.c','print_document.c','print_packaging.c','test_print_packaging.c','-o',name]
        for label,argv in [('build-'+name,build),('run-'+name,[str(out/name),str(fixture)])]:
            r=subprocess.run(argv,cwd=out,capture_output=True,timeout=90);(out/(label+'.stdout')).write_bytes(r.stdout);(out/(label+'.stderr')).write_bytes(r.stderr);commands.append(dict(label=label,argv=argv,exit=r.returncode));(out/'commands.json').write_text(json.dumps(commands,indent=2)+'\n');assert r.returncode==0,(label,r.returncode,r.stderr.decode(errors='replace'))
        native[name]=json.loads(r.stdout)
    result=dict(result='passed',native=native,sources={n:hashlib.sha256(p.read_bytes()).hexdigest() for n,p in paths.items()},fixture_sha256=hashlib.sha256(fixture.read_bytes()).hexdigest(),Windows_native=False,configuration_provider_fixture=True)
    (out/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
if __name__=='__main__':main()
