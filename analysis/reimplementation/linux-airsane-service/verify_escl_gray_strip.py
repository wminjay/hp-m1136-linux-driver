# SPDX-License-Identifier: GPL-2.0-or-later
"""Replay the private 1200 dpi strip through real SANE and eSCL, without USB."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SMOKE = HERE / 'lineart7-smoke'
SANE_FIXTURE = ROOT / 'analysis/reimplementation/linux-sane-backend/verify_1200_gray_strip.py'
NATIVE = ROOT / 'driver_reimplementation/native'
FEATURE = 'M1136_AIRSANE_GRAY_1200_RIGHT_STRIP'
SQUARE = 'M1136_AIRSANE_FIXED_GRAY_1200'
sys.path.insert(0, str(SMOKE))
from run import check, daemon, job_state, request

DOWNLOAD = runpy.run_path(str(SMOKE / 'full-size.py'))['download']
FIXED = runpy.run_path(str(HERE / 'verify_escl_1200.py'))
MODEL = runpy.run_path(str(SANE_FIXTURE))
WORKER_ARGS = MODEL['WORKER_ARGS']
WIDTH, ROWS = MODEL['WIDTH'], MODEL['ROWS']
NS = FIXED['NS']
TICKET = (FIXED['TICKET'].replace('>300</pwg:XOffset>', '>2250</pwg:XOffset>')
          .replace('>300</pwg:YOffset>', '>0</pwg:YOffset>')
          .replace('>300</pwg:Height>', '>3507</pwg:Height>'))


def setup(root, *, strip=True):
    root.mkdir()
    worker = root / 'model-worker'
    worker.write_text(f"""#!/usr/bin/python3 -B
from pathlib import Path
import runpy, time
stage = Path({str(root)!r})
(stage / 'worker-started').touch(exist_ok=False)
deadline = time.monotonic() + 30
while not (stage / 'processing-seen').is_file():
    if time.monotonic() >= deadline:
        raise TimeoutError('Client failed to observe Processing')
    time.sleep(.02)
