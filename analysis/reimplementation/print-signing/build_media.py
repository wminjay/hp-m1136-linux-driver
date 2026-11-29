"""Build and verify an ISO with Microsoft catalog tools and a driver candidate."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
from zipfile import ZipFile


WDK_SHA256 = 'c393d03dfb640b5c92f546b32f6770ef68cd3aaf691956e7d66d8e2c28a1b55e'
SDK_SHA256 = '9cb064e5815cd3f3ae89ee223c82f7091be0caa07507e38b871137e4ea3d5d33'
INF2CAT = (
    'Inf2Cat.exe', 'WindowsProtectedFiles.xml',
    'Microsoft.UniversalStore.HardwareWorkflow.Cabinets.dll',
    'Microsoft.UniversalStore.HardwareWorkflow.Catalogs.dll',
    'Microsoft.UniversalStore.HardwareWorkflow.InfReader.dll',
    'Microsoft.UniversalStore.HardwareWorkflow.SubmissionBuilder.dll',
)
SIGNTOOL = (
    'signtool.exe', 'signtool.exe.manifest', 'mssign32.dll', 'wintrust.dll', 'wintrust.dll.ini',
    'Microsoft.Windows.Build.Signing.mssign32.dll.manifest', 'Microsoft.Windows.Build.Signing.wintrust.dll.manifest',
    'appxsip.dll', 'appxpackaging.dll', 'opcservices.dll',
    'Microsoft.Windows.Build.Appx.AppxSip.dll.manifest', 'Microsoft.Windows.Build.Appx.AppxPackaging.dll.manifest',
    'Microsoft.Windows.Build.Appx.OpcServices.dll.manifest',
)
WIA_MEMBERS = (
    'm1136wia.inf', 'x86/m1136_wia2_com_partial.dll', 'x64/m1136_wia2_com_partial.dll',
)
WIA_FILTER_MEMBERS = ('x86/m1136_image_filter_partial.dll', 'x64/m1136_image_filter_partial.dll')
EWS_MEMBERS = ('m1136ews.inf', 'm1136_ews_candidate.sys')
EWS_TARGETS = {('7', 'x86'): '7_X86', ('7', 'x64'): '7_X64',
               ('10', 'x86'): '10_VB_X86', ('10', 'x64'): '10_VB_X64'}


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def tree_hashes(directory):
    return {p.relative_to(directory).as_posix(): sha256(p)
            for p in sorted(directory.rglob('*')) if p.is_file()}


def extract_tools(archive, prefix, names, destination):
    destination.mkdir()
    with ZipFile(archive) as source:
        for name in names:
            (destination / name).write_bytes(source.read(prefix + name))


def ews_manifest(build, receipt_path):
    receipt_bytes = receipt_path.read_bytes()
    receipt = json.loads(receipt_bytes)
    root = Path(__file__).resolve().parents[3]
    source = root / 'driver_reimplementation/kernel/ews.c'
    target = (receipt['minimum_windows'], receipt['architecture'])
    if (target not in EWS_TARGETS or receipt['status'] != 'cross-built-unvalidated-kernel-candidate'
            or receipt['signed'] is not False or receipt['source_sha256'] != sha256(source)
            or receipt['inf']['catalog_created'] is not False or receipt['inf']['installed'] is not False
            or not receipt['commands'] or any(row['wait'] != 0 for row in receipt['commands'])):
        raise ValueError('expected a current unsigned EWS kernel build')
    minimum, arch = target
    decoration = ('NTx86' if arch == 'x86' else 'NTamd64') + ('.6.1' if minimum == '7' else '.10.0')
    kmdf = '1.9' if minimum == '7' else '1.15'
    template = source.with_name(EWS_MEMBERS[0]).read_text()
    expected_inf = template.replace('NTamd64.10.0', decoration).replace('KmdfLibraryVersion=1.15',
                                                                       f'KmdfLibraryVersion={kmdf}')
    inf = build / EWS_MEMBERS[0]
    if (receipt['inf']['decoration'] != decoration or receipt['kmdf'] != kmdf
            or inf.read_text() != expected_inf or sha256(inf) != receipt['inf']['sha256']
            or inf.stat().st_size != receipt['inf']['bytes']):
        raise ValueError('EWS INF does not match the audited target')
    binary = (build / EWS_MEMBERS[1]).read_bytes()
    pe = int.from_bytes(binary[60:64], 'little')
    machine = 0x14c if arch == 'x86' else 0x8664
    if (binary[:2] != b'MZ' or pe < 64 or pe + 94 > len(binary) or
            binary[pe:pe+6] != b'PE\0\0' + struct.pack('<H', machine)
            or receipt['binary'] != {'bytes': len(binary), 'sha256': hashlib.sha256(binary).hexdigest()}):
        raise ValueError('EWS SYS does not match the build receipt and target architecture')
    optional_header = pe + 24
    minimum_version = (6, 1) if minimum == '7' else (10, 0)
    if (struct.unpack_from('<H', binary, optional_header)[0] != (0x10b if arch == 'x86' else 0x20b)
            or struct.unpack_from('<HH', binary, optional_header + 40) != minimum_version
            or struct.unpack_from('<HH', binary, optional_header + 48) != minimum_version
            or struct.unpack_from('<H', binary, optional_header + 68)[0] != 1):
        raise ValueError('EWS SYS does not match the native subsystem and minimum Windows version')
    entries = {name: {'bytes': (build / name).stat().st_size, 'sha256': receipt[key]['sha256']}
               for name, key in zip(EWS_MEMBERS, ('inf', 'binary'))}
    return {'result': 'unsigned-ews-kernel-candidate', 'signed': False, 'catalog_present': False,
            'build_receipt_sha256': hashlib.sha256(receipt_bytes).hexdigest(),
            'architecture': arch, 'minimum_windows': minimum,
            'kmdf': kmdf, 'inf2cat_target': EWS_TARGETS[target], 'files': entries}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--gdi-media', type=Path)
    source.add_argument('--wia-candidate', type=Path)
    source.add_argument('--ews-build', type=Path)
    parser.add_argument('--driver-manifest', type=Path, help='print build manifest used with --gdi-media')
    for name in ('wdk', 'sdk', 'seven-zip', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()

    if sha256(args.wdk) != WDK_SHA256 or sha256(args.sdk) != SDK_SHA256:
        parser.error('the WDK and SDK archives must match the recorded Microsoft releases')
    if args.ews_build:
        if args.driver_manifest:
            parser.error('--ews-build already contains build-result.json')
        manifest_path = args.ews_build / 'build-result.json'
        try:
            manifest = ews_manifest(args.ews_build, manifest_path)
        except ValueError as error:
            parser.error(str(error))
        driver_hashes = {name: entry['sha256'] for name, entry in manifest['files'].items()}
        label, volume = 'ews', 'M1136EWSSIGN'
    elif args.wia_candidate:
        if args.driver_manifest:
            parser.error('--wia-candidate already contains PACKAGE.json')
        manifest_path = args.wia_candidate / 'PACKAGE.json'
        manifest = json.loads(manifest_path.read_bytes())
        wia_members = WIA_MEMBERS + (WIA_FILTER_MEMBERS if 'filter_DLLs' in manifest else ())
        if (manifest['result'] != 'unsigned-desktop-WIA-candidate-not-installed'
                or manifest['catalog_present'] is not False or manifest['signed'] is not False
                or set(manifest['files']) != set(wia_members) | {'COPYING', 'README.md'}):
            parser.error('expected the unsigned WIA packaging candidate')
        expected = {name: entry['sha256'] for name, entry in manifest['files'].items()}
        package_hashes = expected | {'PACKAGE.json': sha256(manifest_path)}
        if tree_hashes(args.wia_candidate) != package_hashes:
            parser.error('the WIA candidate must match its package manifest')
        driver_hashes = {name: expected[name] for name in wia_members}
        label, volume = 'wia', 'M1136WIASIGN'
    else:
        if not args.driver_manifest:
            parser.error('--gdi-media requires --driver-manifest')
        manifest_path = args.driver_manifest
        manifest = json.loads(manifest_path.read_bytes())
        driver_hashes = {name: entry['sha256'] for name, entry in manifest['files'].items()}
        if manifest['catalog'] != 'pending' or tree_hashes(args.gdi_media / 'driver') != driver_hashes:
            parser.error('the unsigned print driver must match its build manifest')
        label, volume = 'print', 'M1136PRINTSIGN'

    output = args.output.resolve()
    output.mkdir()
    media = output / 'media'
    if args.ews_build:
        (media / 'tools').mkdir(parents=True)
        (media / 'driver').mkdir()
        for name in EWS_MEMBERS:
            shutil.copyfile(args.ews_build / name, media / 'driver' / name)
        staged_receipt = media / 'ews-build-receipt.json'
        shutil.copyfile(manifest_path, staged_receipt)
        if sha256(staged_receipt) != manifest['build_receipt_sha256']:
            raise RuntimeError('staged EWS build receipt differs from the input read by the packager')
    elif args.wia_candidate:
        (media / 'tools').mkdir(parents=True)
        for name in wia_members:
            target = media / 'driver' / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(args.wia_candidate / name, target)
        for name in ('COPYING', 'README.md'):
            shutil.copyfile(args.wia_candidate / name, media / name)
        extract_tools(args.wdk, 'c/tools//10.0.26100.0/x64/', ('infverif.exe',), media / 'tools' / 'infverif')
        shutil.copyfile(Path(__file__).with_name('probe_wia.ps1'), media / 'probe_wia.ps1')
    else:
        shutil.copytree(args.gdi_media, media)
        shutil.copyfile(Path(__file__).with_name('test_gdi_queue.ps1'), media / 'test_gdi_queue.ps1')
        shutil.copyfile(Path(__file__).with_name('PrintProcessorProbe.cs'), media / 'PrintProcessorProbe.cs')
    if tree_hashes(media / 'driver') != driver_hashes:
        raise RuntimeError('staged driver differs from its source manifest')
    if args.ews_build:
        (media / 'driver-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='ascii')
    else:
        shutil.copyfile(manifest_path, media / 'driver-manifest.json')
    shutil.copyfile(Path(__file__).with_name('sign_catalog.ps1'), media / 'sign_catalog.ps1')
    extract_tools(args.wdk, 'c/bin/10.0.26100.0/x86/', INF2CAT, media / 'tools' / 'inf2cat')
    extract_tools(args.sdk, 'bin/10.0.26100.0/x64/', SIGNTOOL, media / 'tools' / 'signtool')

    iso = output / f'm1136-{label}-signing.iso'
    subprocess.run(['/usr/bin/hdiutil', 'makehybrid', '-iso', '-joliet', '-iso-volume-name', volume,
                    '-joliet-volume-name', volume, '-o', iso, media], check=True, timeout=60)
    readback = output / 'readback'
    subprocess.run([args.seven_zip, 'x', '-y', f'-o{readback}', iso], check=True, timeout=60)
    hashes = tree_hashes(media)
    if tree_hashes(readback) != hashes:
        raise RuntimeError('ISO readback differs from its input tree')
    receipt = {'iso_sha256': sha256(iso), 'payload': hashes, 'wdk_sha256': WDK_SHA256, 'sdk_sha256': SDK_SHA256}
    (output / 'media-result.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='ascii')
    print(f'{len(hashes)} files verified. ISO SHA-256 {receipt["iso_sha256"]}')


if __name__ == '__main__':
    main()
