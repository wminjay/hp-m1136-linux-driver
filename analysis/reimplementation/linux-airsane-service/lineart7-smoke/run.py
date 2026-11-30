# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise a pinned AirSane lineart7 binary with a synthetic local SANE device."""
import argparse
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import re
import socket
import struct
import subprocess
import time
from xml.etree import ElementTree
import zlib


DEVICE_MODEL = 'M1136Lineart7Smoke'
FAULTS = ('short-full', 'short-partial', 'extra-full', 'extra-partial', 'zero')


def check(condition, detail):
    if not condition:
        raise RuntimeError(detail)


@contextmanager
def daemon(binary, root, *, expected_library=None, extra_args=(), extra_env=()):
    address = root / 'escl.sock'
    check(len(os.fsencode(address)) < 108, 'Use a shorter Linux Unix socket directory')
    env = dict(PATH='/usr/bin:/bin', LANG='C', LC_ALL='C',
               SANE_CONFIG_DIR=str(root), LD_LIBRARY_PATH=str(root),
               M1136_SMOKE_CASE_FILE=str(root / 'case'), M1136_AIRSANE_STRICT_DOCUMENT='1')
    env.update(extra_env)
    with (root / 'daemon.log').open('xb') as log:
        child = subprocess.Popen((str(binary), f'--unix-socket={address}',
            '--mdns-announce=false', '--local-scanners-only=true', '--web-interface=false',
            '--hotplug=false', '--network-hotplug=false', f'--options-file={root / "options.conf"}',
            f'--ignore-list={root / "ignore.conf"}', *extra_args), env=env, cwd=root, stdout=log, stderr=log)
        try:
            for _ in range(200):
                if address.is_socket():
                    break
                check(child.poll() is None, f'Daemon exited. See {log.name}')
                time.sleep(.05)
            else:
                raise RuntimeError(f'No private eSCL socket. See {log.name}')
            if expected_library is not None:
                maps = Path(f'/proc/{child.pid}/maps').read_text().splitlines()
                paths = [line.split(maxsplit=5)[-1] for line in maps]
                loaded = {path for path in paths if Path(path).name.startswith('libsane-m1136.so')}
                check(loaded == {str(expected_library)}, ('Wrong M1136 SANE library mapped', loaded))
            yield address
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=5)


def request(address, method, path, body=b'', protocol='1.1'):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(45)
        connection.connect(str(address))
        header = (f'{method} {path} HTTP/{protocol}\r\nHost: localhost\r\nConnection: close\r\n'
                  f'Content-Type: text/xml\r\nContent-Length: {len(body)}\r\n\r\n')
        connection.sendall(header.encode('ascii') + body)
        with connection.makefile('rb') as wire:
            statuses = []
            while True:
                line = wire.readline()
                match = re.match(rb'^HTTP/1\.[01] ([0-9]{3}) ', line)
                check(match, ('Invalid response line', line))
                status = int(match[1])
                statuses.append(status)
                headers = {}
                while (line := wire.readline()) != b'\r\n':
                    check(b':' in line, ('Invalid response header', line))
                    key, value = line.split(b':', 1)
                    headers[key.lower()] = value.strip()
                if status >= 200:
                    break
                check(not headers.get(b'transfer-encoding') and headers.get(b'content-length', b'0') == b'0',
                      ('Unexpected interim body', headers))
            if headers.get(b'transfer-encoding') == b'chunked':
                content = bytearray()
                while count := int(wire.readline(), 16):
                    block = wire.read(count)
                    check(len(block) == count and wire.read(2) == b'\r\n', 'Truncated HTTP chunk')
                    content.extend(block)
                content = bytes(content)
            else:
                length = int(headers.get(b'content-length', b'-1'))
                content = wire.read(length)
                check(length < 0 or len(content) == length, 'Truncated response body')
    return statuses, headers, content


def submit(address, root, scenario, color='RGB24'):
    (root / 'case').write_text(scenario, encoding='ascii')
    settings = f'''<scan:ScanSettings xmlns:scan="http://schemas.hp.com/imaging/escl/2011/05/03"
               xmlns:pwg="http://www.pwg.org/schemas/2010/12/sm">
      <pwg:InputSource>Platen</pwg:InputSource><scan:ColorMode>{color}</scan:ColorMode>
      <scan:XResolution>150</scan:XResolution><scan:YResolution>150</scan:YResolution>
      <pwg:DocumentFormat>image/png</pwg:DocumentFormat><pwg:ScanRegions><pwg:ScanRegion>
      <pwg:ContentRegionUnits>escl:ThreeHundredthsOfInches</pwg:ContentRegionUnits><pwg:Width>300</pwg:Width>
      <pwg:Height>300</pwg:Height></pwg:ScanRegion></pwg:ScanRegions></scan:ScanSettings>'''
    statuses, headers, _ = request(address, 'POST', '/eSCL/ScanJobs', settings.encode('ascii'))
    check(statuses == [201], ('Failed submit', statuses))
    location = headers[b'location'].decode('ascii')
    check(location.startswith('/eSCL/ScanJobs/'), ('Expected a local job path', location))
    return location


