# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify M1136 eSCL tone negotiation with SANE's real escl network backend."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
NATIVE = ROOT / 'driver_reimplementation/native'
HTTP = runpy.run_path(str(HERE / 'lineart7-smoke/run.py'))
DIRECT = runpy.run_path(str(HERE.parent / 'linux-sane-backend/verify_contrast.py'))
NS = 'http://schemas.hp.com/imaging/escl/2011/05/03'
PWG = 'http://www.pwg.org/schemas/2010/12/sm'
WIDTH = HEIGHT = 75


def raw_pixels(components):
    size = WIDTH * HEIGHT * components
    return (bytes(range(256)) * (size // 256 + 1))[:size]


def run(stage, args):
    service = stage / 'server'
    client = stage / 'client'
    service.mkdir()
    client.mkdir()
    calls = service / 'worker.log'
    calls.touch()
    worker = service / 'worker'
    worker.write_text(f"""#!/usr/bin/python3
import hashlib, json, struct, sys
mode, dpi, top, left, bottom, right = sys.argv[1:]
dpi, top, left, bottom, right = map(int, (dpi, top, left, bottom, right))
width = ((right - left) * dpi + 99) // 100
height = ((bottom - top) * dpi + 99) // 100
components = {{'Gray8': 1, 'Lineart': 1, 'RGB8': 3}}[mode]
size = width * height * components
pixels = (bytes(range(256)) * (size // 256 + 1))[:size]
with open({str(calls)!r}, 'a') as log:
    print(json.dumps([sys.argv[1:], hashlib.sha256(pixels).hexdigest()]), file=log)
sys.stdout.buffer.write(struct.pack('>4sIII', b'M113', width, height, components) + pixels)
""")
    worker.chmod(0o500)
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', '-fPIC', '-shared',
                    '-Wl,-z,defs', '-I', args.sane_include, f'-DM1136_SANE_WORKER="{worker}"',
                    NATIVE / 'sane_m1136.c', NATIVE / 'scan_contrast.c',
                    '-o', service / 'libsane-m1136.so.1'], check=True, timeout=120)
    (service / 'dll.conf').write_text('m1136\n')
    (service / 'ignore.conf').touch()
    (client / 'dll.conf').write_text('escl\n')
    # The backend's explicit Unix socket address does not require discovery.
    (client / 'escl.conf').touch()

    check, request, job_state = (HTTP[name] for name in ('check', 'request', 'job_state'))
    tables = DIRECT['lookup_tables']()
    expected_calls = []

    def check_worker(components=None):
        if components:
            mode = 'Gray8' if components == 1 else 'RGB8'
            expected_calls.append([[mode, '75', '0', '0', '100', '100'],
                                   hashlib.sha256(raw_pixels(components)).hexdigest()])
        observed = [json.loads(line) for line in calls.read_text().splitlines()]
        check(observed == expected_calls, (observed, expected_calls))

    def capabilities(address, brightness, contrast):
        status, _, document = request(address, 'GET', '/eSCL/ScannerCapabilities')
        check(status == [200], status)
        root = ElementTree.fromstring(document)
        for name, normal in (('BrightnessSupport', brightness), ('ContrastSupport', contrast)):
            nodes = root.findall(f'{{{NS}}}{name}')
            check(len(nodes) == 1, (name, nodes))
            values = {node.tag: node.text for node in nodes[0]}
            expected = {f'{{{NS}}}{key}': str(value)
                        for key, value in (('Min', 0), ('Max', 2000), ('Normal', normal), ('Step', 1))}
            check(values == expected, (values, expected))

    def http_scan(address, tone='', mode='Grayscale8', invalid=False):
        ticket = f'''<scan:ScanSettings xmlns:scan="{NS}" xmlns:tone="{NS}" xmlns:pwg="{PWG}">
 <scan:ColorMode>{mode}</scan:ColorMode>
 <scan:XResolution>75</scan:XResolution><scan:YResolution>75</scan:YResolution>
 <pwg:InputSource>Platen</pwg:InputSource><pwg:DocumentFormat>image/png</pwg:DocumentFormat>
 <pwg:ScanRegions><pwg:ScanRegion>
 <pwg:ContentRegionUnits>escl:ThreeHundredthsOfInches</pwg:ContentRegionUnits>
 <pwg:Width>300</pwg:Width><pwg:Height>300</pwg:Height>
 </pwg:ScanRegion></pwg:ScanRegions>{tone}</scan:ScanSettings>'''.encode('ascii')
        status, headers, _ = request(address, 'POST', '/eSCL/ScanJobs', ticket)
        check(status == [201], status)
        location = headers[b'location'].decode('ascii')
        status, headers, document = request(address, 'GET', location + '/NextDocument')
        state = job_state(address, location)
        if invalid:
            check(status == [404] and not document and state == ('Aborted', 0), (status, len(document), state))
            _, _, report = request(address, 'GET', '/eSCL/ScannerStatus')
            matching = [node for node in ElementTree.fromstring(report).iterfind('.//{*}JobInfo')
                        if node.findtext('{*}JobUri') == location]
            check(len(matching) == 1 and matching[0].findtext('.//{*}JobStateReason') == 'InvalidScanTicket',
                  report)
            check_worker()
        else:
            check(status[-1] == 200 and all(code == 102 for code in status[:-1]) and state == ('Completed', 1)
                  and headers.get(b'content-type') == b'image/png'
                  and document.startswith(b'\x89PNG\r\n\x1a\n'), (status, headers, state))
            check_worker(1 if mode == 'Grayscale8' else 3)
        return document

    def network_scan(address, mode, options, offset, contrast, sent=()):
        command = [args.scanimage, '-d', f'escl:unix:{address}:http://localhost:80',
                   '--format=pnm', '--mode', mode, '--resolution=75', '-x', '25.4', '-y', '25.4']
        env = dict(PATH='/usr/bin:/bin', LC_ALL='C', SANE_CONFIG_DIR=str(client), SANE_DEBUG_ESCL='1')
        child = subprocess.run([*command, *options], env=env, capture_output=True, timeout=30)
        if mode == 'Lineart':
            check(child.returncode and not child.stdout and b'contrast' in child.stderr, child.stderr)
            check_worker()
            return
        check(child.returncode == 0, child.stderr)
        tickets = re.findall(rb'<scan:ScanSettings .*?</scan:ScanSettings>', child.stderr, re.DOTALL)
        check(len(tickets) == 1, child.stderr)
        actual = {(node.tag.removeprefix('{' + NS + '}'), node.text)
                  for node in ElementTree.fromstring(tickets[0]) if node.tag.endswith(('BrightnessSupport',
                                                                                     'ContrastSupport'))}
        check(actual == set(sent), (actual, sent))
        components = 1 if mode == 'Gray' else 3
        header = re.match(rb'P([56])\n(?:#[^\n]*\n)*(\d+) (\d+)\n255\n', child.stdout)
        # Bookworm's escl PDF decoder returns RGB, replicating grayscale samples.
        check(header and header.groups() == (b'6', str(WIDTH).encode(), str(HEIGHT).encode()), child.stdout[:80])
        expected = bytes(tables[contrast][min(255, max(0, value + offset))]
                         for value in raw_pixels(components))
        if components == 1:
            expected = b''.join(bytes((value, value, value)) for value in expected)
        check(child.stdout[header.end():] == expected, (mode, options, child.stdout[:80]))
        check_worker(components)
        print(f'scanimage {mode} {options}: {len(expected)} exact delivered bytes, {sorted(actual)}', flush=True)

    (service / 'options.conf').touch()
    with HTTP['daemon'](args.binary, service) as address:
        capabilities(address, 1000, 1000)
        stock = http_scan(address)
        neutral = '<scan:Brightness>1000</scan:Brightness><tone:Contrast>1000</tone:Contrast>'
        check(http_scan(address, neutral) == stock, 'Canonical neutral changed the stock PNG')
        check(http_scan(address, '<pwg:Brightness>2000</pwg:Brightness>') == stock,
              'Foreign namespace changed the stock PNG')
        adjusted = '<scan:Brightness>1500</scan:Brightness><scan:Contrast>317</scan:Contrast>'
        adjusted_png = http_scan(address, adjusted)
        check(adjusted_png != stock, 'Canonical adjustments did not affect the PNG')
        for label, tone, mode in (
            ('negative', '<scan:Brightness>-1</scan:Brightness>', 'Grayscale8'),
            ('overflow', '<scan:Brightness>99999999999999</scan:Brightness>', 'Grayscale8'),
            ('above maximum', '<scan:Contrast>2001</scan:Contrast>', 'RGB24'),
            ('fractional', '<scan:Contrast>1200.5</scan:Contrast>', 'RGB24'),
            ('empty', '<scan:Contrast/>', 'RGB24'),
            ('nested value', '<scan:Brightness><scan:Min>0</scan:Min></scan:Brightness>', 'RGB24'),
            ('duplicate', '<scan:Contrast>1100</scan:Contrast><tone:Contrast>1100</tone:Contrast>', 'RGB24'),
            ('canonical and alias', '<scan:Contrast>1000</scan:Contrast><scan:ContrastSupport>1000</scan:ContrastSupport>',
             'RGB24'),
            ('Lineart', '<scan:Brightness>1000</scan:Brightness>', 'BlackAndWhite1'),
        ):
            http_scan(address, tone, mode, invalid=True)
            print(f'HTTP {label}: InvalidScanTicket, no worker', flush=True)
        network_scan(address, 'Gray', (), 0, 0)
        network_scan(address, 'Gray', ('--brightness=1500', '--contrast=317'), 64, -683,
                     (('BrightnessSupport', '1500'), ('ContrastSupport', '317')))
        network_scan(address, 'Color', ('--contrast=2000',), 0, 1000, (('ContrastSupport', '2000'),))
        network_scan(address, 'Color', ('--brightness=0', '--contrast=317'), -254, -683,
                     (('BrightnessSupport', '0'), ('ContrastSupport', '317')))
        network_scan(address, 'Lineart', ('--contrast=2000',), 0, 0)

    (service / 'daemon.log').rename(service / 'stock.log')
    address.unlink(missing_ok=True)

    (service / 'options.conf').write_text('device m1136:flatbed\nbrightness 50\ncontrast -68.3\n')
    with HTTP['daemon'](args.binary, service) as address:
        capabilities(address, 1500, 317)
        check(http_scan(address) == adjusted_png, 'Omitted values lost configured defaults')
        check(http_scan(address, neutral) == stock, 'Explicit neutral failed to override configured defaults')
        network_scan(address, 'Gray', (), 64, -683)
        network_scan(address, 'Gray', ('--brightness=1000', '--contrast=1000'), 0, 0,
                     (('BrightnessSupport', '1000'), ('ContrastSupport', '1000')))
    print(f'All {len(expected_calls)} worker invocations matched raw fixture geometry and SHA-256')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('sha256')
    parser.add_argument('--sane-include', type=Path, default=Path('/usr/include'))
    parser.add_argument('--scanimage', default='scanimage')
    args = parser.parse_args()
    args.binary = args.binary.resolve(strict=True)
    with args.binary.open('rb') as stream:
        HTTP['check'](hashlib.file_digest(stream, 'sha256').hexdigest() == args.sha256, 'Candidate hash mismatch')
    with TemporaryDirectory(prefix='m1136-tone-') as directory:
        stage = Path(directory)
        try:
            run(stage, args)
        except (RuntimeError, subprocess.SubprocessError):
            for log in sorted((stage / 'server').glob('*.log')):
                print(f'\n{log.name}\n{log.read_text(errors="replace")[-8000:]}', flush=True)
            raise


if __name__ == '__main__':
    main()
