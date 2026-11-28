"""One SSH for the real fixed-page child: build, READY, measure, deny, wait.

Creates only private test roots. Does not issue approval, send a request, use
the formal registry, pause services, or perform device work. No retry/resume.
"""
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

ROOT=Path(__file__).resolve().parents[1]
PYTHON=('print_first_page_prelaunch','print_first_page_registry','print_native_plan','print_transaction','print_job',
        'print_render','print_zjs','print_jbig','print_jbig_tpb','print_jbig_at','print_jbig_tables',
        'print_first_page_authority','print_runtime_text')
NATIVE=('print_first_page_main.c','print_first_page_admission.c','print_first_page_admission.h',
        'print_first_page_authority.c','print_first_page_authority.h','print_first_page_transaction.c',
        'print_first_page_transaction.h','print_first_page_handoff.c','print_first_page_handoff.h',
        'print_first_page_inputs.c','print_first_page_inputs.h','print_usb_journal.c','print_usb_journal.h',
        'print_usb_linux.c','print_usb_linux.h','print_sha256.h')
ASSETS='analysis/reimplementation/print-usb/first-paper/20261115-042641/candidate/bundle/'
NAMES=(*(f'driver_reimplementation/{n}.py' for n in PYTHON),
       *(f'driver_reimplementation/native/{n}' for n in NATIVE),
       'tools/test_print_first_page_authority.py','tools/test_print_first_page_never_send.c',
       'tools/test_print_first_page_inputs.py','tools/print_first_page_arm_static.py',
       ASSETS+'manifest.json',ASSETS+'offline-only.job')


def main():
    os.umask(0o077); resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=ROOT/'analysis/reimplementation/print-usb/first-page-supervised'/stamp
    work.mkdir(mode=0o700,parents=True,exist_ok=False)
    source={name:(ROOT/name).read_bytes() for name in NAMES}
    for name,data in source.items():
        path=work/'source'/name; path.parent.mkdir(mode=0o700,parents=True,exist_ok=True); path.write_bytes(data)
    modules=('tools.test_print_first_page_authority','tools.test_print_runtime_text',
             'tools.test_print_first_page_transaction','tools.test_print_first_page_arm_static',
             'tools.test_print_first_page_prelaunch','tools.test_print_first_page_registry','tools.test_print_transport_outcome')
    for label,flags in (('local-regression',()),('local-optimized',('-O',))):
        tested=subprocess.run([sys.executable,*flags,'-B','-m','unittest','-q',*modules],cwd=ROOT,
                              stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        (work/(label+'.stdout')).write_bytes(tested.stdout); (work/(label+'.stderr')).write_bytes(tested.stderr)
        if tested.returncode: raise RuntimeError('qualification failed: '+str(work/(label+'.stderr')))
    if any((ROOT/n).read_bytes()!=data for n,data in source.items()): raise ValueError('source changed')
    payload=('FILES='+repr({n:base64.b64encode(data).decode() for n,data in source.items()})+
             '\nALLOWED_FILES='+repr(NAMES)+'\nRUN_NAME='+repr('first-page-supervised-'+stamp)+'\n').encode()+(
             ROOT/'tools/print_first_page_supervised_remote.py').read_bytes()
    (work/'probe.py').write_bytes(payload)
    options=('BatchMode=yes','StrictHostKeyChecking=yes','UpdateHostKeys=no',
             'UserKnownHostsFile=/Users/jamie/.ssh/known_hosts','GlobalKnownHostsFile=/dev/null',
             'ConnectionAttempts=1','ConnectTimeout=8','ForwardAgent=no','ForwardX11=no','ClearAllForwardings=yes',
             'PermitLocalCommand=no','IdentityAgent=none','IdentitiesOnly=yes','PreferredAuthentications=publickey',
             'PasswordAuthentication=no','KbdInteractiveAuthentication=no','ControlMaster=no','ControlPath=none',
             'ControlPersist=no','ProxyCommand=none','ProxyJump=none','ServerAliveInterval=10','ServerAliveCountMax=2')
    argv=['/usr/bin/ssh','-F','/dev/null','-T',*(v for opt in options for v in ('-o',opt)),
          '-i','/Users/jamie/.ssh/id_ed25519','jamie@192.168.100.30',
          'cd / && umask 077 && ulimit -c 0 && exec /usr/bin/env -i PATH=/usr/bin:/bin LANG=C LC_ALL=C /usr/bin/python3.11 -I -S -B -']

    def save(name,value):
        with (work/name).open('x') as stream:
            json.dump(value,stream,indent=2,ensure_ascii=False); stream.write('\n'); stream.flush(); os.fsync(stream.fileno())

    save('ssh-intent.json',dict(user_instruction='可以直接上pi进行测试',scope='real child READY and text measurement; zero decision bytes; EOF refusal and actual wait',
                                payload_sha256=hashlib.sha256(payload).hexdigest(),argv=argv))
    child=None; rc=None; start=time.monotonic()
    try:
        with (work/'probe.py').open('rb') as inp,(work/'ssh.stdout').open('xb') as out,(work/'ssh.stderr').open('xb') as err:
            try:
                child=subprocess.Popen(argv,stdin=inp,stdout=out,stderr=err,close_fds=True,
                                       env={'PATH':'/usr/bin:/bin','HOME':'/Users/jamie','LANG':'C','LC_ALL':'C'})
                save('ssh-started.json',dict(pid=child.pid))
            finally:
                if child is not None: rc=child.wait()
                for stream in (out,err):stream.flush(); os.fsync(stream.fileno())
    finally:
        result=dict(evidence=str(work),ssh_wait=rc,seconds=time.monotonic()-start)
        for name in ('ssh.stdout','ssh.stderr'):
            if (work/name).exists():
                data=(work/name).read_bytes(); result[name]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        save('ssh-result.json',result); print(json.dumps(result,indent=2),flush=True)
    return 0 if rc==0 else 1


if __name__=='__main__':
    raise SystemExit(main())