runpy.run_path({str(SANE_FIXTURE)!r})['modeled_worker'](stage)
""")
    worker.chmod(0o500)
    (root / 'dll.conf').write_text('m1136\n')
    for name in ('options.conf', 'ignore.conf'):
        (root / name).touch()
    library = root / 'libsane-m1136.so.1'
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', '-fPIC', '-shared',
                    '-Wl,-z,defs', f'-DM1136_SANE_1200_GRAY_STRIP={int(strip)}',
                    f'-DM1136_SANE_WORKER="{worker}"', NATIVE / 'sane_m1136.c', NATIVE / 'scan_contrast.c',
                    '-o', library], check=True, timeout=120)
    return library


def submit(address, ticket):
    statuses, headers, _ = request(address, 'POST', '/eSCL/ScanJobs', ticket.encode())
    check(statuses == [201], statuses)
    location = headers[b'location'].decode('ascii')
    check(location.startswith('/eSCL/ScanJobs/'), location)
    return location


def full_scan(root, address, decoder):
    location = submit(address, TICKET)
    png, headers = root / 'strip.png', root / 'response.headers'
    with ThreadPoolExecutor(max_workers=1) as downloads:
        pending = downloads.submit(DOWNLOAD, address, location, png, headers, min_size=WIDTH * ROWS)
        until = time.monotonic() + 25
        while time.monotonic() < until and not pending.done():
            if (root / 'worker-started').is_file() and job_state(address, location) == ('Processing', 0):
                (root / 'processing-seen').touch()
                break
            time.sleep(.05)
        check((root / 'processing-seen').is_file(), 'No Processing state while the worker was active')
        transfer = pending.result(timeout=300)
    check(transfer['png_bytes'] <= 20 * 1024 * 1024, transfer)
    check(job_state(address, location) == ('Completed', 1), 'Expected Completed/1')
    check(request(address, 'GET', location + '/NextDocument')[0] == [404], 'Unexpected second document')
    raw = root / 'decoded.gray'
    with raw.open('wb') as output:
        subprocess.run((str(decoder), str(png)), stdout=output, check=True, timeout=120)
    digest = hashlib.sha256(f'P5\n{WIDTH} {ROWS}\n255\n'.encode('ascii'))
    size = 0
    with raw.open('rb') as pixels:
        for block in iter(lambda: pixels.read(64 * 1024), b''):
            digest.update(block)
            size += len(block)
    proof = json.loads((root / 'verified.json').read_text())
    check(size == WIDTH * ROWS and digest.hexdigest() == proof['pgm_sha256'] == MODEL['PGM_SHA256'],
          ('PNG pixels differ from model', size, digest.hexdigest(), proof))
    check((root / 'worker.log').read_text().splitlines() == [json.dumps(WORKER_ARGS)], 'Expected one exact worker')
    print(json.dumps(dict(transfer, pixels=size, files=proof['file_count'],
                          canonical_pgm_sha256=digest.hexdigest(), terminal='Completed/1 then 404'), sort_keys=True))


def fail_reservation(stage):
    source, library = stage / 'fail-reservation.c', stage / 'fail-reservation.so'
    source.write_text(r'''
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#define TEST_RESERVE (20 * 1024 * 1024)
int posix_fallocate(int fd, off_t offset, off_t size) {
    if (size == TEST_RESERVE) return ENOSPC;
    int (*next)(int, off_t, off_t) = dlsym(RTLD_NEXT, "posix_fallocate");
    return next(fd, offset, size);
}
int posix_fallocate64(int fd, off64_t offset, off64_t size) {
    if (size == TEST_RESERVE) return ENOSPC;
    int (*next)(int, off64_t, off64_t) = dlsym(RTLD_NEXT, "posix_fallocate64");
    return next(fd, offset, size);
}
''')
    subprocess.run(('cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', '-shared', '-fPIC',
                    str(source), '-ldl', '-o', str(library)), check=True, timeout=120)
    return library


def invalid_tickets():
    for label, before, after in (
        ('wrong X', '>2250</pwg:XOffset>', '>2249</pwg:XOffset>'),
        ('wrong Y', '>0</pwg:YOffset>', '>1</pwg:YOffset>'),
        ('wrong height', '>3507</pwg:Height>', '>3506</pwg:Height>'),
        ('wrong width', '>300</pwg:Width>', '>301</pwg:Width>'),
        ('pixel units', 'escl:ThreeHundredthsOfInches', 'escl:Pixels'),
        ('decimal offset', '>2250</pwg:XOffset>', '>2250.0</pwg:XOffset>'),
        ('duplicate axes', '<scan:XResolution>1200</scan:XResolution>',
         '<scan:XResolution>1200</scan:XResolution><scan:XResolution>1200</scan:XResolution>'),
        ('anisotropic', '>1200</scan:YResolution>', '>600</scan:YResolution>'),
        ('foreign namespace', '<pwg:Height>3507</pwg:Height>', '<scan:Height>3507</scan:Height>'),
        ('wrong mode', 'Grayscale8', 'RGB24'),
        ('JPEG', 'image/png', 'image/jpeg'),
        ('non-neutral tone', '</scan:ScanSettings>',
         '<scan:Brightness>1001</scan:Brightness></scan:ScanSettings>'),
    ):
        yield label, TICKET.replace(before, after)


def no_worker(root):
    check(not (root / 'worker-started').exists(), 'Unexpected worker launch')


def run(stage, binary):
    decoder = stage / 'decode-gray'
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2',
                    '-DM1136_DECODE_GRAY_STRIP=1', SMOKE / 'decode-rgb.c',
                    '-lpng', '-o', decoder], check=True, timeout=120)
    fault = fail_reservation(stage)
    capabilities = None
    for name, strip, env, status in (
        ('disabled', True, {}, 404),
        ('square-only', True, {SQUARE: '1'}, 404),
        ('strict-off', True, {FEATURE: '1', 'M1136_AIRSANE_STRICT_DOCUMENT': '0'}, 404),
        ('missing-preset', False, {FEATURE: '1'}, 503),
        ('reserve-full', True, {FEATURE: '1', 'LD_PRELOAD': str(fault)}, 503),
        ('enabled', True, {FEATURE: '1'}, None),
    ):
        root = stage / name
        library = setup(root, strip=strip)
        with daemon(binary, root, expected_library=library, extra_env=env) as address:
            statuses, _, payload = request(address, 'GET', '/eSCL/ScannerCapabilities')
            attributes = ElementTree.fromstring(payload)
            for axis in ('X', 'Y'):
                check({n.text for n in attributes.iter(f'{{{NS}}}{axis}Resolution')}
                      == {'75', '150', '300', '600'}, 'Unexpected public resolutions')
            check(statuses == [200] and (capabilities is None or capabilities == payload),
                  'ScannerCapabilities changed across strip settings')
            capabilities = payload
            if status is not None:
                FIXED['rejected'](address, TICKET, status=status)
                no_worker(root)
                print(f'{name}: HTTP {status}, Aborted/0, no worker', flush=True)
                continue
            for label, ticket in invalid_tickets():
                FIXED['rejected'](address, ticket)
                no_worker(root)
                print(f'{label}: InvalidScanTicket, no worker', flush=True)
            full_scan(root, address, decoder)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('sha256')
    args = parser.parse_args()
    check(not Path('/dev/bus/usb').exists(), 'Run the replay without USB device nodes')
    binary = args.binary.resolve(strict=True)
    with binary.open('rb') as raw:
        check(hashlib.file_digest(raw, 'sha256').hexdigest() == args.sha256, 'AirSane binary hash mismatch')
    with TemporaryDirectory(prefix='m1136-escl-strip-') as directory:
        stage = Path(directory)
        try:
            run(stage, binary)
        except (RuntimeError, subprocess.SubprocessError):
            for log in sorted(stage.glob('*/daemon.log')):
                print(f'\n{log.parent.name}\n{log.read_text(errors="replace")[-6000:]}', flush=True)
            raise
