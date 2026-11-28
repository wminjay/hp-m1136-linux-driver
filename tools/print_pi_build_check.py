#!/usr/bin/env python3
"""Stage B only: build real backend, execute ONLY audited fake-linked tests.

Default is local manifest verification, with no subprocesses. --execute requires
separate permission for Pi upload/build. No installation, service control,
libusb loading/enumeration, device access, printing, or real CLI execution.
Trust boundary: approved source bundle and existing OS/compiler/binutils.
This is a fake-link boundary, NOT an OS sandbox against malicious host tools.
"""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import resource
import stat
import struct
import subprocess

FILES = frozenset({
    'driver_reimplementation/native/print_usb_linux.h',
    'driver_reimplementation/native/print_usb_linux.c',
    'driver_reimplementation/native/print_usb_main.c',
    'driver_reimplementation/licenses/JBIG-GPL-2.0.txt',
    'tools/print_usb_fake.h', 'tools/print_usb_fake.c',
    'tools/build_print_usb.sh', 'tools/print_pi_build_check.py',
    'test_print_usb_linux.c', 'fixtures/offline-synthetic.job',
    'BUILD-ONLY.md',
})
USB_SYMBOLS = frozenset({
    'libusb_get_version', 'libusb_init', 'libusb_exit', 'libusb_get_device_list',
    'libusb_free_device_list', 'libusb_get_bus_number', 'libusb_get_device_address',
    'libusb_get_port_numbers', 'libusb_get_device_descriptor',
    'libusb_get_active_config_descriptor', 'libusb_free_config_descriptor',
    'libusb_open', 'libusb_close', 'libusb_set_auto_detach_kernel_driver',
    'libusb_kernel_driver_active', 'libusb_claim_interface', 'libusb_release_interface',
    'libusb_get_configuration', 'libusb_control_transfer', 'libusb_bulk_transfer',
})
HEADER = Path('/usr/include/libusb-1.0/libusb.h')
HEADER_SHA = 'ca94b99bf4ca9c588804eb0b2187f237a165d80b22054a27608abee3280b8eb0'
LIBRARY = Path('/usr/lib/arm-linux-gnueabihf/libusb-1.0.so.0.3.0')
LIBRARY_SHA = '3d8f27a2e7fcf3ea3ada5ddc18b89912490d704a43eb89b3ae2691a22a1059ba'
FIXTURE_SHA = '30fa9475c3911332069d6b6c20bfc509ee0523aead2da8b6ead5347131561b47'
FIXTURE_BYTES = 56455
TOOLS = frozenset({'/usr/bin/cc', '/usr/bin/pkg-config', '/usr/bin/nm', '/usr/bin/readelf', '/bin/sh'})


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def regular(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, 'Not a single-link regular file: ' + str(path))
    require(info.st_size <= 2*1024*1024, 'File exceeds bundle budget')
    return info


def verify_bundle(root, expected):
    require(re.fullmatch('[0-9a-f]{64}', expected) is not None, 'Invalid manifest digest')
    require(not root.is_symlink() and root.is_dir(), 'Bundle must be a real directory')
    manifest_path = root / 'manifest.json'
    regular(manifest_path)
    require(digest(manifest_path) == expected, 'Manifest digest mismatch')
    manifest = json.loads(manifest_path.read_text())
    require(manifest['schema'] == 'm1136-print-pi-build-only-v1', 'Unknown bundle schema')
    require(set(manifest['files']) == FILES, 'Bundle file allowlist mismatch')
    expected_dirs = {str(p) for name in FILES for p in Path(name).parents if str(p) != '.'}
    seen = set()
    for path in root.rglob('*'):
        name = str(path.relative_to(root))
        require(not path.is_symlink(), 'Symlink in bundle: ' + name)
        if path.is_dir():
            require(name in expected_dirs, 'Unexpected directory: ' + name)
        else:
            regular(path)
            require(name in FILES or name == 'manifest.json', 'Unexpected file: ' + name)
            seen.add(name)
    require(seen == FILES | {'manifest.json'}, 'Missing bundle file')
    for name, metadata in manifest['files'].items():
        path = root / name
        require(path.stat().st_size == metadata['bytes'] and digest(path) == metadata['sha256'], 'Source mismatch: ' + name)
    fixture = root / 'fixtures/offline-synthetic.job'
    require(fixture.stat().st_size == FIXTURE_BYTES and digest(fixture) == FIXTURE_SHA, 'Not the approved synthetic fixture')
    return manifest


