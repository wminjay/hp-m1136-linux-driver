"""Build x86/x64 KMDF path probes for a read-only Windows test."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('output', 'clang', 'dlltool', 'linker'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--linker-library-path')
    args = parser.parse_args()
    args.output.mkdir()
    native = ROOT / 'driver_reimplementation/native'
    sources = [native / 'wdf_path.c', native / 'wdf_path_win32.c', ROOT / 'test_wdf_path_win32.c']
    receipt = {}
    for arch, target, machine in (('x86', 'i686', 'i386'), ('x64', 'x86_64', 'i386:x86-64')):
        output = (args.output / arch).resolve()
        output.mkdir()
        definitions = output / 'kernel32.def'
        exports = {'GetWindowsDirectoryW': 8, 'GetLastError': 0, 'GetStdHandle': 4, 'WriteFile': 20,
                   'ExitProcess': 4}
        definitions.write_text('LIBRARY KERNEL32.dll\nEXPORTS\n' +
                               ''.join(f'{name}{f"@{size}" if arch == "x86" else ""}\n'
                                       for name, size in exports.items()))
        library = output / 'kernel32.lib'
        commands = [[args.dlltool, '-m', machine, '-k', '-d', definitions, '-l', library]]
        objects = []
        for source in sources:
            obj = output / (source.stem + '.obj')
            objects.append(obj)
            commands.append([args.clang, f'--target={target}-pc-windows-msvc', '-std=c11', '-O2',
                             '-Wall', '-Wextra', '-Werror', '-ffreestanding', '-fno-builtin',
                             '-fno-stack-protector', '-I', native, '-c', source, '-o', obj])
        probe = output / f'wdf-path-{arch}.exe'
        commands.append([args.linker, f'/machine:{arch}', '/subsystem:console', '/entry:mainCRTStartup',
                         '/nodefaultlib', '/Brepro', f'/out:{probe}', *objects, library])
        commands = [list(map(str, command)) for command in commands]
        (output / 'commands.json').write_text(json.dumps(commands, indent=2) + '\n')
        for command in commands[:-1]:
            subprocess.run(command, check=True, timeout=60)
        environment = os.environ.copy()
        if args.linker_library_path:
            environment['DYLD_LIBRARY_PATH'] = args.linker_library_path
        subprocess.run(commands[-1], check=True, timeout=60, env=environment)
        receipt[arch] = {'probe': probe.name, 'sha256': hashlib.sha256(probe.read_bytes()).hexdigest()}
    receipt['sources'] = {source.name: hashlib.sha256(source.read_bytes()).hexdigest()
                          for source in [*sources, native / 'wdf_path.h']}
    (args.output / 'build-result.json').write_text(json.dumps(receipt, indent=2) + '\n')


if __name__ == '__main__':
    main()
