"""Exercise exact and invalid eSCL regions against the candidate SANE backend."""
import argparse
import hashlib
from pathlib import Path
import runpy
import struct
import subprocess
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
HTTP_FIXTURE = HERE.parent / 'linux-airsane-service/lineart7-smoke/run.py'


def run(binary, root, include):
    http = runpy.run_path(str(HTTP_FIXTURE))
    check, request, state = (http[name] for name in ('check', 'request', 'job_state'))
    calls = root / 'worker-arguments'
    worker = root / 'worker'
    worker.write_text(f"""#!/usr/bin/python3
from pathlib import Path
import struct
import sys
with Path({str(calls)!r}).open('a') as log:
    print(*sys.argv[1:], file=log)
mode, dpi, top, left, bottom, right = sys.argv[1:7]
dpi, top, left, bottom, right = map(int, (dpi, top, left, bottom, right))
width = ((right - left) * dpi + 99) // 100
height = ((bottom - top) * dpi + 99) // 100
out = sys.stdout.buffer
out.write(struct.pack('>4sIII', b'M113', width, height, 3))
row = bytes((17, 59, 233)) * width
for _ in range(height):
    out.write(row)
""")
    worker.chmod(0o500)
    module = root / 'libsane-m1136.so.1'
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', '-fPIC', '-shared',
                    '-I', include, '-DM1136_SANE_FULL_PLATEN_600=1', f'-DM1136_SANE_WORKER="{worker}"',
                    ROOT / 'driver_reimplementation/native/sane_m1136.c',
                    ROOT / 'driver_reimplementation/native/scan_contrast.c', '-o', module], check=True, timeout=120)
    (root / 'dll.conf').write_text('m1136\n')
    (root / 'ignore.conf').touch()
    (root / 'options.conf').touch()
    calls.touch()

    def region(width=None, height=None, left=None, top=None):
        return ''.join(f'<pwg:{name}>{value}</pwg:{name}>' for name, value in (
            ('XOffset', left), ('YOffset', top), ('Width', width), ('Height', height)) if value is not None)

    def scan(address, dpi, geometry):
        body = f'''<scan:ScanSettings xmlns:scan="http://schemas.hp.com/imaging/escl/2011/05/03"
                   xmlns:pwg="http://www.pwg.org/schemas/2010/12/sm">
          <pwg:InputSource>Platen</pwg:InputSource><scan:ColorMode>RGB24</scan:ColorMode>
          <scan:XResolution>{dpi}</scan:XResolution><scan:YResolution>{dpi}</scan:YResolution>
          <pwg:DocumentFormat>image/png</pwg:DocumentFormat><pwg:ScanRegions><pwg:ScanRegion>
          <pwg:ContentRegionUnits>escl:ThreeHundredthsOfInches</pwg:ContentRegionUnits>
          {geometry}</pwg:ScanRegion></pwg:ScanRegions></scan:ScanSettings>'''
        statuses, headers, _ = request(address, 'POST', '/eSCL/ScanJobs', body.encode('ascii'))
        check(statuses == [201], ('Invalid POST response', statuses))
        location = headers[b'location'].decode('ascii')
        statuses, headers, document = request(address, 'GET', location + '/NextDocument')
        return statuses, headers, document, state(address, location)

    with http['daemon'](binary, root) as address:
        for label, geometry, expected in (
            ('excess width', region(2551, 3507), [503]),
            ('excess height', region(2550, 3508), [503]),
            ('negative origin', region(2551, 3507, left=-1), [503]),
            ('short width', region(2549, 3507), [503]),
            ('shifted origin', region(2549, 3507, left=1), [503]),
            ('unrepresentable width', region(2147483647, 3507), [503]),
            ('overflowed integer', region(2147483648, 3507), [404]),
            ('fractional width', region('2550.000001', 3507), [404]),
            ('invalid exponent', region('1e9999', 3507), [404]),
            ('invalid suffix', region('2550x', 3507), [404]),
            ('empty explicit width', region(height=3507) + '<pwg:Width/>', [404]),
            ('invalid width markup', region(height=3507) + '<pwg:Width value="2551"/>', [404]),
            ('duplicate width', region(2550, 3507) + region(2551), [404]),
        ):
            statuses, _, document, result = scan(address, 600, geometry)
            check(statuses == expected and not document and result == ('Aborted', 0) and not calls.stat().st_size,
                  (label, statuses, len(document), result, calls.read_text()))
            print(f'{label}: HTTP {statuses[-1]}, no worker', flush=True)

        expected_calls = []
        for label, dpi, geometry, size, arguments in (
            ('default region', 150, region(), (1275, 1754), 'RGB8 150 0 0 1169 850'),
            ('offset region', 300, region(1200, 1500, left=300, top=300), (1200, 1500), 'RGB8 300 100 100 600 500'),
            ('exact full platen', 600, region(2550, 3507, left=0, top=0), (5100, 7014),
             'RGB8 600 0 0 1169 850 --profile full-platen-600-rgb-v1'),
        ):
            statuses, headers, document, result = scan(address, dpi, geometry)
            expected_calls.append(arguments)
            check(statuses[-1] == 200 and all(code == 102 for code in statuses[:-1]) and result == ('Completed', 1) and
                  headers.get(b'content-type') == b'image/png' and
                  headers.get(b'content-length') == str(len(document)).encode() and
                  document.startswith(b'\x89PNG\r\n\x1a\n') and struct.unpack_from('>II', document, 16) == size and
                  calls.read_text().splitlines() == expected_calls,
                  (label, statuses, headers, len(document), result, calls.read_text()))
            print(f'{label}: HTTP 200, {size[0]} × {size[1]}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('sha256')
    parser.add_argument('--sane-include', default='/usr/include', type=Path)
    args = parser.parse_args()
    binary = args.binary.resolve(strict=True)
    with binary.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != args.sha256:
            raise ValueError('Candidate binary hash mismatch')
    with TemporaryDirectory(prefix='m1136-escl-region-') as directory:
        run(binary, Path(directory), args.sane_include)


if __name__ == '__main__':
    main()
