"""Prepare one exact first-page package and deploy/review it without execution."""
import argparse
import base64
import datetime
import hashlib
import json
import os
from pathlib import Path
import resource
import secrets
import subprocess
import sys
import time

from tools import print_first_page_entry as entry
from tools.print_pi_first_page_control_probe import LOCAL_MODULES

ROOT=Path(__file__).resolve().parents[1]
SSH_OPTIONS=('BatchMode=yes','StrictHostKeyChecking=yes','UpdateHostKeys=no',
    'UserKnownHostsFile=/Users/jamie/.ssh/known_hosts','GlobalKnownHostsFile=/dev/null','ConnectionAttempts=1','ConnectTimeout=8',
    'ForwardAgent=no','ForwardX11=no','ClearAllForwardings=yes','PermitLocalCommand=no','IdentityAgent=none','IdentitiesOnly=yes',
    'PreferredAuthentications=publickey','PasswordAuthentication=no','KbdInteractiveAuthentication=no','ControlMaster=no',
    'ControlPath=none','ControlPersist=no','ProxyCommand=none','ProxyJump=none','ServerAliveInterval=10','ServerAliveCountMax=2')
SSH=('/usr/bin/ssh','-F','/dev/null','-T',*(v for opt in SSH_OPTIONS for v in ('-o',opt)),
    '-i','/Users/jamie/.ssh/id_ed25519','jamie@192.168.100.30',
    'cd / && umask 077 && ulimit -c 0 && exec /usr/bin/env -i PATH=/usr/bin:/bin LANG=C LC_ALL=C /usr/bin/python3.11 -I -S -B -')


def sha(data):return hashlib.sha256(data).hexdigest()


def save(work,name,value):
    with (work/name).open('x') as stream:
        json.dump(value,stream,indent=2,ensure_ascii=False);stream.write('\n');stream.flush();os.fsync(stream.fileno())


def exchange(work,program,*,scope):
    """One fixed SSH, owned and waited even if local receipt writing fails."""
    with (work/'remote.py').open('xb') as stream:stream.write(program);stream.flush();os.fsync(stream.fileno())
    save(work,'ssh-intent.json',dict(user_instruction='pi你可以任意操作',scope=scope,payload_sha256=sha(program),argv=SSH))
    child=None;rc=None;start=time.monotonic()
    try:
        with (work/'remote.py').open('rb') as inp,(work/'ssh.stdout').open('xb') as out,(work/'ssh.stderr').open('xb') as err:
            try:
                child=subprocess.Popen(SSH,stdin=inp,stdout=out,stderr=err,close_fds=True,
                    env={'PATH':'/usr/bin:/bin','HOME':'/Users/jamie','LANG':'C','LC_ALL':'C'})
                save(work,'ssh-started.json',dict(pid=child.pid))
            finally:
                if child is not None:
                    try:rc=child.wait()
                    except BaseException:
                        rc=child.wait();raise
                for stream in (out,err):stream.flush();os.fsync(stream.fileno())
    finally:
        result=dict(evidence=str(work),ssh_wait=rc,seconds=time.monotonic()-start)
        for name in ('ssh.stdout','ssh.stderr'):
            if (work/name).exists():
                data=(work/name).read_bytes();result[name]=dict(bytes=len(data),sha256=sha(data))
        save(work,'ssh-result.json',result);print(json.dumps(result,indent=2),flush=True)
    return rc


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--address',required=True,type=int);parser.add_argument('--registry-dev',required=True,type=int)
    parser.add_argument('--registry-ino',required=True,type=int)
    args=parser.parse_args();os.umask(0o077);resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=ROOT/'analysis/reimplementation/print-usb/first-page-run-prep'/stamp;work.mkdir(mode=0o700,parents=True,exist_ok=False)
    files={name.replace('.','/')+'.py':(ROOT/(name.replace('.','/')+'.py')).read_bytes() for name in entry.SOURCES}
    files['scope.json']=entry.control.scope_policy.make_scope(current_address=args.address,registry_dev=args.registry_dev,registry_ino=args.registry_ino)
    files['root-payload.json']=entry.client.payload_from_sources({n:files[n.replace('.','/')+'.py'] for n in entry.client.MODULES})
    assets=ROOT/'analysis/reimplementation/print-usb/first-paper/20261115-042641/candidate/bundle'
    for name in ('manifest.json','offline-only.job'):files['page/'+name]=(assets/name).read_bytes()
    manifest=entry.package_manifest(files);pin=sha(manifest)
    for name,data in {**files,'package.json':manifest}.items():
        path=work/'package'/name;path.parent.mkdir(mode=0o700,parents=True,exist_ok=True);path.write_bytes(data);path.chmod(0o400)
    for label,flags in (('local-regression',()),('local-optimized',('-O',))):
        tested=subprocess.run((sys.executable,*flags,'-B','-m','unittest','-q',*LOCAL_MODULES,'tools.test_print_first_page_entry'),cwd=ROOT,
            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        (work/(label+'.stdout')).write_bytes(tested.stdout);(work/(label+'.stderr')).write_bytes(tested.stderr)
        if tested.returncode:raise RuntimeError('local qualification failed: '+str(work))
    if any((ROOT/name).read_bytes()!=data for name,data in files.items() if name.endswith('.py')):raise ValueError('source changed')
    run_name='first-page-package-'+stamp
    remote=(ROOT/'tools/print_first_page_deploy_remote.py').read_bytes()
    (work/'deploy-template.py').write_bytes(remote)
    program=('FILES='+repr({n:base64.b64encode(d).decode() for n,d in files.items()})+'\nMANIFEST='+repr(manifest)+
        '\nPACKAGE_SHA256='+repr(pin)+'\nRUN_NAME='+repr(run_name)+'\n').encode()+remote
    save(work,'package-summary.json',dict(package_sha256=pin,source_files=len(entry.SOURCES),files=len(files),
        root_payload_sha256=sha(files['root-payload.json']),scope_sha256=sha(files['scope.json']),
        remote_directory='/home/jamie/m1136-driver-builds/'+run_name,execute_called=False,backend_sha256=entry.control.scope_policy.BACKEND,
        manifest_sha256=entry.control.page.MANIFEST,job_sha256=entry.control.page.JOB,job_bytes=2807))
    return 0 if exchange(work,program,scope='ordinary-user source upload and read-only first-page package review; no controller/root/USB')==0 else 1


if __name__=='__main__':raise SystemExit(main())
