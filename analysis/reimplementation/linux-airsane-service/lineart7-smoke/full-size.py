#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify full-size eSCL delivery through the real SANE frontend and a synthetic worker."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import struct
import subprocess
import sys
import time

from run import check, daemon, job_state, request


WIDTH, HEIGHT, COMPONENTS = 5100, 7014, 3
ROW_BYTES = WIDTH * COMPONENTS
PROFILE = 'full-platen-600-rgb-v1'
FIXED_WORKER = Path('/usr/bin/m1136-sane-capture-worker')
USB_NODES = Path('/dev/bus/usb')
SETTINGS = b'''<scan:ScanSettings xmlns:scan="http://schemas.hp.com/imaging/escl/2011/05/03"
             xmlns:pwg="http://www.pwg.org/schemas/2010/12/sm">
  <pwg:InputSource>Platen</pwg:InputSource><scan:ColorMode>RGB24</scan:ColorMode>
  <scan:XResolution>600</scan:XResolution><scan:YResolution>600</scan:YResolution>
  <pwg:DocumentFormat>image/png</pwg:DocumentFormat>
  <pwg:ScanRegions><pwg:ScanRegion>
    <pwg:ContentRegionUnits>escl:ThreeHundredthsOfInches</pwg:ContentRegionUnits>
    <pwg:XOffset>0</pwg:XOffset><pwg:YOffset>0</pwg:YOffset>
    <pwg:Width>2550</pwg:Width><pwg:Height>3507</pwg:Height>
  </pwg:ScanRegion></pwg:ScanRegions></scan:ScanSettings>'''


def worker(receipt, arguments):
    expected = ['RGB8', '600', '0', '0', '1169', '850', '--profile', PROFILE]
    check(arguments == expected, ('Unexpected SANE worker request', arguments))
    pixels = sys.stdout.buffer
    pixels.write(struct.pack('>4sIII', b'M113', WIDTH, HEIGHT, COMPONENTS))
    digest = hashlib.sha256()
    for row in range(HEIGHT):
        # Deterministic high-entropy rows exercise file-backed document delivery.
        data = hashlib.shake_256(struct.pack('>I', row)).digest(ROW_BYTES)
        digest.update(data)
        pixels.write(data)
    pixels.flush()
    with receipt.open('x', encoding='ascii') as result:
        json.dump(dict(arguments=arguments, pixel_bytes=ROW_BYTES * HEIGHT, pixel_sha256=digest.hexdigest()), result)


