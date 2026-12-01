# SPDX-License-Identifier: GPL-2.0-or-later
"""Stage and independently review a strip package using ordinary Pi access."""
import argparse
import base64
import datetime
import json
import os
from pathlib import Path
import re
import secrets

from tools import scan_strip_package as package
from tools.print_pi_first_page_prepare import ROOT, exchange, save
from tools.scan_capture_package import encoded, need, sha256_pin


NATIVE_ROOT = Path('analysis/reimplementation/scan-usb/pi-build')
PREPARATION = Path('analysis/reimplementation/scan-config/strip-capture-preparation')
TEMPLATE = Path('analysis/reimplementation/scan-usb/settings-query/20261126-085232-19a34c/received/settings.bin')
REMOTE = 'tools/scan_strip_prepare_remote.py'
MODEL_SUITE = (('test_scan_strip_once', 'test_scanner_configure_gray_strip',
                'test_scanner_configure_rgb_strip'), 22)
MODEL_SOURCES = (
    'driver_reimplementation/scanner_transport_simulation.py',
    'tools/scan_configure_once.py',
    'tools/scan_configure_package.py',
    'test_scan_capture_gray1200_strip.py',
    'test_scan_capture_rgb1200_strip.py',
    'test_scan_capture_verify.py',
    'test_scanner_capture.py',
    'test_scanner_configure.py',
    *(name + '.py' for name in MODEL_SUITE[0]),
)


def _owned_result(directory, maximum):
    receipt = json.loads((directory / 'ssh-result.json').read_bytes())
    need(type(receipt.get('ssh_wait')) is int and receipt['ssh_wait'] == 0 and
         (directory / 'ssh.stderr').stat().st_size == 0, 'clean ordinary SSH receipt')
    with (directory / 'ssh.stdout').open('rb') as stream:
        stdout = stream.read(maximum + 1)
    need(0 < len(stdout) <= maximum and receipt['ssh.stdout'] ==
         dict(bytes=len(stdout), sha256=package.digest(stdout)), 'bounded pinned SSH stdout')
    return json.loads(stdout)


def review_native(directory, profile):
    directory = Path(directory).resolve(strict=True)
    need(directory.parent == (ROOT / NATIVE_ROOT).resolve(strict=True) and
         re.fullmatch(package.STAMP, directory.name), 'known native build evidence path')
    native = _owned_result(directory, 65536)
    need(native['stage'] == 'scan-settings-build-reviewed' and native['directory'] ==
         str(package.PACKAGE_PARENT / ('scan-settings-' + directory.name)) and
         type(native['address']) is int and 1 <= native['address'] <= 127 and
         type(native['library_bytes']) is int and 0 < native['library_bytes'] <= package.MAX_FILE_BYTES and
         sha256_pin(native['library_sha256']), 'reviewed native build facts')
    need(type(native['fake_scenarios']) is int and native['fake_scenarios'] == 37 and
         native['root_invocations'] == 0 and native['production_executions'] == 0 and
         native['usb_opened'] is False and native['services_modified'] is False,
         'device-free native build and integration evidence')
    strip = package.PROFILES[profile]
    tests = (10,) if strip.first_image_ms else (6, 10)
    need(all(type(native['python_binding_tests'].get(field)) is kind for field, kind in
             (('tests', int), ('success', bool), ('skips', int))) and
         native['python_binding_tests'] in [dict(tests=count, success=True, skips=0) for count in tests],
         'reviewed native binding test counts')
    if strip.first_image_ms:
        need('su_read_first_image' in native.get('library_exports', ()), 'reviewed native RGB first-image export')
    for name in ('scanner_usb_linux.c', 'scanner_usb_linux.h'):
        need(native['source_pins'][name] == package.digest((ROOT / 'driver_reimplementation/native' / name).read_bytes()),
             'native source changed')
    return native


def _source_snapshot():
    files = {name: (ROOT / name).read_bytes() for name in package.SOURCES}
    files['template.bin'] = (ROOT / TEMPLATE).read_bytes()
    models = {name: (ROOT / name).read_bytes() for name in MODEL_SOURCES}
    return files, models


