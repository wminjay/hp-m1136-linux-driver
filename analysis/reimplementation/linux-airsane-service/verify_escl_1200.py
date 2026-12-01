# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise private 1200 dpi tickets with real AirSane and SANE in an isolated Linux environment."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
NATIVE = ROOT / 'driver_reimplementation/native'
HTTP = runpy.run_path(str(HERE / 'lineart7-smoke/run.py'))
check, request, job_state = (HTTP[name] for name in ('check', 'request', 'job_state'))
NS = 'http://schemas.hp.com/imaging/escl/2011/05/03'
PWG = 'http://www.pwg.org/schemas/2010/12/sm'
FEATURE = 'M1136_AIRSANE_FIXED_GRAY_1200'
WORKER_ARGS = ['Gray8', '1200', '100', '100', '200', '200', '--profile', 'gray-1200-roi-service-v1']
REGION = '''
 <pwg:ScanRegion>
  <pwg:ContentRegionUnits>escl:ThreeHundredthsOfInches</pwg:ContentRegionUnits>
  <pwg:XOffset>300</pwg:XOffset><pwg:YOffset>300</pwg:YOffset>
  <pwg:Width>300</pwg:Width><pwg:Height>300</pwg:Height>
 </pwg:ScanRegion>'''
TICKET = f'''<scan:ScanSettings xmlns:scan="{NS}" xmlns:pwg="{PWG}">
 <scan:ColorMode>Grayscale8</scan:ColorMode>
 <scan:XResolution>1200</scan:XResolution><scan:YResolution>1200</scan:YResolution>
 <pwg:InputSource>Platen</pwg:InputSource><pwg:DocumentFormat>image/png</pwg:DocumentFormat>
 <pwg:ScanRegions>{REGION}</pwg:ScanRegions>
</scan:ScanSettings>'''


def worker_source(worker_log):
    return f"""#!/usr/bin/python3
import json, struct, sys
sys.path.insert(0, {str(ROOT)!r})
with open({str(worker_log)!r}, 'a') as log:
    print(json.dumps(sys.argv[1:]), file=log)
if sys.argv[1:] == {WORKER_ARGS!r}:
    from test_scan_sane_1200 import Service1200Test, header
    test = Service1200Test()
    test.setUp()
    try:
        test.args[:len(sys.argv)-1] = sys.argv[1:]
        status, frame = test.run_worker()
        assert status == 0
        assert [entry.args for entry in test.service_admission.call_args_list] == [(4,), (4,)]
        assert test.writes(1) == [header(0), header(7,100), test.requested, header(1)]
        assert test.writes(3) == [header(0), header(7,100), test.requested, header(2), header(1)]
        test.lease.settle.assert_called_once()
        qualification = json.loads((test.out / 'qualification.json').read_bytes())['verification']
        capture = json.loads((test.out / 'capture.json').read_bytes())
        assert qualification['protocol_released'] and not qualification['start_sent']
        assert qualification['manifest_sha256'] == capture['qualification_manifest_sha256']
        assert capture['verification']['classification'] == 'known-scan-normal'
        sys.stdout.buffer.write(frame)
    finally:
        test.doCleanups()
else:
    mode, dpi, left, top, right, bottom = sys.argv[1:]
    assert mode == 'Gray8' and dpi in ('75', '150', '300', '600'), sys.argv
    assert (left, top, right, bottom) == ('100', '100', '200', '200'), sys.argv
    size = int(dpi)
    sys.stdout.buffer.write(struct.pack('>4sIII', b'M113', size, size, 1) + bytes([71]) * size**2)
"""


def configure_backend(stage):
    stage.mkdir()
    (stage / 'dll.conf').write_text('m1136\n')
    for name in ('options.conf', 'ignore.conf'):
        (stage / name).touch()


def setup(stage, worker_log, candidate):
    configure_backend(stage)
    worker = stage / 'worker'
    worker.write_text(worker_source(worker_log))
    worker.chmod(0o500)
    library = stage / 'libsane-m1136.so.1'
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', '-fPIC', '-shared',
                    '-Wl,-z,defs', f'-DM1136_SANE_1200_GRAY_ROI={int(candidate)}',
                    f'-DM1136_SANE_WORKER="{worker}"', NATIVE / 'sane_m1136.c',
                    NATIVE / 'scan_contrast.c', '-o', library], check=True, timeout=120)
    return library


