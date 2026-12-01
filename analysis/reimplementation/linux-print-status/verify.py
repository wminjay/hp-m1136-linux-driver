"""Check held-job diagnostics with a private CUPS scheduler and modeled USB."""
import argparse
import fcntl
import os
from pathlib import Path
import pwd
import re
import socket
import subprocess
from tempfile import TemporaryDirectory
import time


ROOT = Path(__file__).resolve().parents[3]
JOB = ROOT / 'analysis/reimplementation/print-cups-usb/job.bin'
QUEUE = 'M1136Status'


def run(stage, module_root, *, raw_copy_boundary=False):
    stage.chmod(0o755)
    for leaf in ('conf', 'cache', 'spool', 'state', 'temp', 'backend-state', 'serverbin/backend'):
        (stage / leaf).mkdir(parents=True)
    account = pwd.getpwnam('lp')
    for leaf in ('temp', 'backend-state'):
        path = stage / leaf
        os.chown(path, account.pw_uid, account.pw_gid)
        path.chmod(0o700)
    (stage / 'serverbin/daemon').symlink_to('/usr/lib/cups/daemon')
    lease = stage / 'usb.lease'
    lease.touch()
    os.chown(lease, 0, account.pw_gid)
    lease.chmod(0o660)
    job = stage / 'job.zjs'
    job.write_bytes(JOB.read_bytes())
    backend = stage / 'serverbin/backend/m1136usb'
    backend.write_text(f"""#!/usr/bin/python3
from pathlib import Path
import sys
from unittest.mock import patch
sys.path.insert(0, {str(module_root)!r})
from driver_reimplementation import print_cups_usb as cups
from driver_reimplementation.scanner_transport import ClaimResult, CloseResult, WriteResult

stage = Path({str(stage)!r})
scenario = (stage / 'scenario').read_text()
sys.argv[1:1] = ['--library', '/unused', '--sha256', '0' * 64, '--state', str(stage / 'backend-state'),
                 '--device-lock', str(stage / 'usb.lease')]
if scenario == 'missing':
    address = cups.device_address
    with patch.object(cups, 'device_address', lambda:address(stage/'missing-sysfs')):
        raise SystemExit(cups.main())
class Device:
    possibly_inflight = False
    failed_claim_released = True
    released_open_error = dict(native_missing=-4, native_busy=-6).get(scenario)
    def claim(self, timeout):
        if self.released_open_error is not None:
            return ClaimResult(None, False, error='simulated native open failure')
        return ClaimResult(self, True)
    def write(self, handle, data, timeout):
        return WriteResult(len(data))
    def close(self, handle, timeout):
        return CloseResult(True)

with patch.object(cups, 'device_address', return_value=4), patch.object(cups, 'DeviceLibrary'), \
        patch.object(cups, 'DeviceBackend', return_value=Device()):
    raise SystemExit(cups.main())
""")
    backend.chmod(0o755)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    private_socket = stage / 'cups.sock'
    conf = stage / 'cupsd.conf'
    conf.write_text(f"""Listen 127.0.0.1:{port}
Listen {private_socket}
Browsing Off
WebInterface No
PreserveJobHistory Yes
PreserveJobFiles No
<Location />
  Allow localhost
</Location>
""")
    files = stage / 'cups-files.conf'
    files.write_text(f"""AccessLog stderr
ErrorLog stderr
PageLog stderr
CacheDir {stage}/cache
RequestRoot {stage}/spool
StateDir {stage}/state
TempDir {stage}/temp
ServerRoot {stage}/conf
ServerBin {stage}/serverbin
DataDir /usr/share/cups
Printcap {stage}/printcap
CreateSelfSignedCerts No
FileDevice No
""")
    daemon = ['/usr/sbin/cupsd', '-c', conf, '-s', files]
    checked = subprocess.run([*daemon, '-t'], capture_output=True, text=True, timeout=10)
    if checked.returncode:
        raise RuntimeError(checked.stderr)
    env = dict(os.environ, CUPS_SERVER=str(private_socket), LC_ALL='C')
    uri = f'ipp://127.0.0.1:{port}/printers/{QUEUE}'

    def command(*args):
        return subprocess.run(args, env=env, capture_output=True, text=True, check=True, timeout=10).stdout

    def ipp(op, requested, job_id=None):
        target = '' if job_id is None else f'ATTR integer job-id {job_id}'
        probe = stage / 'probe.test'
        probe.write_text(f"""{{
OPERATION {op}
GROUP operation-attributes-tag
ATTR charset attributes-charset utf-8
ATTR language attributes-natural-language en
ATTR uri printer-uri $uri
{target}
ATTR keyword requested-attributes {','.join(requested)}
STATUS successful-ok
}}\n""")
        return command('ipptool', '-tv', uri, probe)

    def job_status(job_id, expected_message=None):
        deadline = time.monotonic() + 30
        while True:
            output = ipp('Get-Job-Attributes', ('job-state', 'job-state-reasons', 'job-printer-state-message'), job_id)
            if expected_message is None and 'job-state (enum) = completed' in output:
                return output
            if (expected_message is not None
                    and 'job-state (enum) = pending-held' in output
                    and 'job-state-reasons (keyword) = job-hold-until-specified' in output
                    and any(expected_message in line for line in output.splitlines()
                            if 'job-printer-state-message' in line)):
                return output
            if time.monotonic() >= deadline:
                raise RuntimeError(output)
            time.sleep(0.05)

    def raw_copy_rejected(mime):
        upload = stage / 'raw-copy.test'
        upload.write_text(f"""{{
OPERATION Print-Job
GROUP operation-attributes-tag
ATTR charset attributes-charset utf-8
ATTR language attributes-natural-language en
ATTR uri printer-uri $uri
ATTR mimetype document-format {mime}
ATTR boolean ipp-attribute-fidelity true
GROUP job-attributes-tag
ATTR integer copies 2
FILE {job}
STATUS successful-ok
DISPLAY job-id
}}
""")
        posted = command('ipptool', '-tv', uri, upload)
        job_id = int(re.search(r'job-id \(integer\) = (\d+)', posted)[1])
        deadline = time.monotonic() + 15
        while True:
            reply = ipp('Get-Job-Attributes', ('job-state', 'job-printer-state-message'), job_id)
            if 'job-state (enum) = canceled' in reply and 'Submit raw jobs with copies=1' in reply:
                break
            if time.monotonic() >= deadline:
                raise RuntimeError(reply)
            time.sleep(0.05)
        assert not (stage / 'backend-state' / f'{QUEUE}.{job_id}.attempt').exists()
        assert lease.read_bytes() == b''
        print(mime, 'raw copies=2 canceled before backend device admission', flush=True)

    with (stage / 'scheduler.log').open('w') as log, lease.open('r+b', buffering=0) as held_lease:
        process = subprocess.Popen([*daemon, '-f'], stdout=log, stderr=log)
        try:
            for _ in range(100):
                if private_socket.is_socket():
                    break
                time.sleep(0.05)
            else:
                raise RuntimeError('Private CUPS socket did not start')
            command('lpadmin', '-p', QUEUE, '-E', '-m', 'raw', '-v', 'm1136usb:/printer')
            held = []
            for case, expected in (
                ('missing', 'was unavailable on USB. Check its power'),
                ('busy', 'was busy. Wait for the other USB operation'),
                ('unresolved', 'needs reconciliation'),
                ('native_missing', 'was unavailable on USB. Check its power'),
                ('native_busy', 'was busy. Wait for the other USB operation'),
                ('success', None),
            ):
                (stage / 'scenario').write_text(case)
                if case == 'busy':
                    fcntl.flock(held_lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
                if case == 'unresolved':
                    held_lease.write(b'scan\n')
                receipt = command('lp', '-d', QUEUE, '-o', 'raw', '-t', case, job)
                job_id = int(re.search(rf'{QUEUE}-(\d+)', receipt)[1])
                job_status(job_id, expected)
                if case == 'busy':
                    fcntl.flock(held_lease, fcntl.LOCK_UN)
                if case == 'unresolved':
                    assert lease.read_bytes() == b'scan\n'
                    held_lease.truncate(0)
                if expected:
                    assert not list((stage / 'backend-state').glob('*.attempt'))
                    held.append((job_id, expected))
                queue = ipp('Get-Printer-Attributes', ('printer-state-reasons',))
                assert 'printer-state-reasons (keyword) = none' in queue, queue
                print(case, 'held with recorded message' if expected else 'completed', flush=True)
            for job_id, expected in held:
                job_status(job_id, expected)
            assert len(list((stage / 'backend-state').glob('*.attempt'))) == 1
            if raw_copy_boundary:
                for mime in ('application/vnd.cups-raw', 'application/octet-stream'):
                    raw_copy_rejected(mime)
                assert len(list((stage / 'backend-state').glob('*.attempt'))) == 1
        finally:
            process.terminate()
            process.wait(timeout=10)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--module-root', type=Path, default=ROOT)
    parser.add_argument('--raw-copy-boundary', action='store_true',
                        help='also exercise IPP copy rejection for explicit and auto-typed raw jobs')
    args = parser.parse_args()
    if os.geteuid():
        raise SystemExit('Run in a disposable Linux CUPS container as root')
    module_root = args.module_root.resolve(strict=True)
    if not (module_root / 'driver_reimplementation/print_cups_usb.py').is_file():
        raise SystemExit('Expected a directory containing driver_reimplementation/print_cups_usb.py')
    with TemporaryDirectory(prefix='m1136-cups-status-') as directory:
        run(Path(directory), module_root, raw_copy_boundary=args.raw_copy_boundary)


if __name__ == '__main__':
    main()
