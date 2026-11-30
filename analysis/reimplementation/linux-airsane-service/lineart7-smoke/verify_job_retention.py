# SPDX-License-Identifier: GPL-2.0-or-later
"""Check that active eSCL clients can still see and cancel a job after its idle timeout."""
import argparse
from array import array
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
from pathlib import Path
import re
import socket
import subprocess
import termios
from tempfile import TemporaryDirectory
import time
from xml.etree import ElementTree

from run import check, daemon, png_rows, request, submit


NATIVE = Path(__file__).resolve().parents[4] / 'driver_reimplementation/native'
TIMEOUT_ARGS = ('--job-timeout=2', '--purge-interval=1')


def wait_for(predicate, description, seconds=8):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(.05)
    raise RuntimeError(description)


def scanner_jobs(address):
    codes, _, raw = request(address, 'GET', '/eSCL/ScannerStatus')
    check(codes == [200], codes)
    root = ElementTree.fromstring(raw)
    return root.findtext('{*}State'), {
        node.findtext('{*}JobUri'): (node.findtext('{*}JobState'), node.findtext('{*}ImagesCompleted'))
        for node in root.iterfind('.//{*}JobInfo')
    }


def prepare(root, sane_include):
    worker = root / 'worker'
    worker.write_text(f"""#!/usr/bin/python3
import hashlib
from pathlib import Path
import signal
import struct
import sys
import time
root = Path({str(root)!r})
assert sys.argv[1:] == ['RGB8', '150', '0', '0', '100', '100'], sys.argv
def cancel(signal_number, frame):
    (root / 'worker-canceled').touch()
    sys.exit(130)
signal.signal(signal.SIGTERM, cancel)
(root / 'worker-started').touch()
deadline = time.monotonic() + 35
while not (root / 'release-worker').is_file():
    if time.monotonic() >= deadline:
        sys.exit(1)
    time.sleep(.025)
if (root / 'large-image').is_file():
    width, height = 1024, 768
    pixels = hashlib.shake_256(b'slow HTTP receiver').digest(width * height * 3)
else:
    width, height = 3, 2
    pixels = bytes(range(0, 180, 10))
sys.stdout.buffer.write(struct.pack('>4sIII', b'M113', width, height, 3) + pixels)
""")
    worker.chmod(0o500)
    library = root / 'libsane-m1136.so.1'
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', '-fPIC', '-shared',
                    '-I', sane_include, f'-DM1136_SANE_WORKER="{worker}"', NATIVE / 'sane_m1136.c',
                    NATIVE / 'scan_contrast.c', '-Wl,-z,defs', '-o', library], check=True, timeout=120)
    (root / 'dll.conf').write_text('m1136\n')
    (root / 'options.conf').touch()
    (root / 'ignore.conf').touch()
    return library


def active_case(binary, root, label, protocol, sane_include):
    library = prepare(root, sane_include)
    release = root / 'release-worker'
    with daemon(binary, root, expected_library=library, extra_args=TIMEOUT_ARGS) as address:
        job = submit(address, root, 'unused')
        start = time.monotonic()
        with ThreadPoolExecutor(max_workers=1) as pool:
            transfer = pool.submit(request, address, 'GET', job + '/NextDocument', protocol=protocol)
            try:
                wait_for((root / 'worker-started').is_file, 'SANE start did not reach the delayed worker')
                abandoned = submit(address, root, 'unused')
                check(scanner_jobs(address)[1].get(abandoned) == ('Pending', '0'), 'Expected a pending sibling')
                wait_for(lambda: abandoned not in scanner_jobs(address)[1], 'Abandoned sibling never expired')
                state, jobs = scanner_jobs(address)
                check(state == 'Processing' and jobs.get(job) == ('Processing', '0'),
                      ('Active job disappeared across idle purge', state, jobs, job))
                if label == 'cancel':
                    status, _, _ = request(address, 'DELETE', job)
                    check(status == [200], ('Late cancellation failed', status))
                else:
                    if protocol == '1.1':
                        # Transfer must also outlive the first real HTTP 102 interval.
                        time.sleep(max(0, 16 - (time.monotonic() - start)))
                        check(scanner_jobs(address)[1].get(job) == ('Processing', '0'),
                              'HTTP 102 interval lost the active job')
                    release.touch()
                codes, headers, body = transfer.result(timeout=15)
            finally:
                release.touch()
        state, jobs = scanner_jobs(address)
        if label == 'cancel':
            check(codes == [404] and not body and (root / 'worker-canceled').is_file() and
                  state == 'Idle' and jobs.get(job) == ('Canceled', '0'), (codes, state, jobs))
        else:
            expected_codes = [200] if protocol == '1.0' else [102, 200]
            check(codes == expected_codes and headers.get(b'content-length') == str(len(body)).encode() and
                  state == 'Idle' and jobs.get(job) == ('Completed', '1'), (codes, headers, state, jobs))
            check(png_rows(body) == (8, [bytes(range(0, 90, 10)), bytes(range(90, 180, 10))]),
                  'Staged image did not match SANE input')
        check(request(address, 'GET', job + '/NextDocument')[0] == [404], 'Published a second document')
        wait_for(lambda: job not in scanner_jobs(address)[1], 'Idle terminal job did not expire')
        print(f'{label}: HTTP {protocol} {codes}, terminal {jobs[job]}, expired idle', flush=True)


