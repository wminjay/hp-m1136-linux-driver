# SPDX-License-Identifier: GPL-2.0-or-later
"""Replay a private 1200 dpi strip through real SANE and eSCL, without USB."""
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
RGB_FEATURE = 'M1136_AIRSANE_RGB_1200_BOTTOM_STRIP'
SQUARE = 'M1136_AIRSANE_FIXED_GRAY_1200'
sys.path.insert(0, str(SMOKE))
from run import check, daemon, job_state, request

DOWNLOAD = runpy.run_path(str(SMOKE / 'full-size.py'))['download']
FIXED = runpy.run_path(str(HERE / 'verify_escl_1200.py'))
MODEL = runpy.run_path(str(SANE_FIXTURE))
NS = FIXED['NS']
REGION_FIELDS = ('XOffset', 'YOffset', 'Width', 'Height')


def setup(root, *, strip=True, rgb=False):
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
runpy.run_path({str(SANE_FIXTURE)!r})['modeled_worker'](stage, rgb={rgb!r})
""")
    worker.chmod(0o500)
    (root / 'dll.conf').write_text('m1136\n')
    for name in ('options.conf', 'ignore.conf'):
        (root / name).touch()
    library = root / 'libsane-m1136.so.1'
    flavor = 'RGB' if rgb else 'GRAY'
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', '-fPIC', '-shared',
                    '-Wl,-z,defs', f'-DM1136_SANE_1200_{flavor}_STRIP={int(strip)}',
                    f'-DM1136_SANE_WORKER="{worker}"', NATIVE / 'sane_m1136.c', NATIVE / 'scan_contrast.c',
                    '-o', library], check=True, timeout=120)
    return library


def submit(address, ticket):
    statuses, headers, _ = request(address, 'POST', '/eSCL/ScanJobs', ticket.encode())
    check(statuses == [201], statuses)
    location = headers[b'location'].decode('ascii')
    check(location.startswith('/eSCL/ScanJobs/'), location)
    return location


def full_scan(root, address, decoder, ticket, reserve, *, rgb):
    if rgb:
        width, rows, channels = MODEL['RGB_WIDTH'], MODEL['RGB_ROWS'], 3
        magic, digest_key, expected_digest, arguments = 'P6', 'ppm_sha256', MODEL['PPM_SHA256'], MODEL['RGB_WORKER_ARGS']
    else:
        width, rows, channels = MODEL['WIDTH'], MODEL['ROWS'], 1
        magic, digest_key, expected_digest, arguments = 'P5', 'pgm_sha256', MODEL['PGM_SHA256'], MODEL['WORKER_ARGS']
    byte_count = width * rows * channels
    location = submit(address, ticket)
    png, headers = root / 'strip.png', root / 'response.headers'
    with ThreadPoolExecutor(max_workers=1) as downloads:
        pending = downloads.submit(DOWNLOAD, address, location, png, headers, min_size=byte_count)
        until = time.monotonic() + 25
        while time.monotonic() < until and not pending.done():
            if (root / 'worker-started').is_file() and job_state(address, location) == ('Processing', 0):
                (root / 'processing-seen').touch()
                break
            time.sleep(.05)
        if pending.done():
            pending.result()
        check((root / 'processing-seen').is_file(), 'No Processing state while the worker was active')
        transfer = pending.result(timeout=300)
    check(transfer['png_bytes'] <= reserve, transfer)
    check(job_state(address, location) == ('Completed', 1), 'Expected Completed/1')
    check(request(address, 'GET', location + '/NextDocument')[0] == [404], 'Unexpected second document')
    raw = root / 'decoded.raw'
    with raw.open('wb') as output:
        subprocess.run((str(decoder), str(png)), stdout=output, check=True, timeout=120)
    digest = hashlib.sha256(f'{magic}\n{width} {rows}\n255\n'.encode('ascii'))
    size = 0
    with raw.open('rb') as pixels:
        for block in iter(lambda: pixels.read(64 * 1024), b''):
            digest.update(block)
            size += len(block)
    proof = json.loads((root / 'verified.json').read_text())
    check(size == byte_count and digest.hexdigest() == proof[digest_key] == expected_digest,
          ('PNG pixels differ from model', size, digest.hexdigest(), proof))
    check((root / 'worker.log').read_text().splitlines() == [json.dumps(arguments)], 'Expected one exact worker')
    print(json.dumps(dict(transfer, pixels=width * rows, pixel_bytes=size, files=proof['file_count'],
                          canonical_pnm_sha256=digest.hexdigest(), terminal='Completed/1 then 404'), sort_keys=True))


def fail_reservation(stage, reserve):
    source, library = stage / 'fail-reservation.c', stage / 'fail-reservation.so'
    source.write_text(r'''
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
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
                    f'-DTEST_RESERVE={reserve}',
                    str(source), '-ldl', '-o', str(library)), check=True, timeout=120)
    return library


def invalid_tickets(ticket, region, mode, other_mode):
    for field, value in zip(REGION_FIELDS, region):
        yield f'wrong {field}', ticket.replace(f'>{value}</pwg:{field}>', f'>{value + 1}</pwg:{field}>')
    x, _, _, height = region
    for label, before, after in (
        ('pixel units', 'escl:ThreeHundredthsOfInches', 'escl:Pixels'),
        ('decimal offset', f'>{x}</pwg:XOffset>', f'>{x}.0</pwg:XOffset>'),
        ('duplicate axes', '<scan:XResolution>1200</scan:XResolution>',
         '<scan:XResolution>1200</scan:XResolution><scan:XResolution>1200</scan:XResolution>'),
        ('anisotropic', '>1200</scan:YResolution>', '>600</scan:YResolution>'),
        ('foreign namespace', f'<pwg:Height>{height}</pwg:Height>', f'<scan:Height>{height}</scan:Height>'),
        ('wrong mode', mode, other_mode),
        ('JPEG', 'image/png', 'image/jpeg'),
        ('non-neutral tone', '</scan:ScanSettings>',
         '<scan:Brightness>1001</scan:Brightness></scan:ScanSettings>'),
    ):
        yield label, ticket.replace(before, after)


def no_worker(root):
    check(not (root / 'worker-started').exists(), 'Unexpected worker launch')


def run(stage, binary, *, rgb):
    if rgb:
        feature, reserve = RGB_FEATURE, 40 * 1024 * 1024
        region, mode, other_mode = (0, 3207, 2550, 300), 'RGB24', 'Grayscale8'
    else:
        feature, reserve = FEATURE, 20 * 1024 * 1024
        region, mode, other_mode = (2250, 0, 300, 3507), 'Grayscale8', 'RGB24'
    ticket = FIXED['TICKET'].replace('Grayscale8', mode)
    for field, value in zip(REGION_FIELDS, region):
        ticket = ticket.replace(f'>300</pwg:{field}>', f'>{value}</pwg:{field}>')
    decoder = stage / 'decode-strip'
    flavor = 'RGB' if rgb else 'GRAY'
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2',
                    f'-DM1136_DECODE_{flavor}_STRIP=1', SMOKE / 'decode-rgb.c',
                    '-lpng', '-o', decoder], check=True, timeout=120)
    fault = fail_reservation(stage, reserve)
    capabilities = None
    for name, strip, env, status in (
        ('disabled', True, {}, 404),
        ('square-only', True, {SQUARE: '1'}, 404),
        ('other-strip-only', True, {FEATURE if rgb else RGB_FEATURE: '1'}, 404),
        ('strict-off', True, {feature: '1', 'M1136_AIRSANE_STRICT_DOCUMENT': '0'}, 404),
        ('missing-preset', False, {feature: '1'}, 503),
        ('reserve-full', True, {feature: '1', 'LD_PRELOAD': str(fault)}, 503),
        ('enabled', True, {feature: '1'}, None),
    ):
        root = stage / name
        library = setup(root, strip=strip, rgb=rgb)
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
                FIXED['rejected'](address, ticket, status=status)
                no_worker(root)
                print(f'{name}: HTTP {status}, Aborted/0, no worker', flush=True)
                continue
            for label, invalid in invalid_tickets(ticket, region, mode, other_mode):
                FIXED['rejected'](address, invalid)
                no_worker(root)
                print(f'{label}: InvalidScanTicket, no worker', flush=True)
            full_scan(root, address, decoder, ticket, reserve, rgb=rgb)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('sha256')
    parser.add_argument('--rgb-bottom-strip', action='store_true')
    args = parser.parse_args()
    check(not Path('/dev/bus/usb').exists(), 'Run the replay without USB device nodes')
    binary = args.binary.resolve(strict=True)
    with binary.open('rb') as raw:
        check(hashlib.file_digest(raw, 'sha256').hexdigest() == args.sha256, 'AirSane binary hash mismatch')
    with TemporaryDirectory(prefix='m1136-escl-strip-') as directory:
        stage = Path(directory)
        try:
            run(stage, binary, rgb=args.rgb_bottom_strip)
        except (RuntimeError, subprocess.SubprocessError):
            for log in sorted(stage.glob('*/daemon.log')):
                print(f'\n{log.parent.name}\n{log.read_text(errors="replace")[-6000:]}', flush=True)
            raise