def job_state(address, location):
    statuses, _, raw = request(address, 'GET', '/eSCL/ScannerStatus')
    check(statuses == [200], ('Failed ScannerStatus', statuses))
    for node in ElementTree.fromstring(raw).iterfind('.//{*}JobInfo'):
        if node.findtext('{*}JobUri') == location:
            return node.findtext('{*}JobState'), int(node.findtext('{*}ImagesCompleted'))
    raise RuntimeError(('Job missing from ScannerStatus', location))


def png_rows(document, *, profiles=((3, 2, 8, 2), (3, 2, 1, 0))):
    check(document.startswith(b'\x89PNG\r\n\x1a\n'), 'Invalid PNG signature')
    width, height, depth, color = struct.unpack_from('>IIBB', document, 16)
    check((width, height, depth, color) in profiles, 'Unexpected PNG profile')
    bpp = 3 if color == 2 else 1
    stride = (width * depth * bpp + 7) // 8
    previous = bytes(stride)
    rows, compressed = [], bytearray()
    offset = 8
    while offset < len(document):
        size, kind = struct.unpack_from('>I4s', document, offset)
        chunk = document[offset + 8:offset + 8 + size]
        crc, = struct.unpack_from('>I', document, offset + 8 + size)
        check(crc == zlib.crc32(kind + chunk), ('Bad PNG CRC', kind))
        if kind == b'IDAT':
            compressed.extend(chunk)
        offset += size + 12
        if kind == b'IEND':
            break
    check(kind == b'IEND' and offset == len(document), 'Invalid PNG ending')
    raw = zlib.decompress(compressed)
    check(len(raw) == (stride + 1) * height, 'PNG missing pixels')
    for offset in range(0, len(raw), stride + 1):
        flt = raw[offset]
        check(flt <= 4, 'Invalid PNG filter')
        row = bytearray(raw[offset + 1:offset + stride + 1])
        for index in range(stride):
            a = row[index - bpp] if index >= bpp else 0
            b = previous[index]
            c = previous[index - bpp] if index >= bpp else 0
            paeth = min((a, b, c), key=lambda value: abs(a + b - c - value))
            row[index] = (row[index] + (0, a, b, (a + b) // 2, paeth)[flt]) & 255
        rows.append(bytes(row))
        previous = row
    return depth, rows


def run(root, binary):
    with daemon(binary, root) as address:
        status, _, capabilities = request(address, 'GET', '/eSCL/ScannerCapabilities')
        check(status == [200] and DEVICE_MODEL.encode() in capabilities, 'Synthetic scanner was not discovered')
        (root / 'capabilities.xml').write_bytes(capabilities)
        for scenario in FAULTS:
            location = submit(address, root, scenario)
            statuses, headers, content = request(address, 'GET', location + '/NextDocument')
            state = job_state(address, location)
            check(statuses == [503] and not content and b'content-type' not in headers and state == ('Aborted', 0),
                  (scenario, statuses, headers, len(content), state))
            print(scenario, '503 empty, Aborted/0', flush=True)
        for scenario, color, protocol in (
            ('valid', 'RGB24', '1.1'),
            ('valid', 'BlackAndWhite1', '1.0'),
            ('delay', 'RGB24', '1.1'),
        ):
            location = submit(address, root, scenario, color)
            statuses, headers, content = request(address, 'GET', location + '/NextDocument', protocol=protocol)
            state = job_state(address, location)
            interim = statuses[:-1]
            expected = bool(interim) and all(code == 102 for code in interim) if scenario == 'delay' else not interim
            check(expected and statuses[-1] == 200 and headers.get(b'content-type') == b'image/png' and
                  b'transfer-encoding' not in headers and
                  headers.get(b'content-length') == str(len(content)).encode() and state == ('Completed', 1),
                  (scenario, color, statuses, headers, len(content), state))
            depth, rows = png_rows(content)
            if color == 'RGB24':
                check(depth == 8 and rows == [bytes(range(0, 90, 10)), bytes(range(90, 180, 10))], 'Incorrect RGB pixels')
            else:
                check(depth == 1 and [row[0] & 0xe0 for row in rows] == [0x40, 0xa0], 'Incorrect lineart bits')
            check(request(address, 'GET', location + '/NextDocument')[0] == [404], 'More than one page was published')
            (root / f'{scenario}-{color}.png').write_bytes(content)
            print(scenario, color, statuses, f'{len(content)} exact PNG bytes, Completed/1', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('sha256')
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    binary = args.binary.resolve(strict=True)
    check(re.fullmatch('[0-9a-f]{64}', args.sha256), 'Expected a lowercase SHA-256 pin')
    with binary.open('rb') as stream:
        check(hashlib.file_digest(stream, 'sha256').hexdigest() == args.sha256, 'Candidate binary hash mismatch')
    root = args.output.resolve()
    root.mkdir(mode=0o700)
    os.umask(0o077)
    source = Path(__file__).resolve().with_name('fixture.c')
    module = root / 'libsane-m1136smoke.so.1'
    subprocess.run(('cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2',
                    '-fPIC', '-shared', str(source), '-o', str(module)), check=True)
    (root / 'dll.conf').write_text('m1136smoke\n', encoding='ascii')
    (root / 'ignore.conf').touch()
    (root / 'options.conf').touch()
    print('candidate SHA-256', args.sha256, flush=True)
    run(root, binary)


if __name__ == '__main__':
    main()
