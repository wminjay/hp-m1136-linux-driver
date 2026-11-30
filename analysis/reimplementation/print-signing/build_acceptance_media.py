"""Combine the reviewed print, WIA, and TWAIN inputs for the Windows lab."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
from zipfile import ZipFile

from build_media import sha256, tree_hashes


SIGNING_ISOS = {
    'print': '06f60ab5176741208ada16dfdcb057b57014034a50032fd4d6e60d908f527916',
    'wia': '5dde0825972dcb010fd3fe4e867db4d7c24534cee7e03c3311d13255ad481a78',
}
TWAIN_SHA256 = 'eb94d495b13d7c77c2cf4697db9125cf2b9d247dab7ee8ea413b767e2e738240'
DSM_SHA256 = '6d5b520e0d4d524a195aa6ed749edb09d7118eed96c7defb4952bfcdb1590cee'
DSM_LICENSE_SHA256 = '335701d3aca7550ff4269bcaf8d95197fd7708a0ba0444bb9d67a3e1f754274c'
DSM_DLLS = {
    'x86': ('32', 'cee9a6ff8026dde09eda9f892c57cc928d42e4a4d22bb740fe38ee6e91797a28'),
    'x64': ('64', '25869f88a2bc76ded62a13aaea9f2084f0165bfdbbb7f46b9c3a43298938d467'),
}


def extract(seven_zip, iso, output):
    subprocess.run([seven_zip, 'x', '-y', f'-o{output}', iso], check=True, timeout=60)


def check_digest(path, expected):
    if sha256(path) != expected:
        raise ValueError(f'Unexpected SHA-256 for {path}')


def reviewed_sha256(value):
    if not re.fullmatch(r'[0-9a-fA-F]{64}', value):
        raise argparse.ArgumentTypeError('expected a SHA-256 digest')
    return value.lower()


def stage_signing(args, media, kind, expected):
    source = getattr(args, kind)
    iso = source / f'm1136-{kind}-signing.iso'
    receipt = json.loads((source / 'media-result.json').read_bytes())
    target = media / kind
    extract(args.seven_zip, iso, target)
    if receipt['iso_sha256'] != expected or tree_hashes(target) != receipt['payload']:
        raise ValueError(f'{kind} signing ISO differs from its media receipt')


def stage_twain(args, media):
    target = media / 'twain'
    target.mkdir()
    with ZipFile(args.twain) as package, ZipFile(args.dsm) as upstream:
        manifest = package.read('PACKAGE.json')
        files = json.loads(manifest)['files']
        (target / 'PACKAGE.json').write_bytes(manifest)
        members = ['COPYING', 'README.md', 'install_twain_source.ps1']
        for arch, (bits, expected) in DSM_DLLS.items():
            arch_dir = target / arch
            arch_dir.mkdir()
            dll = upstream.read(f'dsm_020501/windows/{bits}/TWAINDSM.dll')
            if hashlib.sha256(dll).hexdigest() != expected:
                raise ValueError(f'Unexpected official {arch} DSM binary')
            (arch_dir / 'TWAINDSM.dll').write_bytes(dll)
            members.extend(f'{arch}/{name}' for name in (
                'm1136_twain_capture_partial.ds', 'm1136-twain-dsm-probe.exe',
            ))
        for name in members:
            data = package.read(name)
            if files[name] != {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}:
                raise ValueError(f'TWAIN driver member differs from its manifest: {name}')
            (target / name).write_bytes(data)
    shutil.copyfile(args.dsm_license, target / 'DSM-LICENSE.txt')
    shutil.copyfile(args.twain, target / 'm1136-twain-dsm-lab.zip')


def stage_wia_com_probes(wia, builds):
    driver_manifest = wia / 'driver-manifest.json'
    members = json.loads(driver_manifest.read_bytes())['files']
    target = wia / 'com-probe'
    source = Path(__file__).resolve().parents[3] / 'test_wia_com_windows.c'
    source_hash = sha256(source)
    probes = {}
    for arch, machine in (('x86', 0x14c), ('x64', 0x8664)):
        directory = builds[arch]
        receipt = json.loads((directory / 'build-result.json').read_bytes())
        name = 'm1136_wia2_com_partial.dll'
        if (receipt['result'] != 'partial-wia-com-cross-built-not-executed' or receipt['arch'] != arch
                or receipt['artifacts'][name] != members[f'{arch}/{name}']
                or receipt['sources'][source.name] != source_hash):
            raise ValueError(f'{arch} WIA COM probe build does not match the candidate and current source')
        check_digest(directory / name, members[f'{arch}/{name}']['sha256'])
        client = directory / 'test-wia-com.exe'
        data = client.read_bytes()
        artifact = receipt['artifacts'][client.name]
        if (len(data) != artifact['bytes'] or not 64 <= len(data) <= 1024 * 1024
                or hashlib.sha256(data).hexdigest() != artifact['sha256'] or data[:2] != b'MZ'):
            raise ValueError(f'{arch} WIA COM probe bytes differ from the build receipt')
        pe = struct.unpack_from('<I', data, 0x3c)[0]
        if data[pe:pe + 6] != b'PE\0\0' + struct.pack('<H', machine):
            raise ValueError(f'{arch} WIA COM probe has the wrong PE architecture')
        (target / arch).mkdir(parents=True)
        (target / arch / client.name).write_bytes(data)
        probes[arch] = {'driver_sha256': members[f'{arch}/{name}']['sha256'], 'probe_sha256': artifact['sha256']}
    manifest = {'schema': 'm1136-wia-com-probe-v1', 'source_manifest_sha256': sha256(driver_manifest), 'probes': probes}
    (target / 'probe-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='ascii')
    shutil.copyfile(Path(__file__).with_name('test_wia_com_abi.ps1'), target / 'test_wia_com_abi.ps1')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('print', 'wia', 'twain', 'dsm', 'dsm-license', 'seven-zip', 'output'):
        parser.add_argument(f'--{option}', type=Path, required=True)
    for kind in ('print', 'wia'):
        parser.add_argument(f'--{kind}-signing-sha256', type=reviewed_sha256, default=SIGNING_ISOS[kind],
                            help=f'reviewed digest for a newer {kind.upper()} signing ISO')
    parser.add_argument('--twain-sha256', type=reviewed_sha256, default=TWAIN_SHA256,
                        help='reviewed digest for a newer TWAIN driver package')
    for arch in ('x86', 'x64'):
        parser.add_argument(f'--wia-com-build-{arch}', type=Path, help=f'{arch} build directory for the WIA COM ABI probe')
    args = parser.parse_args()
    if bool(args.wia_com_build_x86) != bool(args.wia_com_build_x64):
        parser.error('both architecture-specific WIA COM probe builds are required')
    signing_hashes = {kind: getattr(args, f'{kind}_signing_sha256') for kind in SIGNING_ISOS}
    for kind, expected in signing_hashes.items():
        check_digest(getattr(args, kind) / f'm1136-{kind}-signing.iso', expected)
    check_digest(args.twain, args.twain_sha256)
    check_digest(args.dsm, DSM_SHA256)
    check_digest(args.dsm_license, DSM_LICENSE_SHA256)

    output = args.output.resolve()
    output.mkdir()
    media = output / 'media'
    media.mkdir()
    for kind, expected in signing_hashes.items():
        stage_signing(args, media, kind, expected)
    stage_twain(args, media)
    if args.wia_com_build_x86:
        stage_wia_com_probes(media / 'wia', {'x86': args.wia_com_build_x86, 'x64': args.wia_com_build_x64})
    shutil.copyfile(Path(__file__).with_name('test_gdi_queue.ps1'), media / 'print' / 'test_gdi_queue.ps1')
    shutil.copyfile(Path(__file__).with_name('PrintProcessorProbe.cs'), media / 'print' / 'PrintProcessorProbe.cs')
    shutil.copyfile(Path(__file__).with_name('probe_wia.ps1'), media / 'wia' / 'probe_wia.ps1')
    shutil.copyfile(Path(__file__).with_name('WiaRawProbe.cs'), media / 'wia' / 'WiaRawProbe.cs')
    shutil.copyfile(Path(__file__).with_name('test_twain_dsm.ps1'), media / 'twain' / 'test_twain_dsm.ps1')
    shutil.copyfile(Path(__file__).with_name('test_wia_binding.ps1'), media / 'wia' / 'test_wia_binding.ps1')
    shutil.copyfile(Path(__file__).with_name('export_acceptance.ps1'), media / 'export_acceptance.ps1')
    shutil.copyfile(Path(__file__).with_name('lab_signing_certificate.ps1'), media / 'lab_signing_certificate.ps1')
    shutil.copyfile(Path(__file__).with_name('WINDOWS-LAB.md'), media / 'WINDOWS-LAB.md')
    iso = output / 'm1136-windows-acceptance.iso'
    volume = 'M1136WINLAB'
    subprocess.run(['/usr/bin/hdiutil', 'makehybrid', '-iso', '-joliet', '-iso-volume-name', volume,
                    '-joliet-volume-name', volume, '-o', iso, media], check=True, timeout=60)
    readback = output / 'readback'
    extract(args.seven_zip, iso, readback)
    hashes = tree_hashes(media)
    if tree_hashes(readback) != hashes:
        raise RuntimeError('Acceptance ISO readback differs from its input tree')
    receipt = {'iso_sha256': sha256(iso), 'payload': hashes,
               'input_iso_sha256': signing_hashes, 'twain_sha256': args.twain_sha256, 'dsm_sha256': DSM_SHA256}
    (output / 'media-result.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='ascii')
    print(f'{len(hashes)} files verified. ISO SHA-256 {receipt["iso_sha256"]}')


if __name__ == '__main__':
    main()
