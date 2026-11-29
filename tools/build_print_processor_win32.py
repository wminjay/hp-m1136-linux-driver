"""Build the independent RAW/IMF print processor for Windows x86 or x64."""
import argparse
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ('print_processor_win32', 'print_zimf_job', 'print_zimf', 'print_job', 'print_zimf_memory')
IMPORTS = {
    'KERNEL32': ('KERNEL32.dll', {
        'GetProcessHeap': 0, 'HeapAlloc': 12, 'HeapFree': 12, 'GetLastError': 0, 'SetLastError': 4,
        'AcquireSRWLockExclusive': 4, 'ReleaseSRWLockExclusive': 4, 'SleepConditionVariableSRW': 16,
        'WakeAllConditionVariable': 4,
    }),
    'SPOOLSS': ('SPOOLSS.dll', {
        'OpenPrinterW': 12, 'StartDocPrinterW': 12, 'ReadPrinter': 16, 'WritePrinter': 16,
        'EndDocPrinter': 4, 'ClosePrinter': 4, 'AbortPrinter': 4,
    }),
}
EXPORTS = {
    'OpenPrintProcessor': 8, 'ClosePrintProcessor': 4, 'ControlPrintProcessor': 8,
    'PrintDocumentOnPrintProcessor': 8, 'EnumPrintProcessorDatatypesW': 28,
    'GetPrintProcessorCapabilities': 20,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--arch', choices=('x86', 'x64'), required=True)
    for name in ('output', 'clang', 'dlltool', 'linker'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--linker-library-path')
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(exist_ok=False)
    x86 = args.arch == 'x86'
    target = 'i686' if x86 else 'x86_64'
    native = ROOT / 'driver_reimplementation/native'
    options = ['--target=' + target + '-pc-windows-msvc', '-std=c11', '-O2', '-Wall', '-Wextra',
               '-Werror', '-ffreestanding', '-fno-builtin', '-fno-ident', '-fno-stack-protector']
    if x86:
        options += ['-mno-sse', '-mno-sse2']
    for source in SOURCES:
        subprocess.run([args.clang, *options, '-c', native / (source + '.c'), '-o', source + '.obj'],
                       cwd=out, check=True)
    for name, (dll, entries) in IMPORTS.items():
        definition = out / (name + '.def')
        definition.write_text('LIBRARY ' + dll + '\nEXPORTS\n' +
                              ''.join(symbol + (f'@{size}' if x86 else '') + '\n'
                                      for symbol, size in entries.items()))
        subprocess.run([args.dlltool, '-m', 'i386' if x86 else 'i386:x86-64',
                        *(['-k'] if x86 else []), '-d', definition, '-l', name + '.lib'],
                       cwd=out, check=True)
    definition = out / 'processor.def'
    definition.write_text('LIBRARY m1136_print_processor\nEXPORTS\n' +
                          ''.join(name + (f'=_{name}@{size}' if x86 else '') + '\n'
                                  for name, size in EXPORTS.items()))
    environment = dict(os.environ)
    if args.linker_library_path:
        environment['DYLD_LIBRARY_PATH'] = args.linker_library_path
    subprocess.run([args.linker, '/machine:' + args.arch, '/dll', '/noentry', '/nodefaultlib',
                    '/dynamicbase', '/nxcompat', '/Brepro', '/subsystem:windows,6.00',
                    '/def:processor.def', '/out:m1136_print_processor.dll',
                    *[source + '.obj' for source in SOURCES], *[lib + '.lib' for lib in IMPORTS]],
                   cwd=out, env=environment, check=True)
    print(out / 'm1136_print_processor.dll')


if __name__ == '__main__':
    main()