def document(address, ticket):
    statuses, headers, _ = request(address, 'POST', '/eSCL/ScanJobs', ticket.encode())
    check(statuses == [201], statuses)
    location = headers[b'location'].decode('ascii')
    check(location.startswith('/eSCL/ScanJobs/'), location)
    statuses, headers, png = request(address, 'GET', location + '/NextDocument')
    return statuses, headers, png, job_state(address, location), location


def rejected(address, ticket, *, status=404):
    statuses, headers, content, state, location = document(address, ticket)
    check(statuses == [status] and not content and b'content-type' not in headers
          and state == ('Aborted', 0), (statuses, headers, len(content), state))
    if status == 404:
        _, _, report = request(address, 'GET', '/eSCL/ScannerStatus')
        node, = (item for item in ElementTree.fromstring(report).iterfind('.//{*}JobInfo')
                 if item.findtext('{*}JobUri') == location)
        check(node.findtext('.//{*}JobStateReason') == 'InvalidScanTicket', report)


def scanned(address, ticket, row):
    statuses, headers, content, state, location = document(address, ticket)
    check(statuses[-1] == 200 and all(code == 102 for code in statuses[:-1]) and state == ('Completed', 1)
          and headers.get(b'content-type') == b'image/png' and b'transfer-encoding' not in headers
          and int(headers[b'content-length']) == len(content), (statuses, headers, len(content), state))
    size = len(row)
    _, rows = HTTP['png_rows'](content, profiles=((size, size, 8, 0),))
    check(rows == [row] * size, ('Incorrect Gray8 pixels', size))
    check(request(address, 'GET', location + '/NextDocument')[0] == [404], 'Another page was offered')


def malformed_tickets():
    for label, before, after in (
        ('rounded DPI', '>1200<', '>1199.6<'),
        ('decimal DPI', '>1200<', '>1200.0<'),
        ('numeric prefix', '>1200<', '>1200junk<'),
        ('nonnumeric DPI', '>1200<', '>invalid1200<'),
        ('overflow DPI', '>1200<', '>1e9999<'),
        ('anisotropic', '1200</scan:YResolution>', '600</scan:YResolution>'),
        ('Y only', '<scan:XResolution>1200</scan:XResolution>', ''),
        ('duplicate axis', '<scan:XResolution>1200', '<scan:XResolution>600</scan:XResolution><scan:XResolution>1200'),
        ('wrong root namespace', '<scan:ScanSettings', '<pwg:ScanSettings'),
        ('foreign axis namespace', '<scan:XResolution>1200</scan:XResolution>',
         '<pwg:XResolution>1200</pwg:XResolution>'),
        ('nested axis', '<scan:XResolution>1200</scan:XResolution>',
         '<scan:Wrapper><scan:XResolution>1200</scan:XResolution></scan:Wrapper>'),
        ('second region', REGION, REGION * 2),
        ('missing width', '<pwg:Width>300</pwg:Width>', ''),
        ('decimal offset', '>300</pwg:XOffset>', '>300.0</pwg:XOffset>'),
        ('nearby offset', '>300</pwg:XOffset>', '>299</pwg:XOffset>'),
        ('nearby height', '>300</pwg:Height>', '>301</pwg:Height>'),
        ('pixel units', 'escl:ThreeHundredthsOfInches', 'escl:Pixels'),
        ('unknown units', 'escl:ThreeHundredthsOfInches', 'custom'),
        ('RGB', 'Grayscale8', 'RGB24'),
        ('lineart', 'Grayscale8', 'BlackAndWhite1'),
        ('feeder', '>Platen<', '>Feeder<'),
        ('preview', '</scan:ScanSettings>', '<scan:Intent>Preview</scan:Intent></scan:ScanSettings>'),
        ('JPEG', 'image/png', 'image/jpeg'),
        ('missing format', '<pwg:DocumentFormat>image/png</pwg:DocumentFormat>', ''),
        ('format alias', '<pwg:DocumentFormat>', '<pwg:DocumentFormatExt>'),
        ('malformed XML', '</scan:ScanSettings>', ''),
    ):
        changed = TICKET.replace(before, after)
        if label == 'wrong root namespace':
            changed = changed.replace('</scan:ScanSettings>', '</pwg:ScanSettings>')
        if label == 'format alias':
            changed = changed.replace('</pwg:DocumentFormat>', '</pwg:DocumentFormatExt>')
        yield label, changed
    yield 'axis names in wrong case', TICKET.replace('XResolution', 'xresolution').replace('YResolution', 'yresolution')
    yield 'equivalent pixel ROI', TICKET.replace('escl:ThreeHundredthsOfInches', 'escl:Pixels').replace('>300<', '>1200<')
    right_strip = REGION.replace('>300</pwg:XOffset>', '>2250</pwg:XOffset>').replace(
        '>300</pwg:YOffset>', '>0</pwg:YOffset>').replace('>300</pwg:Height>', '>3507</pwg:Height>')
    yield 'gray right-edge strip', TICKET.replace(REGION, right_strip)
    bottom_strip = REGION.replace('>300</pwg:XOffset>', '>0</pwg:XOffset>').replace(
        '>300</pwg:YOffset>', '>3207</pwg:YOffset>').replace('>300</pwg:Width>', '>2550</pwg:Width>')
    yield 'RGB bottom strip', TICKET.replace(REGION, bottom_strip).replace('Grayscale8', 'RGB24')


