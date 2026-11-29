"""Snapshot and run independent parameter core against original observations."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
NATIVE=['print_parameters.c','print_parameters.h','print_ddi.c','print_ddi.h','print_ddi_internal.h','print_document.c']

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output.resolve();out.mkdir(exist_ok=False)
    sources={n:ROOT/'driver_reimplementation/native'/n for n in NATIVE};sources['test_print_parameters.c']=ROOT/'test_print_parameters.c'
    pins={}
    for n,source in sources.items():shutil.copyfile(source,out/n);pins[n]=hashlib.sha256((out/n).read_bytes()).hexdigest()
    fixture=HERE/'original-04/cases.bin';results={};commands=[]
    for name,options in [('optimized',['-O2']),('sanitized',['-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer'])]:
        cmd=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-fno-builtin',*options,'print_parameters.c','print_ddi.c','print_document.c','test_print_parameters.c','-I.','-o',name]
        for label,argv in [('build-'+name,cmd),('run-'+name,[str(out/name),str(fixture)])]:
            r=subprocess.run(argv,cwd=out,capture_output=True,timeout=120);(out/(label+'.stdout')).write_bytes(r.stdout);(out/(label+'.stderr')).write_bytes(r.stderr)
            commands.append(dict(label=label,argv=argv,exit=r.returncode));(out/'commands.json').write_text(json.dumps(commands,indent=2)+'\n')
            assert r.returncode==0,(label,r.returncode,r.stderr.decode(errors='replace'))
        results[name]=json.loads(r.stdout)
    result=dict(result='passed',sources=pins,fixture_sha256=hashlib.sha256(fixture.read_bytes()).hexdigest(),native=results)
    (out/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))

if __name__=='__main__':main()
