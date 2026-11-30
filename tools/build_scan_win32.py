"""Cross-build the independent x86 USBSCAN transport; no PE execution."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ('scanner_usb_win32.h', 'scanner_usb_win32.c', 'scanner_win32_api.h',
           'scanner_win32.def', 'scanner_kernel32.def', 'scanner_setupapi.def','scanner_advapi32.def')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('output', 'clang', 'dlltool', 'linker'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--linker-library-path')
    args = parser.parse_args()
    if any(not tool.is_absolute() for tool in (args.clang, args.dlltool, args.linker)):
        raise ValueError('Explicit absolute tool paths required')
    work = args.output.absolute()
    work.mkdir(mode=0o700, parents=False, exist_ok=False)
    for name in SOURCES:
        (work/name).write_bytes((ROOT/'driver_reimplementation/native'/name).read_bytes())
    commands = []

    def command(label, argv, link=False):
        env = {'PATH': '/usr/bin:/bin', 'LANG': 'C', 'LC_ALL': 'C'}
        if link and args.linker_library_path:
            env['DYLD_LIBRARY_PATH'] = args.linker_library_path
        argv = list(map(str, argv))
        result = subprocess.run(argv, cwd=work, env=env, stdin=subprocess.DEVNULL,
                                capture_output=True, close_fds=True, timeout=90)
        (work/(label+'.stdout')).write_bytes(result.stdout)
        (work/(label+'.stderr')).write_bytes(result.stderr)
        commands.append({'label': label, 'args': argv, 'returncode': result.returncode})
        (work/'commands.json').write_text(json.dumps(commands, indent=2)+'\n')
        if result.returncode:
            raise RuntimeError(label+': '+result.stderr.decode(errors='replace')[:1500])

    command('compile', [args.clang, '--target=i686-pc-windows-msvc', '-std=c11',
            '-Wall', '-Wextra', '-Werror', '-O2', '-ffreestanding', '-fno-builtin',
            '-fno-stack-protector', '-fno-ident', '-c', 'scanner_usb_win32.c', '-o', 'scanner_usb_win32.obj'])
    for library in ('kernel32', 'setupapi', 'advapi32'):
        command('import-'+library, [args.dlltool, '-m', 'i386', '-k', '-d',
                'scanner_'+library+'.def', '-l', library+'.lib'])
    command('link', [args.linker, '/dll', '/noentry', '/nodefaultlib', '/machine:x86',
            '/subsystem:windows,5.01', '/safeseh', '/dynamicbase', '/nxcompat', '/Brepro',
            '/opt:ref', '/opt:icf', '/def:scanner_win32.def', '/out:m1136_scanner_usb_partial.dll',
            '/implib:m1136_scanner_usb_partial.lib', 'scanner_usb_win32.obj', 'kernel32.lib', 'setupapi.lib','advapi32.lib'], link=True)
    binary = (work/'m1136_scanner_usb_partial.dll').read_bytes()
    result = {'result': 'partial-windows-x86-scanner-transport-cross-built',
              'bytes': len(binary), 'sha256': hashlib.sha256(binary).hexdigest(),
              'sources': {name: hashlib.sha256((work/name).read_bytes()).hexdigest() for name in SOURCES},
              'commands': commands, 'pe_executions': 0, 'device_operations': 0,
              'twain_backend_connected': False, 'driver_complete': False}
    (work/'build-result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({k: v for k, v in result.items() if k not in ('sources', 'commands')}, indent=2))


if __name__ == '__main__':
    main()
