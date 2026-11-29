"""Cross-build the isolated Windows GDI queue acceptance client."""
import argparse
import os
from pathlib import Path
import subprocess


SOURCE = Path(__file__).with_name('print_spooler_gdi.c').resolve()
IMPORTS = {
    'kernel32.dll': {
        'CompareStringOrdinal': 20, 'ExitProcess': 4, 'GetFileAttributesW': 4,
        'GetLastError': 0, 'GetProcessHeap': 0, 'GetStdHandle': 4,
        'HeapAlloc': 12, 'HeapFree': 12, 'WriteFile': 20,
    },
    'gdi32.dll': {
        'AbortDoc': 4, 'CreateDCW': 16, 'DeleteDC': 4, 'EndDoc': 4,
        'EndPage': 4, 'GetDeviceCaps': 8, 'PatBlt': 24, 'StartDocW': 8, 'StartPage': 4,
    },
    'winspool.drv': {
        'ClosePrinter': 4, 'DeviceCapabilitiesW': 20, 'DocumentPropertiesW': 24,
        'GetPrinterW': 20, 'OpenPrinterW': 12,
    },
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('output', 'clang', 'dlltool', 'linker', 'sdk-include', 'crt-include'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--linker-library-path')
    parser.add_argument('--arch', choices=('x86', 'x64'), required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir()
    x86 = args.arch == 'x86'
    target = ('i686' if x86 else 'x86_64') + '-pc-windows-msvc'
    includes = [args.sdk_include / 'um', args.sdk_include / 'shared', args.crt_include, args.sdk_include / 'ucrt']
    include_flags = [item for directory in includes for item in ('-isystem', directory.resolve())]

    def run(*command, env=None):
        subprocess.run(command, cwd=output, check=True, timeout=60, env=env)

    run(args.clang.resolve(), '--target=' + target, '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
        '-ffreestanding', '-fno-builtin', '-fno-ident', '-fno-stack-protector',
        *include_flags, '-c', SOURCE, '-o', 'print_spooler_gdi.obj')
    libraries = []
    for dll, functions in IMPORTS.items():
        name = dll.split('.')[0]
        contents = [f'LIBRARY {dll}', 'EXPORTS']
        contents.extend(f'    {function}' + (f'@{stack}' if x86 else '') for function, stack in functions.items())
        (output / (name + '.def')).write_text('\n'.join(contents) + '\n', encoding='ascii')
        library = name + '.lib'
        # Keep llvm-dlltool's filename so LLVM selects the correct tool mode.
        run(args.dlltool.absolute(), '-m', 'i386' if x86 else 'i386:x86-64', *(['-k'] if x86 else []),
            '-d', name + '.def', '-l', library)
        libraries.append(library)
    linker_env = os.environ.copy()
    if args.linker_library_path:
        linker_env['DYLD_LIBRARY_PATH'] = args.linker_library_path
    run(args.linker.absolute(), '/nodefaultlib', '/machine:' + args.arch, '/dynamicbase', '/nxcompat',
        '/Brepro', '/subsystem:console,6.00', '/entry:print_spooler_gdi_main',
        '/out:print_spooler_gdi.exe', 'print_spooler_gdi.obj', *libraries, env=linker_env)


if __name__ == '__main__':
    main()
