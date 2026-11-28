#!/usr/bin/env python3
"""Single explicitly authorized flatbed scan, 150 dpi grayscale A4.

Dry-run unless --execute. No network sharing, firmware work or printer settings.
A scan initializes and moves the scanner; it is NOT a read-only status query.
"""
from __future__ import annotations
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import pwd
import struct
import subprocess
import time

from query_printer import QUEUE, URI, command

DEVICE = URI.replace('hp:', 'hpaio:', 1)
SCAN_COMMAND = ['/usr/bin/scanimage', '--device-name='+DEVICE,
                '--source=Flatbed', '--mode=Gray', '--resolution=150',
                '-l', '0', '-t', '0', '-x', '210', '-y', '297', '--format=png']


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--execute', action='store_true')
    args = ap.parse_args()
    if not args.execute:
        print(json.dumps({'mode': 'dry-run', 'command': SCAN_COMMAND}, indent=2))
        return 0
    if os.geteuid() != 0:
        raise SystemExit('Run via sudo on the Pi')
    if command('/usr/bin/lpstat', '-W', 'not-completed', '-o', QUEUE):
        raise SystemExit('Refusing: unfinished print jobs')
    before = command('/usr/bin/lpstat', '-p', QUEUE)
    if ' is idle.' not in before or 'enabled since' not in before:
        raise SystemExit('Refusing: queue is not idle/enabled')
    if URI not in command('/usr/bin/lpstat', '-v', QUEUE):
        raise SystemExit('Unexpected print device URI')

    account = pwd.getpwnam('jamie')
    os.umask(0o077)
    dest = Path('/home/jamie/printpi-setup/scans')
    dest.mkdir(mode=0o700, exist_ok=True)
    os.chown(dest, account.pw_uid, account.pw_gid)
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    stem = dest / ('m1136-gray-150dpi-'+stamp)
    image = stem.with_suffix('.png')
    partial = stem.with_suffix('.partial.png')
    log = stem.with_suffix('.stderr.txt')
    report_path = stem.with_suffix('.json')
    report = {'started': datetime.datetime.now().astimezone().isoformat(),
              'command': SCAN_COMMAND, 'before': before, 'resolution_dpi': 150,
              'mode': 'Gray', 'area_mm': [210, 297], 'errors': []}
    paused = False
    try:
        paused = True
        command('/usr/sbin/cupsdisable', '-r', 'One authorized flatbed test scan', QUEUE)
        if command('/usr/bin/lpstat', '-W', 'not-completed', '-o', QUEUE):
            raise RuntimeError('A print job arrived; aborting scan')
        started = time.monotonic()
        with partial.open('xb') as out, log.open('x') as err:
            proc = subprocess.run(['/usr/bin/timeout', '--signal=INT', '--kill-after=10s', '180s'] + SCAN_COMMAND,
                                  stdout=out, stderr=err, stdin=subprocess.DEVNULL, timeout=205,
                                  env={**os.environ, 'LC_ALL': 'C'})
        report['scan_exit_code'] = proc.returncode
        report['scan_seconds'] = round(time.monotonic()-started, 3)
        report['stderr'] = log.read_text(errors='replace')
        if proc.returncode != 0:
            raise RuntimeError('scanimage failed; partial file retained, no automatic retry')
        with partial.open('rb') as src:
            header = src.read(33)
            src.seek(-12, os.SEEK_END)
            end = src.read(12)
        if header[:8] != b'\x89PNG\r\n\x1a\n' or header[12:16] != b'IHDR' or end != b'\x00\x00\x00\x00IEND\xaeB`\x82':
            raise RuntimeError('Invalid/incomplete PNG framing')
        width, height = struct.unpack('>II', header[16:24])
        if width < 1 or height < 1:
            raise RuntimeError('Empty PNG')
        report['image'] = {'path': str(image), 'width': width, 'height': height,
                           'bit_depth': header[24], 'color_type': header[25],
                           'bytes': partial.stat().st_size}
        with partial.open('rb') as src:
            report['image']['sha256'] = hashlib.file_digest(src, 'sha256').hexdigest()
        partial.rename(image)
    except Exception as exc:
        report['errors'].append(f'{type(exc).__name__}: {exc}')
    finally:
        if paused:
            try:
                command('/usr/sbin/cupsenable', QUEUE)
                report['after'] = command('/usr/bin/lpstat', '-p', QUEUE)
            except Exception as exc:
                report['errors'].append(f'QUEUE RESTORE FAILED: {exc}')
        report['finished'] = datetime.datetime.now().astimezone().isoformat()
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
        for path in (image, partial, log, report_path):
            if path.exists():
                os.chown(path, account.pw_uid, account.pw_gid)
        print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    return 1 if report['errors'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
