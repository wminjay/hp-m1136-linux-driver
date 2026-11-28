"""Ordinary-user Pi runner: compile/read synthetic fixtures in a new /tmp dir."""
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile


def main():
    if os.geteuid() == 0:
        raise RuntimeError('Run the synthetic printing test as an ordinary user')
    jbig=sys.argv[1:]==['jbig']
    if sys.argv[1:] and not jbig:raise ValueError('Unknown fixture profile')
    names={'print_job.c','print_job.h','print_job_tables.h','print_jbig_internal.h','cases.bin'}
    names.update(('print_jbig_abi.c','print_jbig_abi.h','test_print_jbig_cases.c','test_print_jbig_cases.h',
                  'test_print_jbig_memory.c','test_print_jbig_native.c') if jbig else (
                  'test_print_job_cases.c','test_print_job_cases.h','test_print_job_native.c'))
    work=Path(tempfile.mkdtemp(prefix='m1136-native-print-',dir='/tmp'));seen=set();size=0
    with tarfile.open(fileobj=sys.stdin.buffer,mode='r|') as archive:
        for member in archive:
            if member.name not in names or member.name in seen or not member.isfile() or member.size>32*1024*1024:
                raise ValueError('Unexpected synthetic payload entry')
            size+=member.size
            if size>40*1024*1024:raise ValueError('Payload budget')
            with archive.extractfile(member) as source, (work/member.name).open('xb') as target:
                shutil.copyfileobj(source,target)
            seen.add(member.name)
    if seen!=names:raise ValueError('Incomplete payload')
    compiler=shutil.which('cc')
    if not compiler:raise RuntimeError('C compiler missing')
    records=[]
    def run(label,argv):
        p=subprocess.run(argv,cwd=work,stdin=subprocess.DEVNULL,capture_output=True,timeout=180)
        (work/(label+'.stdout')).write_bytes(p.stdout);(work/(label+'.stderr')).write_bytes(p.stderr)
        records.append(dict(label=label,argv=argv,exit=p.returncode,stdout=p.stdout.decode(errors='replace'),stderr=p.stderr.decode(errors='replace')))
        if p.returncode:raise RuntimeError((label,p.returncode,p.stderr.decode(errors='replace')[:1500]))
        return p.stdout
    version=run('compiler-version',[compiler,'--version']).decode().splitlines()[0]
    results={}
    for name,opt in (('unoptimized','-O0'),('optimized','-O2')):
        sources=['print_job.c',*(['print_jbig_abi.c','test_print_jbig_cases.c','test_print_jbig_memory.c','test_print_jbig_native.c'] if jbig else [
            'test_print_job_cases.c','test_print_job_native.c'])]
        run('build-'+name,[compiler,'-std=c11','-Wall','-Wextra','-Werror','-fno-builtin','-I.',opt,*sources,'-o','native-'+name])
        results[name]=json.loads(run('run-'+name,[str(work/('native-'+name)),str(work/'cases.bin')]))
    binary=(work/'native-optimized').read_bytes()
    result=dict(result='passed',directory=str(work),uid=os.getuid(),machine=platform.machine(),
        system=platform.system(),compiler=version,synthetic_only=True,printer_IO=False,
        source_sha256={n:hashlib.sha256((work/n).read_bytes()).hexdigest() for n in sorted(names)},
        ELF=dict(magic=binary[:4].hex(),class_byte=binary[4],machine=int.from_bytes(binary[18:20],'little'),
                 sha256=hashlib.sha256(binary).hexdigest()),native=results,commands=records)
    (work/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))


if __name__=='__main__':main()
