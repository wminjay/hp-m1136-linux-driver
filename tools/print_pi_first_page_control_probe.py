"""One new SSH for Pi models and an inert pidfd child, no device/service action."""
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

from tools.print_first_page_root_client import MODULES as ROOT_MODULES

ROOT=Path(__file__).resolve().parents[1]
PI_MODULES=('tools.test_print_first_page_control','tools.test_print_first_page_window','tools.test_print_first_page_issue')
LOCAL_MODULES=(*PI_MODULES,'tools.test_print_cups_policy_metadata','tools.test_print_first_page_live_status',
    'tools.test_print_first_page_authority','tools.test_print_runtime_text','tools.test_print_first_page_prelaunch',
    'tools.test_print_first_page_registry','tools.test_print_first_page_transaction','tools.test_print_transport_outcome',
    'tools.test_print_maintenance_http','tools.test_print_maintenance_ipp','tools.test_print_maintenance_scanner')
EXTRAS=('tools.print_first_page_control','tools.print_first_page_root_client','tools.print_first_page_provision',
    'tools.test_print_first_page_provision','tools.test_print_first_page_inputs','tools.test_print_native_receipts','tools.test_print_transport_outcome',
    'driver_reimplementation.print_first_page_prelaunch','driver_reimplementation.print_first_page_registry',
    'driver_reimplementation.print_first_page_scope','driver_reimplementation.print_first_page_authority','driver_reimplementation.print_runtime_text')
BASE=Path('analysis/reimplementation/print-usb/pi-v2-build/20261114-052202-412301/remote-evidence-reviewed/build-evidence')
ASSETS=Path('analysis/reimplementation/print-usb/first-paper/20261115-042641/candidate/bundle')


def main():
    os.umask(0o077);resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=ROOT/'analysis/reimplementation/print-usb/first-page-control'/stamp
    work.mkdir(mode=0o700,parents=True,exist_ok=False)
    paths=[Path(n.replace('.','/')+'.py') for n in dict.fromkeys((*ROOT_MODULES,*EXTRAS,*PI_MODULES))]
    paths.extend((BASE/'report.json',BASE/'example-complete.stdout',BASE/'example-complete.stderr',
                  BASE/'example-complete/bundle/plan.bin',ASSETS/'manifest.json',ASSETS/'offline-only.job',Path('tools/fixtures/print-parent-d.stat')))
    paths.extend(p.relative_to(ROOT) for p in (ROOT/BASE/'example-complete/registry').glob('*.pjt'))
    source={str(p):(ROOT/p).read_bytes() for p in paths}
    source['tools/print_first_page_control_remote.py']=(ROOT/'tools/print_first_page_control_remote.py').read_bytes()
    for name,data in source.items():
        dest=work/'source'/name;dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True);dest.write_bytes(data)
    for label,flags in (('local-regression',()),('local-optimized',('-O',))):
        tested=subprocess.run((sys.executable,*flags,'-B','-m','unittest','-q',*LOCAL_MODULES),cwd=ROOT,
                             stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        (work/(label+'.stdout')).write_bytes(tested.stdout);(work/(label+'.stderr')).write_bytes(tested.stderr)
        if tested.returncode:raise RuntimeError('local qualification failed: '+str(work))
    if any((ROOT/name).read_bytes()!=data for name,data in source.items()):raise ValueError('source changed')
    payload=('FILES='+repr({n:base64.b64encode(data).decode() for n,data in source.items()})+
             '\nALLOWED_FILES='+repr(tuple(source))+'\nRUN_NAME='+repr('first-page-control-'+stamp)+
             '\nMODULES='+repr(PI_MODULES)+'\n').encode()+source['tools/print_first_page_control_remote.py']
    (work/'probe.py').write_bytes(payload)
    options=('BatchMode=yes','StrictHostKeyChecking=yes','UpdateHostKeys=no',
        'UserKnownHostsFile=/Users/jamie/.ssh/known_hosts','GlobalKnownHostsFile=/dev/null','ConnectionAttempts=1','ConnectTimeout=8',
        'ForwardAgent=no','ForwardX11=no','ClearAllForwardings=yes','PermitLocalCommand=no','IdentityAgent=none','IdentitiesOnly=yes',
        'PreferredAuthentications=publickey','PasswordAuthentication=no','KbdInteractiveAuthentication=no','ControlMaster=no',
        'ControlPath=none','ControlPersist=no','ProxyCommand=none','ProxyJump=none','ServerAliveInterval=10','ServerAliveCountMax=2')
    argv=('/usr/bin/ssh','-F','/dev/null','-T',*(v for opt in options for v in ('-o',opt)),
          '-i','/Users/jamie/.ssh/id_ed25519','jamie@192.168.100.30',
          'cd / && umask 077 && ulimit -c 0 && exec /usr/bin/env -i PATH=/usr/bin:/bin LANG=C LC_ALL=C /usr/bin/python3.11 -I -S -B -')
    def save(name,value):
        with (work/name).open('x') as stream:
            json.dump(value,stream,indent=2,ensure_ascii=False);stream.write('\n');stream.flush();os.fsync(stream.fileno())
    save('ssh-intent.json',dict(user_instruction='可以直接上pi进行测试',scope='temp-root model tests, public unit metadata, readonly formal root, one owned inert pidfd child',
        payload_sha256=hashlib.sha256(payload).hexdigest(),files={n:hashlib.sha256(d).hexdigest() for n,d in source.items()},argv=argv))
    child=None;rc=None;start=time.monotonic()
    try:
        with (work/'probe.py').open('rb') as inp,(work/'ssh.stdout').open('xb') as out,(work/'ssh.stderr').open('xb') as err:
            try:
                child=subprocess.Popen(argv,stdin=inp,stdout=out,stderr=err,close_fds=True,
                    env={'PATH':'/usr/bin:/bin','HOME':'/Users/jamie','LANG':'C','LC_ALL':'C'})
                save('ssh-started.json',dict(pid=child.pid))
            finally:
                if child is not None:rc=child.wait()
                for stream in (out,err):stream.flush();os.fsync(stream.fileno())
    finally:
        result=dict(evidence=str(work),ssh_wait=rc,seconds=time.monotonic()-start)
        for name in ('ssh.stdout','ssh.stderr'):
            if (work/name).exists():
                data=(work/name).read_bytes();result[name]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        save('ssh-result.json',result);print(json.dumps(result,indent=2),flush=True)
    return 0 if rc==0 else 1


if __name__=='__main__':raise SystemExit(main())
