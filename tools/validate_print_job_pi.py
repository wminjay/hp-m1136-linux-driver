"""Send only explicit source files and synthetic print fixtures to the lab Pi."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import shlex
import subprocess
import tarfile

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixture-run',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--jbig-abi',action='store_true')
    args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=False,exist_ok=False)
    fixture=args.fixture_run/'cases.bin';validation=json.loads((args.fixture_run/'validation.json').read_text())
    wanted=validation['fixture_pin']['sha256'] if args.jbig_abi else validation['fixture_sha256']
    assert hashlib.sha256(fixture.read_bytes()).hexdigest()==wanted
    native=('print_job.c','print_job.h','print_job_tables.h','print_jbig_internal.h')+(
        ('print_jbig_abi.c','print_jbig_abi.h') if args.jbig_abi else ())
    test=('test_print_jbig_cases.c','test_print_jbig_cases.h','test_print_jbig_memory.c','test_print_jbig_native.c') if args.jbig_abi else (
        'test_print_job_cases.c','test_print_job_cases.h','test_print_job_native.c')
    sources={n:ROOT/'driver_reimplementation/native'/n for n in native}
    sources.update({n:ROOT/n for n in test})
    sources['cases.bin']=fixture
    payload=io.BytesIO()
    with tarfile.open(fileobj=payload,mode='w') as archive:
        for n,p in sources.items():archive.add(p,arcname=n,recursive=False)
    code=(ROOT/'tools/validate_print_job_pi_remote.py').read_text()
    command=['/usr/bin/ssh','-o','BatchMode=yes','-o','ConnectTimeout=10','jamie@192.168.100.30',
        'python3 -c '+shlex.quote(code)+(' jbig' if args.jbig_abi else '')]
    p=subprocess.run(command,input=payload.getvalue(),capture_output=True,timeout=480)
    (out/'remote.stdout').write_bytes(p.stdout);(out/'remote.stderr').write_bytes(p.stderr)
    if p.returncode:raise RuntimeError((p.returncode,p.stderr.decode(errors='replace')[:1500]))
    result=json.loads(p.stdout)
    assert result['uid']!=0 and result['system']=='Linux' and result['machine'].startswith('arm')
    assert result['ELF']['class_byte']==1 and result['ELF']['machine']==40
    assert result['source_sha256']=={n:hashlib.sha256(p.read_bytes()).hexdigest() for n,p in sources.items()}
    assert all(r==validation['native']['optimized'] for r in result['native'].values())
    (out/'validation.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ('result','directory','uid','machine','compiler','ELF','native')}))


if __name__=='__main__':main()