def sha256_file(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def worker_script(receipt):
    arguments = shlex.join((sys.executable, str(Path(__file__).resolve()), '--worker', str(receipt.resolve())))
    return f'#!/bin/sh\nexec {arguments} "$@"\n'.encode('utf-8')


def write_worker(destination, receipt):
    with destination.open('xb') as stream:
        stream.write(worker_script(receipt))
    destination.chmod(0o500)


def check_fixed_worker(receipt):
    if os.path.lexists(USB_NODES):
        check(not USB_NODES.is_symlink() and USB_NODES.is_mount() and not any(USB_NODES.iterdir()),
              'Prebuilt mode requires /dev/bus/usb to be absent or masked by an empty mount')
    check(not FIXED_WORKER.is_symlink() and FIXED_WORKER.is_file() and os.access(FIXED_WORKER, os.X_OK),
          'Prebuilt mode requires a regular executable synthetic worker at the packaged path')
    check(os.statvfs(FIXED_WORKER).f_flag & os.ST_RDONLY,
          'Prebuilt mode requires the synthetic worker on a read-only mount')
    expected = worker_script(receipt)
    with FIXED_WORKER.open('rb') as stream:
        check(stream.read(len(expected) + 1) == expected, 'Fixed worker does not match the synthetic fixture')
    return hashlib.sha256(expected).hexdigest()


def download(address, location, output, headers_file, *, min_size=100 * 1024 * 1024):
    start = time.monotonic()
    subprocess.run(('curl', '--disable', '--silent', '--show-error', '--noproxy', '*',
                    '--max-time', '900', '--unix-socket', str(address),
                    '--dump-header', str(headers_file), '--output', str(output),
                    'http://localhost' + location + '/NextDocument'), check=True, timeout=910)
    blocks = headers_file.read_bytes().strip().split(b'\r\n\r\n')
    codes = []
    for block in blocks:
        match = re.match(rb'^HTTP/1\.[01] ([0-9]{3}) ', block)
        check(match, ('Invalid response', block))
        codes.append(int(match[1]))
    check(codes[-1:] == [200] and all(code == 102 for code in codes[:-1]), codes)
    final = {}
    for header in blocks[-1].split(b'\r\n')[1:]:
        field, value = header.split(b':', 1)
        key = field.lower()
        check(key not in final, ('Duplicate response header', key))
        final[key] = value.strip()
    size = output.stat().st_size
    check(final.get(b'content-type') == b'image/png' and b'transfer-encoding' not in final and
          final.get(b'content-length') == str(size).encode() and size >= min_size,
          ('Expected a complete high-entropy PNG with a fixed length', codes, final, size))
    return dict(http=codes, png_bytes=size, delivery_seconds=round(time.monotonic() - start, 3))


def run(args):
    binary = args.binary.resolve(strict=True)
    check(re.fullmatch('[0-9a-f]{64}', args.sha256), 'Expected a lowercase SHA-256 pin')
    check(sha256_file(binary) == args.sha256, 'AirSane binary hash mismatch')
    root = args.output.resolve()
    receipt = root / 'worker.json'
    pins = {}
    if args.sane_library_sha256 is not None:
        check(re.fullmatch('[0-9a-f]{64}', args.sane_library_sha256), 'Expected a lowercase SANE library SHA-256 pin')
        check(args.sane_source.is_file(), 'Expected a regular prebuilt SANE library')
        pins = dict(airsane_sha256=args.sha256, sane_library_sha256=args.sane_library_sha256,
                    synthetic_worker_sha256=check_fixed_worker(receipt))

    root.mkdir(mode=0o700)
    os.umask(0o077)
    flags = ('cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2')
    source = Path(__file__).resolve().parent
    library = root / 'libsane-m1136.so.1'
    if pins:
        shutil.copyfile(args.sane_source, library)
        check(sha256_file(library) == args.sane_library_sha256, 'Prebuilt SANE library hash mismatch')
    else:
        launch = root / 'synthetic-worker'
        write_worker(launch, receipt)
        native_sources = [args.sane_source]
        contrast_source = args.sane_source.with_name('scan_contrast.c')
        if contrast_source.is_file():
            native_sources.append(contrast_source)
        subprocess.run((*flags, '-fPIC', '-shared', '-Wl,-z,defs', f'-DM1136_SANE_WORKER="{launch}"',
                        '-DM1136_SANE_FULL_PLATEN_600=1', *native_sources, '-o', library), check=True, timeout=120)
    png_flags = subprocess.check_output(('pkg-config', '--cflags', '--libs', 'libpng'), text=True)
    decoder = root / 'decode-rgb'
    subprocess.run((*flags, str(source / 'decode-rgb.c'), *shlex.split(png_flags), '-o', str(decoder)),
                   check=True, timeout=120)
    (root / 'dll.conf').write_text('m1136\n', encoding='ascii')
    (root / 'ignore.conf').touch()
    (root / 'options.conf').touch()
    output = root / 'document.png'
    with daemon(binary, root, expected_library=library if pins else None) as address:
        codes, headers, _ = request(address, 'POST', '/eSCL/ScanJobs', SETTINGS)
        check(codes == [201], ('Full-platen job rejected', codes))
        location = headers[b'location'].decode('ascii')
        check(re.fullmatch(r'/eSCL/ScanJobs/[a-f0-9-]+', location), ('Unexpected job URI', location))
        facts = download(address, location, output, root / 'document.http')
        check(job_state(address, location) == ('Completed', 1), 'Expected one completed page')
        check(request(address, 'GET', location + '/NextDocument')[0] == [404], 'Job delivered more than one page')

    raw = json.loads(receipt.read_bytes())
    with subprocess.Popen((str(decoder), str(output)), stdout=subprocess.PIPE) as child:
        digest = hashlib.file_digest(child.stdout, 'sha256').hexdigest()
        check(child.wait() == 0, 'Independent RGB PNG decoder failed')
    check(digest == raw['pixel_sha256'] and raw['pixel_bytes'] == ROW_BYTES * HEIGHT,
          ('Decoded and synthetic RGB payloads differ', digest, raw))
    print(json.dumps(dict(facts, width=WIDTH, height=HEIGHT, png_sha256=sha256_file(output), **raw, **pins),
                     sort_keys=True), flush=True)


if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == '--worker':
        worker(Path(sys.argv[2]), sys.argv[3:])
    elif len(sys.argv) > 1 and sys.argv[1] == '--make-worker':
        parser = argparse.ArgumentParser(description='Create the exact synthetic worker for the isolated runner.')
        parser.add_argument('destination', type=Path)
        parser.add_argument('receipt', type=Path)
        write_worker(**vars(parser.parse_args(sys.argv[2:])))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument('binary', type=Path)
        parser.add_argument('sha256')
        parser.add_argument('sane_source', type=Path, help='SANE source, or library with --sane-library-sha256')
        parser.add_argument('output', type=Path)
        parser.add_argument('--sane-library-sha256', help='SHA-256 pin for an already built SANE library')
        run(parser.parse_args())
