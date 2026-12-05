#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read back a pinned M1136 Pi candidate archive without installing its packages."""
import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import tarfile
from tempfile import TemporaryDirectory


ROOT = 'm1136-linux-armhf-candidate'
DRIVER = 'm1136-independent'
AIRSANE = DRIVER + '-airsane-lineart'
RUNTIME = f'usr/lib/{DRIVER}/'
MAX_BYTES = 32 * 1024 * 1024
MAX_MEMBERS = 4096
HEX256 = re.compile(r'[0-9a-f]{64}')
VERSION = re.compile(r'[0-9][0-9A-Za-z.+~:-]*')


def need(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def tar_files(data):
    result, seen = {}, set()
    total = 0
    with tarfile.open(fileobj=BytesIO(data), mode='r|*') as members:
        for member in members:
            # dpkg emits a leading './' and a directory entry for the root.
            name = member.name.removeprefix('./')
            if name in ('', '.') and member.isdir():
                name = '.'
            else:
                need(name and all(part not in ('', '.', '..') for part in name.split('/'))
                     and '\\' not in name and not any(ord(c) < 32 for c in name),
                     f'Unsafe archive path: {name!r}')
            need(name not in seen and len(seen) < MAX_MEMBERS, f'Duplicate or excess archive member: {name}')
            seen.add(name)
            need((member.isfile() or member.isdir()) and member.sparse is None,
                 f'Unexpected archive member type: {name}')
            if member.isdir():
                need(member.size == 0, f'Nonempty directory entry: {name}')
                continue
            total += member.size
            need(0 <= member.size and total <= MAX_BYTES, 'Archive exceeds audit byte budget')
            payload = members.extractfile(member).read()
            need(len(payload) == member.size, f'Truncated file: {name}')
            result[name] = payload
    return result


def strip_root(files, root):
    prefix = root + '/'
    need(files and all(name.startswith(prefix) for name in files), f'Expected archive root {root}')
    return {name[len(prefix):]: value for name, value in files.items()}


def checksums(text, files, digest, digits):
    expected = {}
    for line in text.decode('ascii').splitlines():
        value, sep, name = line.partition('  ')
        need(sep and re.fullmatch(rf'[0-9a-f]{{{digits}}}', value) and name and name not in expected,
             'Malformed or duplicate checksum entry')
        expected[name] = value
    need(expected.keys() == files.keys(), 'Checksum inventory differs from regular files')
    for name, data in files.items():
        need(expected[name] == digest(data), f'Checksum mismatch: {name}')


def deb_members(data, destination):
    destination.write_bytes(data)
    pieces = ['debian-binary', 'control.tar.gz', 'data.tar.gz']
    listed = subprocess.check_output(['ar', '-t', str(destination)], timeout=10).decode('ascii').splitlines()
    need(listed == pieces, 'Unexpected Debian archive members')
    contents = [subprocess.check_output(['ar', '-p', str(destination), name], timeout=10) for name in pieces]
    need(contents[0] == b'2.0\n', 'Unexpected Debian format version')
    return tar_files(contents[1]), tar_files(contents[2])


def control_fields(raw, package, version):
    fields = {}
    for line in raw.decode('utf-8').splitlines():
        if line.startswith((' ', '\t')):
            continue
        key, sep, value = line.partition(': ')
        need(sep and key not in fields, 'Malformed or duplicate Debian control field')
        fields[key] = value
    need(all(fields.get(key) == value for key, value in (
        ('Package', package), ('Version', version), ('Architecture', 'armhf'))), 'Debian identity mismatch')
    need(fields.get('Depends'), 'Missing Debian dependency declaration')
    return fields


def audit_deb(bundle, filename, package, version, temporary):
    control, payload = deb_members(bundle[filename], temporary / 'package.deb')
    fields = control_fields(control['control'], package, version)
    checksums(control['md5sums'], payload, lambda value: hashlib.md5(value, usedforsecurity=False).hexdigest(), 32)
    report = dict(package=package, version=version, architecture='armhf', payload_files=len(payload),
                  sha256=sha(bundle[filename]), depends=fields['Depends'], recommends=fields.get('Recommends'))
    return payload, report


def matching_files(source, payload, mapping):
    for installed, original in mapping.items():
        need(installed in payload and original in source and payload[installed] == source[original],
             f'Installed file differs from corresponding source: {installed}')
    return len(mapping)


def audit_driver(bundle, location, version, temporary):
    filename = f'{location}/{DRIVER}_{version}_armhf.deb'
    payload, report = audit_deb(bundle, filename, DRIVER, version, temporary)
    source_name = f'source/{DRIVER}_{version}_source.tar.gz'
    source = strip_root(tar_files(bundle[source_name]), f'{DRIVER}-{version}')
    notice = f'usr/share/doc/{DRIVER}/JBIG-GPL-2.0.txt'
    mapping = {name: name.removeprefix(RUNTIME) for name in payload if name.startswith(RUNTIME)
               and name.endswith('.py') and name.removeprefix(RUNTIME).startswith(('driver_reimplementation/', 'tools/'))}
    mapping.update({notice: 'driver_reimplementation/licenses/JBIG-GPL-2.0.txt',
                    RUNTIME + 'device_protocol.py': 'device_protocol.py',
                    'usr/share/ppd/m1136-independent/m1136.ppd': 'driver_reimplementation/native/m1136-cups.ppd'})
    renamed = {RUNTIME + 'cups-prepare': 'tools/m1136_cups_prepare.sh',
               RUNTIME + 'm1136-network': 'tools/m1136_network.py',
               'usr/sbin/m1136-usb-recover': 'tools/scan_recover_reconnect.py',
               RUNTIME + 'cups/filter/gziptoany': 'tools/m1136_gziptoany.py',
               RUNTIME + 'cups/filter/gstoraster': 'tools/m1136_gstoraster.py'}
    copyright_doc = f'usr/share/doc/{DRIVER}/copyright'
    if copyright_doc in payload:
        mapping[copyright_doc] = 'driver_reimplementation/licenses/PACKAGE-COPYRIGHT'
    mapping.update({installed: original for installed, original in renamed.items() if installed in payload})
    # Lab33's renderer entry is a generated shell wrapper, not a source copy.
    renderer = RUNTIME + 'cups/filter/gstoraster'
    if (location == 'rollback' and mapping.get(renderer) not in source and
            payload.get(renderer) == b'#!/bin/sh\nexec /usr/lib/cups/filter/gstoraster "$@"\n'):
        del mapping[renderer]
        report['legacy_renderer_forwarder'] = True
    report.update(source_files=len(source), source_sha256=sha(bundle[source_name]),
                  exact_installed_source_copies=matching_files(source, payload, mapping),
                  has_package_copyright=f'usr/share/doc/{DRIVER}/copyright' in payload,
                  code_without_spdx=sorted(name for name, data in source.items()
                                           if PurePosixPath(name).suffix in {'.py', '.c', '.cc', '.h', '.sh'}
                                           and b'SPDX-License-Identifier:' not in data))
    return report


def audit_airsane(bundle, location, version, temporary, build_inputs=None):
    payload, report = audit_deb(bundle, f'{location}/{AIRSANE}_{version}_armhf.deb', AIRSANE, version, temporary)
    prefix = f'usr/share/doc/{AIRSANE}/'
    for name in ('LICENSE', 'copyright', 'README', 'AirSane-v0.4.16.tar.gz'):
        need(bool(payload.get(prefix + name)), f'Missing AirSane source or notice: {name}')
    report.update(upstream_source_sha256=sha(payload[prefix + 'AirSane-v0.4.16.tar.gz']),
                  patch_files=sum(name.startswith(prefix) and name.endswith('.patch') for name in payload))
    if build_inputs is not None:
        shipped = {name.removeprefix(prefix): name for name in payload if name.startswith(prefix)
                   and name.endswith(('.patch', '_deb.sh'))}
        originals = [name for name in build_inputs if name.endswith(('.patch', '_deb.sh'))]
        incoming = {PurePosixPath(name).name: name for name in originals}
        need(len(incoming) == len(originals) and shipped.keys() == incoming.keys() and shipped,
             'AirSane build input inventory mismatch')
        report['exact_installed_build_inputs'] = matching_files(
            build_inputs, payload, {installed: incoming[short] for short, installed in shipped.items()})
    return report


def candidate_inventory(driver, airsane, rollback_driver, rollback_airsane):
    need(all(isinstance(v, str) and VERSION.fullmatch(v) for v in (driver, airsane, rollback_driver, rollback_airsane))
         and driver != rollback_driver and airsane != rollback_airsane, 'Unexpected package versions')
    return {
        'README.md', 'examples/fixed-gray-1200.xml', 'source/build-inputs.tar',
        f'packages/{DRIVER}_{driver}_armhf.deb', f'packages/{AIRSANE}_{airsane}_armhf.deb',
        f'rollback/{DRIVER}_{rollback_driver}_armhf.deb', f'rollback/{AIRSANE}_{rollback_airsane}_armhf.deb',
        f'source/{DRIVER}_{driver}_source.tar.gz', f'source/{DRIVER}_{rollback_driver}_source.tar.gz',
    }


def audit(data, pin, driver, airsane, rollback_driver, rollback_airsane):
    need(HEX256.fullmatch(pin) and sha(data) == pin, 'Outer archive SHA-256 mismatch')
    expected = candidate_inventory(driver, airsane, rollback_driver, rollback_airsane)
    bundle = strip_root(tar_files(data), ROOT)
    sums = bundle.pop('SHA256SUMS')
    need(bundle.keys() == expected, 'Unexpected candidate archive inventory')
    checksums(sums, bundle, sha, 64)
    with TemporaryDirectory(prefix='m1136-release-readback-') as temp:
        temporary = Path(temp)
        drivers = [audit_driver(bundle, folder, version, temporary)
                   for folder, version in (('packages', driver), ('rollback', rollback_driver))]
        companions = [audit_airsane(bundle, 'packages', airsane, temporary, tar_files(bundle['source/build-inputs.tar'])),
                      audit_airsane(bundle, 'rollback', rollback_airsane, temporary)]
    return dict(archive_sha256=pin, archive_files=len(bundle), driver_packages=drivers, airsane_packages=companions,
                scope='Offline inventory and byte comparison only; public redistribution and hardware acceptance not assessed.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--sha256', required=True, help='expected outer SHA-256 from a separate reviewed record')
    parser.add_argument('--driver', required=True)
    parser.add_argument('--airsane', default='0.4.16+lineart11')
    parser.add_argument('--rollback-driver', default='0.1.0~lab33')
    parser.add_argument('--rollback-airsane', default='0.4.16+lineart5')
    args = parser.parse_args()
    try:
        with args.archive.open('rb') as stream:
            data = stream.read(MAX_BYTES + 1)
        need(len(data) <= MAX_BYTES, 'Input exceeds audit byte budget')
        result = audit(data, args.sha256, args.driver, args.airsane, args.rollback_driver, args.rollback_airsane)
    except (KeyError, OSError, ValueError, tarfile.TarError, subprocess.SubprocessError) as exc:
        parser.exit(2, f'Audit failed: {exc}\n')
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