def _program(run_name, files, models, native, plan, remote):
    def wrap(tree):
        return {name: base64.b64encode(data).decode('ascii') for name, data in tree.items()}
    inputs = dict(run_name=run_name, files=wrap(files), model=wrap(models), native_directory=native['directory'],
                  plan=plan, model_suite=MODEL_SUITE)
    return ('INPUTS=' + repr(json.loads(encoded(inputs))) + '\n').encode('ascii') + remote


def review_prepared(work):
    """Independently regenerate the seal from the reviewed local snapshot."""
    work = Path(work).resolve(strict=True)
    need(work.parent == (ROOT / PREPARATION).resolve(strict=True) and re.fullmatch(package.STAMP, work.name),
         'fixed strip preparation evidence path')
    plan = json.loads((work / 'plan.json').read_bytes())
    strip = package.validate_plan(plan)
    native_ref = json.loads((work / 'native-build-reference.json').read_bytes())
    native = review_native(native_ref['evidence'], strip.capture)
    need(encoded(native_ref) == encoded(dict(evidence=native_ref['evidence'], **native)) and
         (plan['library_sha256'], plan['library_bytes']) == (native['library_sha256'], native['library_bytes']),
         'strip plan matches reviewed native archive')
    files, models = _source_snapshot()
    need(all((work / 'package' / name).read_bytes() == data for name, data in files.items()),
         'reviewed strip sources changed')
    remote = (ROOT / REMOTE).read_bytes()
    pins = {name: package.digest(data) for name, data in {**files, **models, REMOTE: remote}.items()}
    need(json.loads((work / 'source-pins.json').read_bytes()) == pins, 'strip preparer source and model pins')
    name = 'scan-strip-package-' + work.name
    need(plan['output_name'] == 'scan-strip-run-' + work.name and
         (work / 'remote.py').read_bytes() == _program(name, files, models, native, plan, remote),
         'prepared ordinary program and output pin')
    manifest = package.describe(files, plan)
    ready = _owned_result(work, 65536)
    expected = dict(stage='strip-capture-prepared', directory=str(package.PACKAGE_PARENT / name),
                    package_sha256=package.digest(manifest), plan=plan,
                    model_tests=dict(tests=MODEL_SUITE[1], success=True, skips=0),
                    root_invocations=0, services_modified=False, native_library_loaded=False,
                    usb_opened=False, scan_started=False, execution_consumed=False)
    need(encoded(ready) == encoded(expected), 'independent ordinary strip package review')
    return ready


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native-build', type=Path, required=True)
    parser.add_argument('--profile', choices=tuple(package.PROFILES), required=True)
    parser.add_argument('--address', type=int, choices=range(1, 128), metavar='USB_ADDRESS')
    args = parser.parse_args(argv)
    os.umask(0o077)
    native = review_native(args.native_build, args.profile)
    files, models = _source_snapshot()
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S') + '-' + secrets.token_hex(3)
    plan = dict(address=args.address if args.address is not None else native['address'],
                output_name='scan-strip-run-' + stamp,
                library_sha256=native['library_sha256'], library_bytes=native['library_bytes'],
                **package.plans(files['template.bin'], args.profile))
    package.describe(files, plan)
    work = ROOT / PREPARATION / stamp
    work.mkdir(mode=0o700, parents=True, exist_ok=False)
    for name, data in files.items():
        target = work / 'package' / name
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        target.write_bytes(data)
    remote = (ROOT / REMOTE).read_bytes()
    save(work, 'plan.json', plan)
    save(work, 'native-build-reference.json', dict(evidence=str(args.native_build.resolve(strict=True)), **native))
    save(work, 'source-pins.json',
         {name: package.digest(data) for name, data in {**files, **models, REMOTE: remote}.items()})
    program = _program('scan-strip-package-' + stamp, files, models, native, plan, remote)
    if exchange(work, program, scope='ordinary strip source staging, modeled phase verification, read-only sysfs identity; no root, services, library load or USB traffic'):
        return 1
    ready = review_prepared(work)
    save(work, 'reviewed-package.json', ready)
    print(json.dumps(ready, sort_keys=True), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
