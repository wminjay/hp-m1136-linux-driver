# SPDX-License-Identifier: GPL-2.0-or-later
"""Prepare the same reviewed strip for a different live Pi USB address."""
import argparse
import base64
import datetime
import json
import os
from pathlib import Path
import re
import secrets

from tools import scan_pi_strip_capture_prepare as prepare
from tools import scan_strip_package as package
from tools.print_pi_first_page_prepare import ROOT, exchange, save

PREPARATION = Path('analysis/reimplementation/scan-config/strip-capture-readdressing')
REMOTE = 'tools/scan_strip_readdress_remote.py'
need = package.need


def plan_for(previous, address, stamp):
    need(type(stamp) is str and re.fullmatch(package.STAMP, stamp) and
         previous['plan']['output_name'] != 'scan-strip-run-' + stamp, 'New package stamp required')
    need(type(address) is int and 1 <= address <= 127 and address != previous['plan']['address'],
         'Use a verified different Pi USB address')
    result = dict(previous['plan'], address=address, output_name='scan-strip-run-' + stamp)
    package.validate_plan(result)
    return result


def build_program(previous, plan, files, remote):
    name = 'scan-strip-package-' + plan['output_name'].removeprefix('scan-strip-run-')
    inputs = dict(previous_directory=previous['directory'], previous_pin=previous['package_sha256'],
                  run_name=name, plan=plan, files={name: base64.b64encode(data).decode('ascii') for name, data in files.items()})
    return ('INPUTS=' + repr(json.loads(package.encoded(inputs))) + '\n').encode('ascii') + remote


def verify_result(ready, previous, plan, files):
    connection = ready['connection']
    need(type(connection) is list and len(connection) == 3 and type(connection[0]) is str and
         re.fullmatch('[0-9a-f]{32}', connection[0]), 'Current Pi USB boot identity required')
    node, port = connection[1:]
    need(all(type(items) is list and len(items) == size and all(type(value) is int and 0 <= value < 2**64
             for value in items) for items, size in ((node, 3), (port, 2))), 'Fixed USB node and port required')
    need(node[2] == ((189 << 8) | (plan['address'] - 1)), 'USB node does not match the new address')
    name = 'scan-strip-package-' + plan['output_name'].removeprefix('scan-strip-run-')
    expected = dict(stage='strip-capture-readdressed', directory=str(package.PACKAGE_PARENT / name),
                    package_sha256=package.digest(package.describe(files, plan)), plan=plan,
                    previous_package_sha256=previous['package_sha256'], connection=connection, model_tests_run=0,
                    root_invocations=0, services_modified=False, native_library_loaded=False, usb_opened=False,
                    scan_started=False, execution_consumed=False)
    need(package.encoded(ready) == package.encoded(expected), 'Verified strip readdressing receipt')
    return ready


def reviewed_source(work):
    path = Path(work).resolve(strict=True)
    previous = prepare.review_prepared(path)
    files, _ = prepare._source_snapshot()
    need(package.digest(package.describe(files, previous['plan'])) == previous['package_sha256'],
         'Exact earlier modeled files and native pin required')
    return path, previous, files


def review_readdressed(work):
    work = Path(work).resolve(strict=True)
    need(work.parent == ROOT / PREPARATION and re.fullmatch(package.STAMP, work.name),
         'Known strip readdressing evidence')
    reference = json.loads((work / 'previous.json').read_bytes())
    need(type(reference) is dict and set(reference) == {'preparation', 'package_sha256'}, 'Exact earlier package reference')
    path, previous, files = reviewed_source(reference['preparation'])
    need(str(path) == reference['preparation'] and previous['package_sha256'] == reference['package_sha256'],
         'Earlier package pin changed')
    plan = json.loads((work / 'plan.json').read_bytes())
    expected_plan = plan_for(previous, plan['address'], work.name)
    need(package.encoded(plan) == package.encoded(expected_plan), 'Only the USB address and output may change')
    program = build_program(previous, expected_plan, files, (ROOT / REMOTE).read_bytes())
    need((work / 'remote.py').read_bytes() == program, 'Exact ordinary readdressing program')
    ready = verify_result(prepare._owned_result(work, 65536), previous, expected_plan, files)
    return dict(ready, previous_directory=previous['directory'])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepared', type=Path, required=True, help='original ordinary preparation evidence')
    parser.add_argument('--address', type=int, choices=range(1, 128), required=True, metavar='NEW_USB_ADDRESS')
    args = parser.parse_args(argv)
    os.umask(0o077)
    path, previous, files = reviewed_source(args.prepared)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S') + '-' + secrets.token_hex(3)
    plan = plan_for(previous, args.address, stamp)
    work = ROOT / PREPARATION / stamp
    work.mkdir(mode=0o700, parents=True, exist_ok=False)
    save(work, 'previous.json', dict(preparation=str(path), package_sha256=previous['package_sha256']))
    save(work, 'plan.json', plan)
    program = build_program(previous, plan, files, (ROOT / REMOTE).read_bytes())
    if exchange(work, program, scope='readdress the exact earlier modeled strip package using sysfs identity; no firmware, root, services, library load or USB traffic'):
        return 1
    ready = review_readdressed(work)
    save(work, 'reviewed-package.json', ready)
    print(json.dumps(ready, sort_keys=True), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
