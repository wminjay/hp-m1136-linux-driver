"""Run the fixed no-device runtime-text test on printpi through one SSH.

Creates a fresh local evidence directory and remote private build directory.
No retries, sudo, production registry, services or project backend execution.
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

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ('driver_reimplementation/print_runtime_text.py', 'tools/test_print_runtime_text.py',
           'tools/test_print_runtime_text_child.c')


def main():
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S') + '-' + secrets.token_hex(3)
    work = ROOT / 'analysis/reimplementation/print-usb/runtime-text' / stamp
    work.mkdir(mode=0o700, parents=True, exist_ok=False)
    remote = 'runtime-text-' + stamp
    source = {name: (ROOT / name).read_bytes() for name in SOURCES}
    payload = ('FILES=' + repr({n: base64.b64encode(b).decode('ascii') for n, b in source.items()}) +
               '\nRUN_NAME=' + repr(remote) + '\n').encode() + (ROOT / 'tools/print_runtime_text_remote.py').read_bytes()
    (work / 'probe.py').write_bytes(payload)
    for name, data in source.items():
        target = work / 'source' / name
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        target.write_bytes(data)
    modules = ('tools.test_print_runtime_text', 'tools.test_print_first_page_transaction',
               'tools.test_print_first_page_arm_static', 'tools.test_print_first_page_prelaunch',
               'tools.test_print_first_page_registry', 'tools.test_print_transport_outcome')
    for label, flags in (('local-regression', ()), ('local-optimized', ('-O',))):
        tested = subprocess.run([sys.executable, *flags, '-B', '-m', 'unittest', '-q', *modules],
                                cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        (work / (label + '.stdout')).write_bytes(tested.stdout)
        (work / (label + '.stderr')).write_bytes(tested.stderr)
        if tested.returncode:
            raise RuntimeError('local qualification failed: ' + str(work / (label + '.stderr')))
    if any((ROOT / name).read_bytes() != data for name, data in source.items()):
        raise RuntimeError('source changed during qualification')
    options = ('BatchMode=yes', 'StrictHostKeyChecking=yes', 'UpdateHostKeys=no',
               'UserKnownHostsFile=/Users/jamie/.ssh/known_hosts', 'GlobalKnownHostsFile=/dev/null',
               'ConnectionAttempts=1', 'ConnectTimeout=8', 'ForwardAgent=no', 'ForwardX11=no',
               'ClearAllForwardings=yes', 'PermitLocalCommand=no', 'IdentityAgent=none', 'IdentitiesOnly=yes',
               'PreferredAuthentications=publickey', 'PasswordAuthentication=no', 'KbdInteractiveAuthentication=no',
               'ControlMaster=no', 'ControlPath=none', 'ControlPersist=no', 'ProxyCommand=none', 'ProxyJump=none',
               'ServerAliveInterval=10', 'ServerAliveCountMax=2')
    argv = ['/usr/bin/ssh', '-F', '/dev/null', '-T', *(v for opt in options for v in ('-o', opt)),
            '-i', '/Users/jamie/.ssh/id_ed25519', 'jamie@192.168.100.30',
            'cd / && umask 077 && ulimit -c 0 && exec /usr/bin/env -i PATH=/usr/bin:/bin LANG=C LC_ALL=C /usr/bin/python3.11 -I -S -B -']

    def save(name, value):
        with (work / name).open('x') as stream:
            json.dump(value, stream, indent=2, ensure_ascii=False)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())

    save('ssh-intent.json', dict(user_instruction='可以直接上pi进行测试', remote_directory=remote,
                                scope='compile and execute two no-device own-child fixtures; measure their file-backed text',
                                payload_sha256=hashlib.sha256(payload).hexdigest(), argv=argv))
    before = time.monotonic()
    child = None
    returncode = None
    try:
        with (work / 'probe.py').open('rb') as source_file, (work / 'ssh.stdout').open('xb') as out, (work / 'ssh.stderr').open('xb') as err:
            try:
                child = subprocess.Popen(argv, stdin=source_file, stdout=out, stderr=err, close_fds=True,
                                         env={'PATH': '/usr/bin:/bin', 'HOME': '/Users/jamie', 'LANG': 'C', 'LC_ALL': 'C'})
                save('ssh-started.json', dict(pid=child.pid))
            finally:
                if child is not None:
                    returncode = child.wait()
                for stream in (out, err):
                    stream.flush()
                    os.fsync(stream.fileno())
    finally:
        result = dict(evidence=str(work), ssh_wait=returncode, seconds=time.monotonic()-before)
        for name in ('ssh.stdout', 'ssh.stderr'):
            if (work / name).exists():
                data = (work / name).read_bytes()
                result[name] = dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
        save('ssh-result.json', result)
        print(json.dumps(result, indent=2), flush=True)
    return 0 if returncode == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
