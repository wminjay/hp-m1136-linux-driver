#!/usr/bin/env python3
"""One user-positioned ID-card face via existing AirSane, LOCAL ONLY.

Run on Pi through SSH stdin; does not deploy a service or use the experimental
USB backend. Defaults to preview. No retries, service changes, OCR or printing.
Never emit image bytes or personal text to stdout: metadata only.
"""
import argparse
import datetime
import hashlib
import http.client
import json
import os
from pathlib import Path
import platform
import re
import stat
import struct
import subprocess
import time
import urllib.parse
import xml.etree.ElementTree as ET

# Existing AirSane binds eth0's address, not 127.0.0.1. This request runs
# on the same Pi; image transfer to Mac happens separately through SSH.
SERVICE_HOST = '192.168.100.30'

SETTINGS = b'''<?xml version="1.0" encoding="UTF-8"?>
<scan:ScanSettings xmlns:scan="http://schemas.hp.com/imaging/escl/2011/05/03" xmlns:pwg="http://www.pwg.org/schemas/2010/12/sm">
<pwg:Version>2.0</pwg:Version><scan:Intent>TextAndGraphic</scan:Intent>
<scan:ScanRegions><scan:ScanRegion><scan:ContentRegionUnits>escl:ThreeHundredthsOfInches</scan:ContentRegionUnits>
<pwg:Height>3508</pwg:Height><pwg:Width>2480</pwg:Width><pwg:XOffset>0</pwg:XOffset><pwg:YOffset>0</pwg:YOffset>
</scan:ScanRegion></scan:ScanRegions><pwg:InputSource>Platen</pwg:InputSource>
<scan:ColorMode>Grayscale8</scan:ColorMode><scan:XResolution>300</scan:XResolution><scan:YResolution>300</scan:YResolution>
<pwg:DocumentFormat>image/png</pwg:DocumentFormat></scan:ScanSettings>'''


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--execute', action='store_true')
    ap.add_argument('--session', required=True)
    ap.add_argument('--face', choices=('front', 'back'), required=True)
    args = ap.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9-]{1,64}', args.session):
        raise SystemExit('Invalid session identifier')
    if not args.execute:
        print(json.dumps({'mode': 'preview', 'face': args.face, 'dpi': 300,
                          'pixels': [2480, 3508], 'color': 'Grayscale8', 'format': 'PNG',
                          'one_scan_only': True, 'service_changes': False}))
        return 0
    if platform.system() != 'Linux' or str(Path.home()) != '/home/jamie':
        raise SystemExit('Expected existing Pi account; refusing elsewhere')
    os.umask(0o077)
    root = Path('/home/jamie/printpi-setup/id-copy')
    root.mkdir(mode=0o700, exist_ok=True)
    dest = root / args.session
    dest.mkdir(mode=0o700, exist_ok=True)
    for path in (root, dest):
        s = path.lstat()
        if not stat.S_ISDIR(s.st_mode) or s.st_uid != os.getuid() or stat.S_IMODE(s.st_mode) != 0o700:
            raise SystemExit('Private owned directory required')
    report_path = dest / (args.face + '.json')
    # Once a face has any attempt record it is never automatically rescanned.
    with report_path.open('x') as f:
        f.write('{}\n')
    record = {'face': args.face, 'session': args.session, 'started': datetime.datetime.now().astimezone().isoformat(),
              'dpi': 300, 'mode': 'Grayscale8', 'requested_pixels': [2480, 3508],
              'backend': 'existing AirSane/HPLIP, not reimplemented driver',
              'services_modified': False, 'print_requested': False, 'phase': 'precheck'}
    def save():
        temp = dest / (args.face + '.report.tmp')
        with temp.open('w') as f:
            json.dump(record, f, indent=2); f.write('\n'); f.flush(); os.fsync(f.fileno())
        os.replace(temp, report_path)
    def run(command):
        p = subprocess.run(command, capture_output=True, text=True, timeout=8,
                           env={**os.environ, 'LC_ALL': 'C'})
        if p.returncode:
            raise RuntimeError('Precheck command failed: ' + command[0])
        return p.stdout.strip()
    def small_request(method, path, body=None):
        conn = http.client.HTTPConnection(SERVICE_HOST, 8090, timeout=15)
        try:
            headers = {'Content-Type': 'text/xml; charset=utf-8'} if body is not None else {}
            conn.request(method, path, body=body, headers=headers)
            reply = conn.getresponse()
            data = reply.read(65537)
            if len(data) > 65536:
                raise RuntimeError('Metadata response budget')
            return reply.status, dict(reply.getheaders()), data
        finally:
            conn.close()
    try:
        save()
        for unit in ('cups.service', 'airsaned.service'):
            if run(['systemctl', 'show', unit, '--property=ActiveState', '--value']) != 'active':
                raise RuntimeError('Existing service not active; not starting it')
        if not stat.S_ISSOCK(Path('/run/cups/cups.sock').stat().st_mode):
            raise RuntimeError('Existing CUPS socket missing')
        if run(['lpstat', '-h', '/run/cups/cups.sock', '-W', 'not-completed', '-o', 'HP_M1136']):
            raise RuntimeError('Pending print jobs; refusing competing scan')
        status, _, body = small_request('GET', '/eSCL/ScannerStatus')
        if status != 200:
            raise RuntimeError('Scanner status unavailable')
        tree = ET.fromstring(body)
        states = [e.text for e in tree.iter() if e.tag.rsplit('}', 1)[-1] == 'State']
        job_states = [e.text for e in tree.iter() if e.tag.rsplit('}', 1)[-1] == 'JobState']
        if states != ['Idle'] or any(s not in ('Completed', 'Canceled', 'Aborted') for s in job_states):
            raise RuntimeError('Scanner not confirmed idle')
        record['status_before'] = states[0]
        with (dest / (args.face + '.settings.xml')).open('xb') as f:
            f.write(SETTINGS)
        record['phase'] = 'creating_job_once'; save()
        status, headers, _ = small_request('POST', '/eSCL/ScanJobs', SETTINGS)
        record['create_http_status'] = status
        if status != 201:
            raise RuntimeError('Job not accepted; not retrying')
        location = next((v for k, v in headers.items() if k.lower() == 'location'), '')
        uri = urllib.parse.urlsplit(location)
        if (uri.netloc and uri.netloc not in ('127.0.0.1:8090', '192.168.100.30:8090', 'printpi.local:8090')) or uri.query or uri.fragment or not re.fullmatch(r'/eSCL/ScanJobs/[A-Za-z0-9-]+', uri.path):
            raise RuntimeError('Unexpected job location; not following it')
        record['job_path'] = uri.path
        record['phase'] = 'receiving_single_document'; save()
        partial = dest / (args.face + '.partial.png')
        conn = http.client.HTTPConnection(SERVICE_HOST, 8090, timeout=180)
        started = time.monotonic()
        try:
            conn.request('GET', uri.path + '/NextDocument')
            reply = conn.getresponse()
            record['document_http_status'] = reply.status
            record['content_type'] = reply.getheader('Content-Type')
            if reply.status != 200 or (record['content_type'] or '').split(';')[0] != 'image/png':
                raise RuntimeError('No complete PNG response; no second GET')
            total = 0
            h = hashlib.sha256()
            with partial.open('xb') as f:
                while True:
                    if time.monotonic() - started > 220:
                        raise TimeoutError('Scan receive budget exceeded; outcome not retried')
                    data = reply.read(65536)
                    if not data:
                        break
                    total += len(data)
                    if total > 48*1024*1024:
                        raise RuntimeError('PNG byte budget exceeded')
                    f.write(data); h.update(data)
                f.flush(); os.fsync(f.fileno())
        finally:
            conn.close()
        with partial.open('rb') as f:
            head = f.read(33); f.seek(-12, os.SEEK_END); tail = f.read(12)
        if head[:8] != b'\x89PNG\r\n\x1a\n' or head[12:16] != b'IHDR' or tail != b'\0\0\0\0IEND\xaeB`\x82':
            raise RuntimeError('Incomplete PNG framing; partial retained')
        width, height = struct.unpack('>II', head[16:24])
        if not (0 < width <= 10000 and 0 < height <= 10000) or (head[24], head[25]) != (8, 0):
            raise RuntimeError('Unexpected scan dimensions/format; raw file retained')
        record['dimensions_match_request'] = (width, height) == (2480, 3508)
        image = dest / (args.face + '.png')
        partial.rename(image)
        record.update(phase='image_received', image_path=str(image), bytes=total,
                      sha256=h.hexdigest(), width=width, height=height,
                      scan_seconds=round(time.monotonic()-started, 3),
                      visual_completeness_confirmed=False)
        record['finished'] = datetime.datetime.now().astimezone().isoformat(); save()
        # Metadata only. Image bytes are never printed by this program.
        print(json.dumps(record))
        return 0
    except Exception as exc:
        record['phase_at_error'] = record['phase']
        record['phase'] = 'failed_or_unknown'
        record['error'] = type(exc).__name__ + ': ' + str(exc)
        record['finished'] = datetime.datetime.now().astimezone().isoformat()
        save(); print(json.dumps(record))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