def audit_fake(defined, undefined, dynamic):
    strong = set(re.findall(r'^\S+\s+T\s+(libusb_\w+)$', defined, re.M))
    require(strong == USB_SYMBOLS, 'Fake does not define all and only reviewed libusb symbols')
    require(re.search(r'^\S+\s+T\s+pu_test_clock$', defined, re.M) is not None, 'Missing fake clock')
    require(re.search(r'\blibusb_\w+', undefined) is None, 'Unresolved real libusb reference')
    needed = re.findall(r'\(NEEDED\).*\[([^]]+)\]', dynamic)
    require(needed and set(needed) <= {'libc.so.6', 'libgcc_s.so.1', 'ld-linux-armhf.so.3'}, 'Unexpected fake dynamic dependency')
    require(not re.search(r'\((?:RPATH|RUNPATH)\)', dynamic), 'Unexpected dynamic search path')
    return needed


def audit_arm(header, attributes):
    require(re.search(r'Class:\s+ELF32\b', header) is not None, 'Not ELF32')
    require(re.search(r'Machine:\s+ARM\s*$', header, re.M) is not None, 'Not ARM')
    require('little endian' in header and 'hard-float ABI' in header, 'Wrong ARM ABI')
    require(re.search(r'Tag_CPU_arch:\s+(v6|v6K|v6KZ)\s*$', attributes, re.M) is not None, 'Not reviewed ARMv6 architecture')


def permitted_command(command, audited):
    require(bool(command) and str(command[0]) in TOOLS | set(audited), 'Command not allowed; production backend is never executable here')


