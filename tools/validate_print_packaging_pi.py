"""Build/run only synthetic SU mode-packaging and PDEV differential tests on the already authorized Pi account."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import shlex
import subprocess
import tarfile

ROOT=Path(__file__).resolve().parents[1]
REMOTE=r'''
import hashlib,io,json,os,platform,subprocess,sys,tarfile,tempfile
raw=sys.stdin.buffer.read(4*1024*1024+1)
if len(raw)>4*1024*1024:raise RuntimeError('oversized bundle')
work=tempfile.mkdtemp(prefix='m1136-print-packaging-');files={}
with tarfile.open(fileobj=io.BytesIO(raw),mode='r:') as archive:
    for m in archive.getmembers():
        if not m.isfile() or '/' in m.name or m.name in files:raise RuntimeError('invalid member')
        files[m.name]=archive.extractfile(m).read()
manifest=json.loads(files.pop('manifest.json'))
if set(files)!=set(manifest):raise RuntimeError('members do not match manifest')
for name,data in files.items():
    if hashlib.sha256(data).hexdigest()!=manifest[name]:raise RuntimeError('content mismatch')
    with open(os.path.join(work,name),'xb') as f:f.write(data)
version=subprocess.run(['gcc','--version'],capture_output=True,timeout=15)
open(os.path.join(work,'gcc-version.txt'),'wb').write(version.stdout+version.stderr)
result=dict(uid=os.getuid(),machine=platform.machine(),work=work,source_sha256=manifest,native={},commands=[])
outputs=['gcc-version.txt'];failed=False
if result['uid']!=1000 or result['machine']!='armv6l':failed=True;result['error']='unexpected Pi identity/layout'
if not failed:
    for optimization in ('O0','O2'):
        name='model-'+optimization
        commands=[('build-'+optimization,['gcc','-std=c11','-Wall','-Wextra','-Werror','-fno-builtin','-'+optimization,'print_mode.c','print_parameters.c','print_devparams.c','print_context.c','print_ddi.c','print_document.c','print_packaging.c','test_print_packaging.c','-o',name]),('run-'+optimization,['./'+name,'cases.bin'])]
        for label,argv in commands:
            r=subprocess.run(argv,cwd=work,capture_output=True,timeout=90)
            for suffix,data in (('stdout',r.stdout),('stderr',r.stderr)):
                path=label+'.'+suffix;open(os.path.join(work,path),'wb').write(data);outputs.append(path)
            result['commands'].append(dict(label=label,argv=argv,exit=r.returncode))
            if r.returncode:failed=True;break
            if label.startswith('run-'):result['native'][optimization]=json.loads(r.stdout)
        if failed:break
        binary=open(os.path.join(work,name),'rb').read()
        if binary[:4]!=b'\x7fELF' or binary[4]!=1 or int.from_bytes(binary[18:20],'little')!=40:raise RuntimeError('not ARM ELF32')
        outputs.append(name);result['ELF']=dict(class_byte=binary[4],machine=int.from_bytes(binary[18:20],'little'))
result['result']='failed' if failed else 'passed'
open(os.path.join(work,'validation.json'),'w').write(json.dumps(result,indent=2)+'\n');outputs.append('validation.json')
buffer=io.BytesIO()
with tarfile.open(fileobj=buffer,mode='w:') as archive:
    for name in outputs:archive.add(os.path.join(work,name),arcname=name,recursive=False)
sys.stdout.buffer.write(buffer.getvalue());sys.stdout.buffer.flush();sys.exit(1 if failed else 0)
'''


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--fixture',type=Path,required=True);p.add_argument('--target',default='jamie@192.168.100.30');a=p.parse_args();out=a.output.resolve();out.mkdir(exist_ok=False)
    sources={n:ROOT/'driver_reimplementation/native'/n for n in ('print_packaging.c', 'print_packaging.h', 'print_context.c', 'print_context.h', 'print_mode.c', 'print_mode.h', 'print_devparams.c', 'print_devparams.h', 'print_parameters.c', 'print_parameters.h', 'print_ddi.c', 'print_ddi.h', 'print_ddi_internal.h', 'print_document.c')}
    sources.update({n:ROOT/n for n in ('test_print_packaging.c',)});sources['cases.bin']=a.fixture
    payload={n:p.read_bytes() for n,p in sources.items()};manifest={n:hashlib.sha256(b).hexdigest() for n,b in payload.items()};payload['manifest.json']=(json.dumps(manifest,indent=2)+'\n').encode()
    buffer=io.BytesIO()
    with tarfile.open(fileobj=buffer,mode='w:') as archive:
        for name,data in payload.items():
            info=tarfile.TarInfo(name);info.size=len(data);info.mode=0o600;archive.addfile(info,io.BytesIO(data))
    raw=buffer.getvalue();(out/'source.tar').write_bytes(raw)
    cmd=['ssh','-o','BatchMode=yes','-o','ConnectTimeout=10','-o','StrictHostKeyChecking=yes',a.target,'python3 -c '+shlex.quote(REMOTE)]
    r=subprocess.run(cmd,input=raw,capture_output=True,timeout=210);(out/'remote-results.tar').write_bytes(r.stdout);(out/'ssh.stderr').write_bytes(r.stderr)
    (out/'ssh-result.json').write_text(json.dumps(dict(exit=r.returncode,target=a.target,source_bundle_sha256=hashlib.sha256(raw).hexdigest()),indent=2)+'\n')
    with tarfile.open(fileobj=io.BytesIO(r.stdout),mode='r:') as archive:
        for m in archive.getmembers():
            assert m.isfile() and '/' not in m.name and m.name not in ('.','..')
            (out/m.name).write_bytes(archive.extractfile(m).read())
    result=json.loads((out/'validation.json').read_text());print(json.dumps(result))
    assert not r.returncode and result['result']=='passed'


if __name__=='__main__':main()
