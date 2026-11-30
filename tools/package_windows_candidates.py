"""Assemble or verify the reviewed M1136 Windows 10 evaluation bundle."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
README = ROOT / 'analysis/reimplementation/windows-candidates/README.md'
PRINT_MANIFEST = 'bb50da2bba57b936a3c8d99a679a3081a8ea1670da3f4279ca2c8174db3e5a04'
ARCHIVES = {
    'print-source': ('print/m1136-print-source.zip', '8e81079eeb6672e65964c6d9856ff7d5efd5d02b5a10865956d15101c801d8db'),
    'wia': ('wia/m1136-wia-scanner-unsigned.zip', '7543b9ddb3ea814ca04d46584cc6687e24ed807926b14700d95b3e8335a67b42'),
    'wia-source': ('wia/m1136-wia-scanner-source.zip', '46ed3f7d208d8eae34ceef272bd7bcd3254c51b3240b771fb3cd3659ef3bdd9e'),
    'twain': ('twain/m1136-twain-dsm-lab.zip', 'e8f242a3e57f7ba5ae54e557a4e2a6f1e02886e73af20b224d8a78db1037def1'),
    'ews-source': ('ews/m1136-ews-kernel-source.zip', 'd91d6e78cac26b24282c15005b77be62c8debc5e6b5abc47f4b795dbed36adfc'),
}
EWS = {
    'x86/m1136ews.inf': 'a1f9a181c6a906aa98d51033b6211979ed52467b5f4558c23b6ed69c0b44281a',
    'x86/m1136_ews_candidate.sys': 'dd68753aa047775fcbed0944dfc93b9c9abe337d7cf04ae6f6c753f085010876',
    'x64/m1136ews.inf': '9cb333f02928138a1c1fab9222e1225362956b9751a577c99fb74a07a8d9ad87',
    'x64/m1136_ews_candidate.sys': '88f8b328e82368603f98b3aafffda2be5d0232432db7f753ba9c9c5de385adc8',
}
SCHEMA = 'm1136-windows-10-evaluation-bundle-v2'
LEGACY_SCHEMA = 'm1136-windows-10-evaluation-bundle-v1'
LEGACY_SCAN = {
    'wia/m1136-wia-scanner-unsigned.zip': '13673c072c3279ae259ca70cc247ecedc56b310de5bed540529bfe7989af1a2e',
    'wia/m1136-wia-scanner-source.zip': '35e6d483cd621a99e5cb6adf00294786595fc229a9aa7ba8269eef59f87f5f3d',
    'twain/m1136-twain-dsm-lab.zip': 'e27cfb9d09993a88602928b7e9b728af6d0769b3302e6fa471dbd55e59cd9367',
}
MAX_MEMBER = 4 * 1024 * 1024


def pin(data):
    return {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


def verify_members(files, schema):
    manifest = files['print/manifest.json']
    expected = {'print/manifest.json': PRINT_MANIFEST}
    if pin(manifest)['sha256'] != PRINT_MANIFEST:
        raise ValueError('Unexpected print candidate manifest')
    expected.update({f'print/driver/{name}': row['sha256']
                     for name, row in json.loads(manifest)['files'].items()})
    expected.update(ARCHIVES.values())
    expected.update({f'ews/{name}': digest for name, digest in EWS.items()})
    if schema == LEGACY_SCHEMA:
        expected.update(LEGACY_SCAN)
    if files.keys() != {'README.md', *expected}:
        raise ValueError('Unexpected Windows candidate bundle inventory')
    for name, digest in expected.items():
        if pin(files[name])['sha256'] != digest:
            raise ValueError(f'Unexpected SHA-256 for {name}')


def verify_archive(archive):
    with ZipFile(archive) as z:
        entries = z.infolist()
        if len(entries) > 32 or len(entries) != len({entry.filename for entry in entries}) or any(
                entry.file_size > MAX_MEMBER for entry in entries):
            raise ValueError('Unexpected ZIP entries or member size')
        manifest = json.loads(z.read('MANIFEST.json'))
        schema = manifest.get('schema')
        if schema not in (SCHEMA, LEGACY_SCHEMA) or set(z.namelist()) != {'MANIFEST.json', *manifest['files']}:
            raise ValueError('Invalid Windows candidate bundle manifest')
        files = {name: z.read(name) for name in manifest['files']}
    if {name: pin(data) for name, data in files.items()} != manifest['files']:
        raise ValueError('Windows candidate bundle differs from its manifest')
    verify_members(files, schema)
    return manifest


def assemble(args):
    print_manifest = (args.print / 'manifest.json').read_bytes()
    if pin(print_manifest)['sha256'] != PRINT_MANIFEST:
        raise ValueError('Unexpected print candidate manifest')
    files = {'README.md': README.read_bytes(), 'print/manifest.json': print_manifest}
    files.update({f'print/driver/{name}': (args.print / 'driver' / name).read_bytes()
                  for name in json.loads(print_manifest)['files']})
    files.update({name: getattr(args, option.replace('-', '_')).read_bytes()
                  for option, (name, _) in ARCHIVES.items()})
    for name in EWS:
        arch, member = name.split('/')
        files[f'ews/{name}'] = (args.ews_builds / f'win10-{arch}-19041' / member).read_bytes()
    verify_members(files, SCHEMA)
    manifest = {'schema': SCHEMA, 'files': {name: pin(data) for name, data in sorted(files.items())}}
    files['MANIFEST.json'] = (json.dumps(manifest, indent=2) + '\n').encode('ascii')
    with ZipFile(args.archive, 'x') as z:
        for name, data in sorted(files.items()):
            entry = ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    build = commands.add_parser('build')
    verify = commands.add_parser('verify')
    for command in (build, verify):
        command.add_argument('archive', type=Path)
    for option in ('print', 'ews-builds', *ARCHIVES):
        build.add_argument(f'--{option}', type=Path, required=True)
    args = parser.parse_args()
    if args.action == 'build':
        assemble(args)
    manifest = verify_archive(args.archive)
    with args.archive.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    print(json.dumps({'files': len(manifest['files']), 'bytes': args.archive.stat().st_size, 'sha256': digest}, indent=2))


if __name__ == '__main__':
    main()
