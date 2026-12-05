#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Build the Linux M1136 CUPS and maintenance command package on its target."""
import argparse
import gzip
import hashlib
import io
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / 'driver_reimplementation/native'
PACKAGE = 'm1136-independent'
RUNTIME = f'/usr/lib/{PACKAGE}'
STATE = f'/var/lib/{PACKAGE}'
BACKEND = '/usr/lib/cups/backend/m1136usb'
CUPS_INSTANCE = f'{RUNTIME}/cups'
MODULES = (
    '__init__', 'device_linux', 'loader', 'management_protocol', 'management_run',
    'print_cups_documents', 'print_cups_job_ticket', 'print_cups_usb', 'print_job', 'print_jbig', 'print_jbig_at', 'print_jbig_tables',
    'print_jbig_tpb', 'print_maintenance_http', 'print_maintenance_ipp', 'print_maintenance_scanner',
    'print_zjs', 'scanner_bridge', 'scanner_capture', 'scanner_capture_files',
    'scanner_capture_profile', 'scanner_capture_run', 'scanner_completion', 'scanner_configure', 'scanner_linux',
    'scanner_rows', 'scanner_session', 'scanner_settings', 'scanner_transport', 'scanner_wire', 'usb_lease',
)
COMMANDS = {
    'm1136-scan-capture': ('scan_capture_once', 'libscan_usb_linux.so'),
    'm1136-sane-capture-worker': ('scan_sane_worker', 'libscan_usb_linux.so'),
    'm1136-scan-settings': ('scan_configure_once', 'libscan_usb_linux.so'),
    'm1136-management': ('management_once', 'libdevice_usb_linux.so'),
}
COMMAND_MODULES = ('print_first_page_issue', 'm1136_boot_mode', 'm1136_legacy_guard', 'scan_reconnect_probe',
                   'scan_recover_reconnect', 'print_recover_reconnect', 'm1136_cutover',
                   'm1136_network', 'print_first_page_live_status', 'print_cups_policy_metadata', 'scan_capture_package',
                   'scan_capture_verify', 'scan_configure_verify', 'scan_sane_1200',
                   *(module for module, _ in COMMANDS.values()))
LEGACY_UNITS = ('airsaned.service', 'cups.service', 'cups.socket', 'cups.path')
SYSTEMD_UNITS = ('m1136-airsaned.service', 'm1136-cupsd.service', 'm1136-legacy-usb-guard.service',
                 'm1136-independent-usb-guard.service', 'm1136-independent-boot.target')


def source_archive(output, version, epoch):
    paths = [
        'analysis/reimplementation/linux-deb/BUILD.md',
        'device_protocol.py',
        'tools/build_m1136_linux_deb.py',
        'tools/m1136_cups_prepare.sh',
        'tools/m1136_gziptoany.py',
        'tools/m1136_gstoraster.py',
        'driver_reimplementation/licenses/JBIG-GPL-2.0.txt',
        'driver_reimplementation/licenses/PACKAGE-COPYRIGHT',
        *(f'driver_reimplementation/systemd/{name}' for name in SYSTEMD_UNITS),
        'driver_reimplementation/systemd/legacy-usb-guard.conf',
        *(f'tools/{name}.py' for name in COMMAND_MODULES),
        *(f'driver_reimplementation/{name}.py' for name in MODULES),
        *(f'driver_reimplementation/native/{name}' for name in (
            'device_usb_linux.c', 'device_usb_linux.h', 'm1136-cups.ppd',
            'print_cups_filter.c', 'print_pdf_ranges.cc', 'print_raster_preflight.c', 'print_jbig_internal.h', 'print_job.c',
            'print_job.h', 'print_job_tables.h', 'sane_m1136.c',
            'scan_contrast.c', 'scan_contrast.h',
            'scanner_usb_linux.c', 'scanner_usb_linux.h',
        )),
    ]
    sources = [(name, (ROOT / name).read_bytes()) for name in sorted(paths)]
    with output.open('xb') as file, gzip.GzipFile(filename='', mode='wb', fileobj=file, mtime=epoch) as zipped:
        with tarfile.open(fileobj=zipped, mode='w', format=tarfile.PAX_FORMAT) as archive:
            for name, data in sources:
                member = tarfile.TarInfo(f'{PACKAGE}-{version}/{name}')
                member.size = len(data)
                member.mtime = epoch
                archive.addfile(member, io.BytesIO(data))


