"""Add Microsoft catalog tools and the signing runner to the print lab ISO."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('gdi-media', 'driver-manifest', 'wdk', 'sdk', 'seven-zip', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()

    if sha256(args.wdk) != WDK_SHA256 or sha256(args.sdk) != SDK_SHA256:
        parser.error('the WDK and SDK archives must match the recorded Microsoft releases')
    manifest = json.loads(args.driver_manifest.read_bytes())
    driver_hashes = tree_hashes(args.gdi_media / 'driver')
    if manifest['catalog'] != 'pending' or driver_hashes != {name: entry['sha256'] for name, entry in manifest['files'].items()}:
        parser.error('the unsigned driver on the source medium must match its build manifest')

    output = args.output.resolve()
    output.mkdir()
    media = output / 'media'
    shutil.copytree(args.gdi_media, media)
    shutil.copyfile(args.driver_manifest, media / 'driver-manifest.json')
    shutil.copyfile(Path(__file__).with_name('sign_catalog.ps1'), media / 'sign_catalog.ps1')
    extract_tools(args.wdk, 'c/bin/10.0.26100.0/x86/', INF2CAT, media / 'tools' / 'inf2cat')
    extract_tools(args.sdk, 'bin/10.0.26100.0/x64/', SIGNTOOL, media / 'tools' / 'signtool')

    iso = output / 'm1136-print-signing.iso'
    volume = 'M1136PRINTSIGN'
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