def run_cases(stage, binary, calls, setup_backend, *, historical=None, test_missing=True, compare_missing=True,
              missing_resolutions=None):
    capabilities = None
    for name, selected_binary, backend_flag, env, error in (
        ('historical', historical, False, {}, None),
        ('disabled', binary, True, {}, 404),
        ('strict-off', binary, True, {FEATURE: '1', 'M1136_AIRSANE_STRICT_DOCUMENT': '0'}, 404),
        ('missing-preset', binary, False, {FEATURE: '1'}, 503),
        ('enabled', binary, True, {FEATURE: '1'}, None),
    ):
        if selected_binary is None or (name == 'missing-preset' and not test_missing):
            continue
        root = stage / name
        library = setup_backend(root, backend_flag)
        with HTTP['daemon'](selected_binary, root, expected_library=library, extra_env=env) as address:
            statuses, _, payload = request(address, 'GET', '/eSCL/ScannerCapabilities')
            node = ElementTree.fromstring(payload)
            for axis in ('X', 'Y'):
                resolutions = {n.text for n in node.iter(f'{{{NS}}}{axis}Resolution')}
                expected = missing_resolutions if name == 'missing-preset' and missing_resolutions is not None else {
                    '75', '150', '300', '600'}
                check(resolutions == expected, resolutions)
            check(statuses == [200], statuses)
            if name != 'missing-preset' or compare_missing:
                check(capabilities is None or capabilities == payload,
                      'ScannerCapabilities changed across candidate settings')
                capabilities = payload
            if error is not None:
                rejected(address, TICKET, status=error)
                check(not calls.read_bytes(), (name, calls.read_text()))
                print(f'{name}: HTTP {error}, Aborted/0, no worker', flush=True)
            if name != 'enabled':
                continue
            for label, ticket in malformed_tickets():
                rejected(address, ticket)
                check(not calls.read_bytes(), (label, calls.read_text()))
                print(f'{label}: InvalidScanTicket, no worker', flush=True)
            expected_calls = []
            for dpi in (75, 150, 300, 600, 1200, 150):
                row = bytes([71]) * dpi if dpi != 1200 else bytes(range(250)) * 4 + bytes(range(200))
                scanned(address, TICKET.replace('>1200<', f'>{dpi}<'), row)
                expected_calls.append(WORKER_ARGS if dpi == 1200 else ['Gray8', str(dpi), '100', '100', '200', '200'])
                check([json.loads(line) for line in calls.read_text().splitlines()] == expected_calls, calls.read_text())
                print(f'{dpi} dpi: {dpi} × {dpi} exact Gray8 pixels, Completed/1, one worker and no second document',
                      flush=True)


def run(stage, binary, historical):
    calls = stage / 'worker.log'
    calls.touch()
    run_cases(stage, binary, calls, lambda root, candidate: setup(root, calls, candidate), historical=historical)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('sha256')
    parser.add_argument('--historical', nargs=2, metavar=('BINARY', 'SHA256'))
    args = parser.parse_args()

    def verify(path, pin):
        path = Path(path).resolve(strict=True)
        check(hashlib.sha256(path.read_bytes()).hexdigest() == pin, ('Unexpected AirSane binary hash', path))
        return path

    binary = verify(args.binary, args.sha256)
    historical = verify(*args.historical) if args.historical else None
    with TemporaryDirectory(prefix='m1136-escl-1200-') as directory:
        stage = Path(directory)
        try:
            run(stage, binary, historical)
        except (RuntimeError, subprocess.SubprocessError):
            for log in sorted(stage.glob('*/daemon.log')):
                print(f'\n{log.parent.name}\n{log.read_text(errors="replace")[-7000:]}', flush=True)
            raise


if __name__ == '__main__':
    main()