def command(*args, env=None):
    subprocess.run(args, check=True, env=env)


def generate(path, text, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')
    path.chmod(mode)


def copy(source, path, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, path)
    path.chmod(mode)


def launch_script(entry, module, library, digest, *, backend=False, device_lock=True, private_cups=False):
    program = f'import sys; sys.path.insert(0, sys.argv.pop(1)); from {module} import main; raise SystemExit(main())'
    pin = '--sha256' if backend else '--library-sha256'
    options = f'--library "$base/{library}" {pin} {digest}'
    if device_lock:
        options += f' --device-lock "$prefix{STATE}/usb.lease"'
    if private_cups:
        options += ' --cups-socket "$prefix/run/m1136-independent-cups/cups.sock"'
        options += ' --render-token "$prefix/run/m1136-independent-cups/render-token"'
    if backend:
        arguments = f'{options} --state "$prefix{STATE}/print" -- "$@"'
    else:
        arguments = f'"$@" {options}'
    return f'''#!/bin/sh
set -eu
entry=$(readlink -f -- "$0")
prefix=${{entry%{entry}}}
test "$prefix" != "$entry"
base="$prefix{RUNTIME}"
exec /usr/bin/python3 -I -B -c {shlex.quote(program)} "$base" {arguments}
'''


def build(stage, output, version, arch, cc, cups_headers, epoch, *, cxx='c++', qpdf_headers=(),
          full_platen_candidate=False, full_platen_gray_candidate=False, gray_1200_roi_candidate=False):
    runtime = stage / RUNTIME.lstrip('/')
    for name in MODULES:
        copy(ROOT / 'driver_reimplementation' / f'{name}.py', runtime / 'driver_reimplementation' / f'{name}.py')
    for name in COMMAND_MODULES:
        copy(ROOT / 'tools' / f'{name}.py', runtime / 'tools' / f'{name}.py')
    copy(ROOT / 'device_protocol.py', runtime / 'device_protocol.py')
    copy(NATIVE / 'm1136-cups.ppd', stage / f'usr/share/ppd/{PACKAGE}/m1136.ppd')
    systemd = stage / 'lib/systemd/system'
    for name in SYSTEMD_UNITS:
        copy(NATIVE.parent / 'systemd' / name, systemd / name)
    for name in LEGACY_UNITS:
        copy(NATIVE.parent / 'systemd/legacy-usb-guard.conf', systemd / f'{name}.d/50-m1136-usb-guard.conf')
    generate(runtime / 'legacy-usb-guard', f'''#!/bin/sh
set -eu
entry=$(readlink -f -- "$0")
exec /usr/bin/python3 -I -B -c 'import sys; sys.path.insert(0, sys.argv.pop(1)); from tools.m1136_legacy_guard import main; raise SystemExit(main())' "$(dirname "$entry")" "$@"
''', 0o555)
    sane_conf = stage / f'usr/share/{PACKAGE}/sane'
    generate(sane_conf / 'dll.conf', 'm1136\n')
    for name in ('options.conf', 'ignore.conf'):
        generate(sane_conf / name, '')
    copy(ROOT / 'driver_reimplementation/licenses/JBIG-GPL-2.0.txt',
         stage / f'usr/share/doc/{PACKAGE}/JBIG-GPL-2.0.txt')
    copy(ROOT / 'driver_reimplementation/licenses/PACKAGE-COPYRIGHT',
         stage / f'usr/share/doc/{PACKAGE}/copyright')

    env = dict(os.environ, SOURCE_DATE_EPOCH=str(epoch))
    flags = [cc, '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', f'-ffile-prefix-map={ROOT}=.']
    filter_path = stage / 'usr/lib/cups/filter/rastertom1136'
    filter_path.parent.mkdir(parents=True)
    command(*flags, *cups_headers, NATIVE / 'print_cups_filter.c', NATIVE / 'print_job.c',
            '-Wl,-z,relro,-z,now', '-l:libcups.so.2', '-o', filter_path, env=env)
    filter_path.chmod(0o555)
    sane_path = stage / 'usr/lib/arm-linux-gnueabihf/sane/libsane-m1136.so.1'
    sane_path.parent.mkdir(parents=True, exist_ok=True)
    sane_flags = ['-DM1136_SANE_FULL_PLATEN_600=1'] if full_platen_candidate else []
    if full_platen_gray_candidate:
        sane_flags.append('-DM1136_SANE_FULL_PLATEN_600_GRAY=1')
    if gray_1200_roi_candidate:
        sane_flags.append('-DM1136_SANE_1200_GRAY_ROI=1')
    command(*flags, *sane_flags, '-fPIC', '-shared', NATIVE / 'sane_m1136.c', NATIVE / 'scan_contrast.c',
            '-Wl,-soname,libsane-m1136.so.1', '-Wl,-z,relro,-z,now', '-o', sane_path, env=env)
    sane_path.chmod(0o555)
    if subprocess.check_output(['pkg-config', '--modversion', 'libusb-1.0'], text=True).strip() != '1.0.26':
        raise ValueError('The native USB adapters require libusb 1.0.26')
    usb_cflags = shlex.split(subprocess.check_output(['pkg-config', '--cflags', 'libusb-1.0'], text=True))
    pins = {}
    for library, name in (('libscan_usb_linux.so', 'scanner_usb_linux.c'), ('libdevice_usb_linux.so', 'device_usb_linux.c')):
        path = runtime / library
        command(*flags, *usb_cflags, '-fPIC', '-shared', '-Wl,-z,relro,-z,now', NATIVE / name,
                '-lusb-1.0', '-o', path, env=env)
        path.chmod(0o555)
        pins[library] = hashlib.sha256(path.read_bytes()).hexdigest()
    library = 'libdevice_usb_linux.so'
    generate(stage / BACKEND.lstrip('/'), launch_script(BACKEND, 'driver_reimplementation.print_cups_usb',
                                                         library, pins[library], backend=True), 0o555)
    instance_backend = f'{CUPS_INSTANCE}/backend/m1136usb'
    generate(stage / instance_backend.lstrip('/'), launch_script(instance_backend, 'driver_reimplementation.print_cups_usb',
                                                                 library, pins[library], backend=True,
                                                                 private_cups=True), 0o555)
    copy(ROOT / 'tools/m1136_cups_prepare.sh', runtime / 'cups-prepare', 0o555)
    copy(ROOT / 'tools/m1136_network.py', runtime / 'm1136-network', 0o555)
    copy(ROOT / 'tools/scan_recover_reconnect.py', stage / 'usr/sbin/m1136-usb-recover', 0o555)
    for name, module in (('m1136-print-recover', 'print_recover_reconnect'), ('m1136-cutover', 'm1136_cutover')):
        entry = f'/usr/sbin/{name}'
        generate(stage / entry.lstrip('/'), f'''#!/bin/sh
set -eu
entry=$(readlink -f -- "$0")
prefix=${{entry%{entry}}}
test "$prefix" != "$entry"
exec /usr/bin/python3 -I -B -c 'import sys; sys.path.insert(0, sys.argv.pop(1)); from tools.{module} import main; raise SystemExit(main())' "$prefix{RUNTIME}" "$@"
''', 0o555)
    for path in ('daemon/cups-exec', 'filter/imagetopdf', 'filter/texttopdf'):
        generate(stage / CUPS_INSTANCE.lstrip('/') / path,
                 f'#!/bin/sh\nexec /usr/lib/cups/{path} "$@"\n', 0o555)
    copy(ROOT / 'tools/m1136_gziptoany.py', stage / CUPS_INSTANCE.lstrip('/') / 'filter/gziptoany', 0o555)
    copy(ROOT / 'tools/m1136_gstoraster.py', stage / CUPS_INSTANCE.lstrip('/') / 'filter/gstoraster', 0o555)
    pdf_filter = stage / CUPS_INSTANCE.lstrip('/') / 'filter/pdftopdf'
    command(cxx, '-std=c++17', '-Wall', '-Wextra', '-Werror', '-O2', f'-ffile-prefix-map={ROOT}=.',
            '-DPOINTERHOLDER_TRANSITION=4', *cups_headers, *qpdf_headers, NATIVE / 'print_pdf_ranges.cc',
            '-Wl,-z,relro,-z,now', '-l:libcups.so.2', '-l:libqpdf.so.29', '-o', pdf_filter, env=env)
    pdf_filter.chmod(0o555)
    raster_preflight = stage / CUPS_INSTANCE.lstrip('/') / 'filter/rastertopdf'
    command(*flags, *cups_headers, NATIVE / 'print_raster_preflight.c',
            '-Wl,-z,relro,-z,now', '-l:libcups.so.2', '-o', raster_preflight, env=env)
    raster_preflight.chmod(0o555)
    filter_entry = f'{CUPS_INSTANCE}/filter/rastertom1136'
    generate(stage / filter_entry.lstrip('/'), f'''#!/bin/sh
set -eu
entry=$(readlink -f -- "$0")
prefix=${{entry%{filter_entry}}}
test "$prefix" != "$entry"
export M1136_RENDER_TOKEN_FILE="$prefix/run/m1136-independent-cups/render-token"
exec "$prefix/usr/lib/cups/filter/rastertom1136" "$@"
''', 0o555)
    for name, (module, library) in COMMANDS.items():
        entry = f'/usr/bin/{name}'
        generate(stage / entry.lstrip('/'), launch_script(entry, 'tools.' + module, library, pins[library]), 0o555)
    entry = f'{RUNTIME}/scan-reconnect-probe'
    library = 'libscan_usb_linux.so'
    generate(stage / entry.lstrip('/'), launch_script(
        entry, 'tools.scan_reconnect_probe', library, pins[library], device_lock=False), 0o555)

    generate(stage / f'usr/lib/tmpfiles.d/{PACKAGE}.conf', f'''d {STATE} 0755 root root -
d {STATE}/print 0700 lp lp -
d {STATE}/sane 0700 1000 1000 -
f {STATE}/usb.lease 0660 root lp -
''')
    generate(stage / 'DEBIAN/postinst', f'''#!/bin/sh
set -eu
if [ "$1" = configure ]; then
    if [ -n "${{DPKG_ROOT:-}}" ]; then
        systemd-tmpfiles --root="$DPKG_ROOT" --create {PACKAGE}.conf
    else
        systemd-tmpfiles --create {PACKAGE}.conf
        if [ -d /run/systemd/system ]; then
            systemctl daemon-reload
        fi
    fi
fi
''', 0o755)
    generate(stage / 'DEBIAN/prerm', f'''#!/bin/sh
set -eu
case "$1" in
    remove) ;;
    upgrade)
        dpkg --compare-versions "$2" lt {shlex.quote(version)} || exit 0
        ;;
    *) exit 0 ;;
esac
state="${{DPKG_ROOT:-}}{STATE}/cutover"
for receipt in "$state/boot.json" "$state/boot-restoring.json"; do
    if [ -e "$receipt" ] || [ -L "$receipt" ]; then
        echo "Run m1136-cutover disable-on-boot before removing or downgrading the driver." >&2
        exit 1
    fi
done
''', 0o755)
    generate(stage / 'DEBIAN/postrm', '''#!/bin/sh
set -eu
case "$1" in
    upgrade|remove|purge)
        if [ -z "${DPKG_ROOT:-}" ] && [ -d /run/systemd/system ]; then
            systemctl daemon-reload
        fi
        ;;
esac
''', 0o755)
    generate(stage / 'DEBIAN/control', f'''Package: {PACKAGE}
Version: {version}
Architecture: {arch}
Section: utils
Priority: optional
Maintainer: M1136 Power Research
Depends: cups (>= 2.4), cups-filters, curl, iproute2, libcups2, libqpdf29, libsane1, libstdc++6, libusb-1.0-0 (>= 2:1.0.26), libusb-1.0-0 (<< 2:1.0.27), psmisc, python3 (>= 3.10), systemd
Recommends: fonts-arphic-uming
Description: Independent CUPS and USB tools for the HP M1136 on printpi
 Includes CUPS printing for 18 fixed media sizes, a shared USB lease,
 and the configured scan, SANE and device-management entry points.
''')
    sums = []
    for path in sorted(stage.rglob('*')):
        if path.is_file() and path.parent != stage / 'DEBIAN':
            sums.append(f'{hashlib.md5(path.read_bytes()).hexdigest()}  {path.relative_to(stage)}\n')
    generate(stage / 'DEBIAN/md5sums', ''.join(sums))
    for path in (stage, *stage.rglob('*')):
        if path.is_dir():
            path.chmod(0o755)
        os.utime(path, (epoch, epoch))
    command('dpkg-deb', '--root-owner-group', '-Zgzip', '--uniform-compression', '--build', stage, output, env=env)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    destination = parser.add_mutually_exclusive_group(required=True)
    destination.add_argument('--output', type=Path, help='binary Debian package')
    destination.add_argument('--source-output', type=Path, help='corresponding source tar.gz')
    parser.add_argument('--epoch', type=int, required=True)
    parser.add_argument('--version', default='0.1.0~lab36')
    parser.add_argument('--cc', default='cc')
    parser.add_argument('--cxx', default='c++')
    parser.add_argument('--cups-include', type=Path)
    parser.add_argument('--qpdf-include', type=Path)
    parser.add_argument('--full-platen-600-rgb-candidate', action='store_true',
                        help='build the opt-in SANE candidate for a 600 dpi full-platen RGB8 scan')
    parser.add_argument('--full-platen-600-gray-candidate', action='store_true',
                        help='enable experimental 600 dpi full-platen Gray8 and Gray8-derived Lineart in SANE')
    parser.add_argument('--gray-1200-roi-candidate', action='store_true',
                        help='enable the experimental exact one-inch 1200 dpi Gray8 SANE request')
    args = parser.parse_args()
    output = args.source_output if args.source_output is not None else args.output
    if output.exists() or output.is_symlink() or args.epoch < 0 or not re.fullmatch(r'[0-9][A-Za-z0-9.+~:-]*', args.version):
        parser.error('expected a new output path, valid version and epoch')
    if args.source_output is not None:
        if args.epoch > 0xffffffff:
            parser.error('the source archive epoch must fit in the gzip header')
        if (args.cc != 'cc' or args.cxx != 'c++' or args.cups_include is not None or
                args.qpdf_include is not None or args.full_platen_600_rgb_candidate or
                args.full_platen_600_gray_candidate or args.gray_1200_roi_candidate):
            parser.error('compiler, include paths and build variants apply to binary package builds')
        source_archive(output, args.version, args.epoch)
        return
    arch = subprocess.check_output(['dpkg', '--print-architecture'], text=True).strip()
    if arch != 'armhf':
        parser.error('build this candidate natively on the target armhf Pi')
    cups_headers = ['-I', str(args.cups_include.resolve())] if args.cups_include else []
    qpdf_headers = ['-isystem', str(args.qpdf_include.resolve())] if args.qpdf_include else []
    with TemporaryDirectory(prefix='m1136-deb.', dir=args.output.resolve().parent) as staging:
        data = Path(staging) / 'package'
        data.mkdir()
        build(data, args.output.resolve(), args.version, arch, args.cc, cups_headers, args.epoch,
              cxx=args.cxx, qpdf_headers=qpdf_headers,
              full_platen_candidate=args.full_platen_600_rgb_candidate,
              full_platen_gray_candidate=args.full_platen_600_gray_candidate,
              gray_1200_roi_candidate=args.gray_1200_roi_candidate)


if __name__ == '__main__':
    main()
