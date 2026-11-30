"""Build the DSM acceptance client and package the current bound TWAIN sources."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile, ZipInfo

import pefile

from tools.build_capture_win32 import ROOT, SOURCES


NATIVE = ROOT / 'driver_reimplementation/native'
DS = 'm1136_twain_capture_partial.ds'
CLIENT = 'm1136-twain-dsm-probe.exe'
IMPORTS = {
    'KERNEL32': ('LoadLibraryExW@12', 'GetProcAddress@8', 'FreeLibrary@4', 'GetConsoleWindow@0',
                 'GlobalAlloc@8', 'GlobalLock@4', 'GlobalUnlock@4', 'GlobalFree@4', 'GlobalSize@4',
                 'GetStdHandle@4', 'WriteFile@20', 'ReadFile@20', 'CreateFileW@28', 'CloseHandle@4', 'DeleteFileW@4',
                 'GetEnvironmentVariableW@12', 'GetFileAttributesW@4', 'GetLastError@0',
                 'GetTickCount@0', 'Sleep@4', 'ExitProcess@4'),
    'USER32': ('CreateWindowExW@48', 'DestroyWindow@4', 'PeekMessageW@20', 'TranslateMessage@4', 'DispatchMessageW@4'),
}


def digest(data):
    return {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


def inspect(data, arch, dll):
    pe = pefile.PE(data=data)
    if pe.FILE_HEADER.Machine != {'x86': 0x14c, 'x64': 0x8664}[arch] or \
            bool(pe.FILE_HEADER.Characteristics & 0x2000) != dll:
        raise ValueError(f'Unexpected PE architecture or type for {arch}')
    if dll:
        exports = [(entry.name, entry.ordinal) for entry in pe.DIRECTORY_ENTRY_EXPORT.symbols]
        if exports != [(b'DS_Entry', 1)]:
            raise ValueError(f'Unexpected DS export table for {arch}')
    else:
        imports = {entry.dll.upper(): {value.name for value in entry.imports} for entry in pe.DIRECTORY_ENTRY_IMPORT}
        if imports != {f'{dll}.DLL'.encode(): {name.split('@')[0].encode() for name in names}
                       for dll, names in IMPORTS.items()}:
            raise ValueError(f'Unexpected DSM probe imports for {arch}')


def verified_source(build, arch):
    receipt = json.loads((build / 'build-result.json').read_bytes())
    if receipt['arch'] != arch or not receipt['acquisition_callback_connected'] or \
            set(receipt['sources']) != set(SOURCES) or any(row['returncode'] for row in receipt['commands']):
        raise ValueError(f'Unexpected capture build receipt for {arch}')
    for name in SOURCES:
        data = (build / name).read_bytes()
        if (NATIVE / name).read_bytes() != data or digest(data)['sha256'] != receipt['sources'][name]:
            raise ValueError(f'Stale capture source: {name}')
    data = (build / DS).read_bytes()
    if digest(data) != {key: receipt[key] for key in ('bytes', 'sha256')}:
        raise ValueError(f'The capture image differs from the build receipt: {arch}')
    inspect(data, arch, dll=True)
    return data


def build_client(directory, arch, args):
    directory.mkdir()
    x86 = arch == 'x86'
    tool_env = {'PATH': '/usr/bin:/bin', 'LANG': 'C', 'LC_ALL': 'C'}
    linker_env = dict(tool_env)
    if args.linker_library_path:
        linker_env['DYLD_LIBRARY_PATH'] = args.linker_library_path
    for dll, names in IMPORTS.items():
        decorated = names if x86 else tuple(name.split('@')[0] for name in names)
        (directory / f'{dll}.def').write_text(f'LIBRARY {dll}.dll\nEXPORTS\n' + '\n'.join(decorated) + '\n')
        subprocess.run([args.dlltool, '-m', 'i386' if x86 else 'i386:x86-64', *(['-k'] if x86 else []),
                        '-d', f'{dll}.def', '-l', f'{dll}.lib'], cwd=directory, env=tool_env, check=True, timeout=90)
    commands = (
        [args.clang, '--target=' + ('i686' if x86 else 'x86_64') + '-pc-windows-msvc', '-std=c11',
         '-Wall', '-Wextra', '-Werror', '-O2', '-ffreestanding', '-fno-builtin', '-fno-stack-protector',
         *(['-mno-sse', '-mno-sse2'] if x86 else ['-fasynchronous-unwind-tables']),
         '-I', NATIVE, '-c', ROOT / 'tools/twain_dsm_probe.c', '-o', 'probe.obj'],
        [args.linker, '/machine:' + arch, '/nodefaultlib', '/subsystem:console,6.00',
         '/entry:m1136_twain_dsm_probe_main', '/Brepro', '/dynamicbase', '/nxcompat',
         '/safeseh' if x86 else '/highentropyva', '/out:' + CLIENT, 'probe.obj', *(f'{dll}.lib' for dll in IMPORTS)],
    )
    for command in commands:
        env = linker_env if command[0] == args.linker else tool_env
        subprocess.run(command, cwd=directory, env=env, check=True, timeout=90)
    data = (directory / CLIENT).read_bytes()
    inspect(data, arch, dll=False)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('x86-build', 'x64-build', 'clang', 'dlltool', 'linker', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--linker-library-path')
    args = parser.parse_args()
    if not all(getattr(args, tool).is_absolute() for tool in ('clang', 'dlltool', 'linker')):
        parser.error('expected absolute compiler and linker paths')
    files = {f'{arch}/{DS}': verified_source(getattr(args, arch + '_build'), arch) for arch in ('x86', 'x64')}
    out = args.output.resolve()
    out.mkdir(mode=0o700)
    for arch in ('x86', 'x64'):
        files[f'{arch}/{CLIENT}'] = build_client(out / ('probe-' + arch), arch, args)
    files['install_twain_source.ps1'] = (ROOT / 'tools/install_twain_source.ps1').read_bytes()
    files['COPYING'] = (ROOT / 'driver_reimplementation/licenses/JBIG-GPL-2.0.txt').read_bytes()
    files['README.md'] = (ROOT / 'analysis/reimplementation/twain-dsm-package/BUILD.md').read_bytes()
    sources = [f'driver_reimplementation/native/{name}' for name in SOURCES]
    sources += ['tools/build_capture_win32.py', 'tools/package_twain_dsm.py', 'tools/twain_dsm_probe.c',
                'tools/install_twain_source.ps1', 'driver_reimplementation/licenses/JBIG-GPL-2.0.txt',
                'analysis/reimplementation/twain-dsm-package/BUILD.md']
    files.update({f'source/{name}': (ROOT / name).read_bytes() for name in sources})
    manifest = {name: digest(data) for name, data in files.items()}
    files['PACKAGE.json'] = (json.dumps({'schema': 'm1136-bound-twain-dsm-lab-v1', 'files': manifest},
                                      indent=2, sort_keys=True) + '\n').encode()
    archive = out / 'm1136-twain-dsm-lab.zip'
    with ZipFile(archive, 'x') as output:
        for name, data in sorted(files.items()):
            entry = ZipInfo(name, (2026, 11, 29, 0, 0, 0))
            entry.external_attr = 0o100644 << 16
            output.writestr(entry, data)
    with ZipFile(archive) as checked:
        if {name: checked.read(name) for name in checked.namelist()} != files:
            raise RuntimeError('TWAIN ZIP readback differs from its sources')
    print(json.dumps(digest(archive.read_bytes()), sort_keys=True))


if __name__ == '__main__':
    main()