def execute(root, output, manifest_sha):
    verify_bundle(root, manifest_sha)
    require(platform.system() == 'Linux' and platform.machine() == 'armv6l' and struct.calcsize('P') == 4, 'Execution limited to approved Linux ARMv6/32-bit environment')
    root, output = root.resolve(), output.absolute()
    require(not output.exists() and not output.is_symlink(), 'New output directory required')
    require(root not in output.resolve().parents and output.resolve() != root, 'Build output must be outside the source bundle')
    require(digest(HEADER) == HEADER_SHA and digest(LIBRARY) == LIBRARY_SHA, 'Installed libusb files changed; review required')
    os.umask(0o077)
    output.mkdir(mode=0o700)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    env = {'PATH': '/usr/bin:/bin', 'HOME': str(output), 'LC_ALL': 'C', 'LANG': 'C',
           'TMPDIR': str(output), 'CC': '/usr/bin/cc'}
    audited = set()
    report = {'phase': 'starting', 'manifest_sha256': manifest_sha,
              'started': datetime.datetime.now().astimezone().isoformat(),
              'system': platform.system(), 'machine': platform.machine(), 'python': platform.python_version(),
              'kernel': platform.release(), 'pointer_bits': struct.calcsize('P')*8,
              'libusb_header_sha256': digest(HEADER), 'libusb_library_sha256': digest(LIBRARY),
              'production_backend_executed': False, 'real_libusb_executed': False,
              'test_implementation': 'fake libusb symbols, not an OS sandbox',
              'device_access_or_service_changes': False, 'commands': []}
    def save():
        temp = output / 'report.tmp'
        with temp.open('w') as f:
            json.dump(report, f, indent=2); f.write('\n'); f.flush(); os.fsync(f.fileno())
        os.replace(temp, output/'report.json')
    def run(command, label, expected_rc=0):
        command = list(map(str, command))
        permitted_command(command, audited)
        report['phase'] = label
        entry = {'command': command, 'label': label, 'state': 'starting'}
        report['commands'].append(entry); save()
        result = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True, timeout=180)
        entry.update(state='returned', exit=result.returncode)
        (output/(label+'.log')).write_text(json.dumps(entry)+'\n--- stderr ---\n'+result.stderr+'\n--- stdout ---\n'+result.stdout)
        save()
        require(result.returncode == expected_rc, 'Unexpected command exit: ' + label)
        return result.stdout
    try:
        report['compiler'] = run(['/usr/bin/cc', '--version'], 'compiler')
        report['compiler_target'] = run(['/usr/bin/cc', '-dumpmachine'], 'compiler-target').strip()
        require(run(['/usr/bin/pkg-config', '--modversion', 'libusb-1.0'], 'libusb-version').strip() == '1.0.26', 'Unreviewed libusb version')
        # Deliberately NO pkg-config --libs for fake executables.
        native = root/'driver_reimplementation/native'
        base = ['/usr/bin/cc', '-std=c11', '-D_POSIX_C_SOURCE=200809L', '-DPU_OFFLINE_TEST',
                '-O2', '-Wall', '-Wextra', '-Werror', '-march=armv6', '-mfpu=vfp', '-mfloat-abi=hard',
                '-I'+str(HEADER.parent), '-I'+str(native), '-I'+str(root/'tools')]
        backend, fake = native/'print_usb_linux.c', root/'tools/print_usb_fake.c'
        programs = {}
        for name, main in [('fake-tests', root/'test_print_usb_linux.c'), ('fake-cli', native/'print_usb_main.c')]:
            binary = output/name
            run(base+[backend, fake, main, '-o', binary], 'compile-'+name)
            header = run(['/usr/bin/readelf', '-h', binary], name+'-elf-header')
            attrs = run(['/usr/bin/readelf', '-A', binary], name+'-elf-attributes')
            audit_arm(header, attrs)
            defined = run(['/usr/bin/nm', '-g', '--defined-only', binary], name+'-defined')
            undefined = run(['/usr/bin/nm', '-u', binary], name+'-undefined')
            dynamic = run(['/usr/bin/readelf', '-d', binary], name+'-dynamic')
            audit_fake(defined, undefined, dynamic)
            audited.add(str(binary)); programs[name] = binary
        fixture = root/'fixtures/offline-synthetic.job'
        result = json.loads(run([programs['fake-tests'], fixture], 'run-fake-tests'))
        require(result == {'native_cases': 64, 'fixture_bytes_compared': FIXTURE_BYTES, 'live_resources': 0, 'fake_usb': True}, 'Fake native result mismatch')
        report['fake_native_result'] = result
        cli = programs['fake-cli']
        require('OFFLINE TEST BUILD' in run([cli, '--help'], 'fake-cli-help'), 'Not a fake CLI')
        run([cli], 'fake-cli-no-guards', expected_rc=2)
        arguments = ['--execute', '--service-window-confirmed', '--usb-lifecycle-ack', '1', '7', '1.2', 'TEST-M1136', fixture, '100', '1000']
        result = json.loads(run([cli, *arguments], 'fake-cli-synthetic-job'))
        require(result['offline_test_build'] is True and result['device_print_verified'] is False and result['result_code'] == 0 and result['confirmed_bytes'] == FIXTURE_BYTES, 'Fake CLI result mismatch')
        report['fake_cli_result'] = result
        # Production program is compiled and inspected as DATA; never added to audited.
        run(['/bin/sh', root/'tools/build_print_usb.sh', output/'production-build-only'], 'production-compile-only')
        production = output/'production-build-only/m1136-print-usb'
        audit_arm(run(['/usr/bin/readelf', '-h', production], 'production-elf-header'),
                  run(['/usr/bin/readelf', '-A', production], 'production-elf-attributes'))
        dynamic = run(['/usr/bin/readelf', '-d', production], 'production-dynamic')
        require('libusb-1.0.so.0' in re.findall(r'\(NEEDED\).*\[([^]]+)\]', dynamic), 'Real backend not linked to expected library')
        defined = run(['/usr/bin/nm', '-g', '--defined-only', production], 'production-defined')
        undefined = run(['/usr/bin/nm', '-u', production], 'production-undefined')
        require('pu_test_clock' not in defined and re.search(r'\blibusb_\w+', defined) is None, 'Fake symbols in production build')
        require(set(re.findall(r'\b(libusb_\w+)\b', undefined)) == USB_SYMBOLS, 'Production binding symbol mismatch')
        verify_bundle(root, manifest_sha)
        report.update(phase='build_and_fake_tests_passed', production_backend_built=True,
                      binary_hashes={str(p.relative_to(output)): digest(p) for p in [*programs.values(), production]},
                      completed=datetime.datetime.now().astimezone().isoformat())
        save()
        return report
    except Exception as exc:
        report.update(phase_at_error=report['phase'], phase='failed', error=type(exc).__name__+': '+str(exc))
        save()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bundle', type=Path)
    parser.add_argument('--manifest-sha256', required=True)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    verify_bundle(args.bundle, args.manifest_sha256)
    if not args.execute:
        print(json.dumps({'mode': 'verify-only', 'files_verified': len(FILES),
                          'subprocesses_started': False, 'device_access': False,
                          'production_backend_execution_permitted': False}))
        return
    if args.output is None:
        parser.error('--output required with --execute')
    report = execute(args.bundle, args.output, args.manifest_sha256)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