def slow_receiver_case(binary, root, sane_include):
    library = prepare(root, sane_include)
    (root / 'large-image').touch()
    (root / 'release-worker').touch()
    with daemon(binary, root, expected_library=library, extra_args=TIMEOUT_ARGS) as address:
        job = submit(address, root, 'unused')
        with socket.socket(socket.AF_UNIX) as peer:
            peer.settimeout(10)
            peer.connect(str(address))
            peer.sendall(f'GET {job}/NextDocument HTTP/1.0\r\nHost: localhost\r\nConnection: close\r\n\r\n'.encode())
            with peer.makefile('rb', buffering=0) as wire:
                check(b' 200 ' in wire.readline(), 'No staged document')
                length = None
                while (line := wire.readline()) != b'\r\n':
                    check(line, 'Truncated response headers')
                    if line.lower().startswith(b'content-length:'):
                        length = int(line.split(b':', 1)[1])
                check(length and length > 2 * 1024 * 1024, 'Fixture is too small to block body delivery')
                abandoned = submit(address, root, 'unused')
                wait_for(lambda: abandoned not in scanner_jobs(address)[1], 'Abandoned sibling never expired')
                waiting = array('i', [0])
                fcntl.ioctl(peer, termios.FIONREAD, waiting)
                check(0 < waiting[0] < length, ('Expected an incomplete body queued to the receiver', waiting[0], length))
                check(scanner_jobs(address)[1].get(job) == ('Completed', '1'),
                      'Completed job disappeared while the HTTP body was blocked')
                body = wire.read()
                check(len(body) == length and body.startswith(b'\x89PNG\r\n\x1a\n'), 'Incomplete staged body')
        check(scanner_jobs(address)[1].get(job) == ('Completed', '1'), 'Completion not retained after body delivery')
        wait_for(lambda: job not in scanner_jobs(address)[1], 'Delivered job did not expire')
    print(f'slow receiver: {length} staged bytes, tracked during delivery and expired afterward', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('sha256')
    parser.add_argument('--sane-include', type=Path, default=Path('/usr/include'))
    args = parser.parse_args()
    binary = args.binary.resolve(strict=True)
    check(re.fullmatch('[0-9a-f]{64}', args.sha256), 'Expected a lowercase SHA-256 pin')
    with binary.open('rb') as stream:
        check(hashlib.file_digest(stream, 'sha256').hexdigest() == args.sha256, 'Candidate hash mismatch')
    with TemporaryDirectory(prefix='m1136-retention-') as directory:
        base = Path(directory)
        for label, protocol in (('complete-1.0', '1.0'), ('cancel', '1.1'), ('complete-1.1', '1.1')):
            root = base / label
            root.mkdir(mode=0o700)
            active_case(binary, root, label, protocol, args.sane_include)
        root = base / 'slow-receiver'
        root.mkdir(mode=0o700)
        slow_receiver_case(binary, root, args.sane_include)


if __name__ == '__main__':
    main()
