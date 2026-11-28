#!/usr/bin/env python3
"""Authorized read-only Pi preflight, sent to Python stdin; no remote files.

Reads sysfs/proc/cache and existing ordinary package/library files. No libusb,
USB device open, lsusb, scanimage, HPLIP, eSCL, install/build/service operations.
CUPS metadata queried only if already active AND its Unix socket already exists.
No document titles, command-line arguments, spool files, or image contents read.
Run only after separate host/preflight authorization. Does NOT grant execution
permission for any native backend, compilation, deployment or printing.
"""
import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import stat
import struct
import subprocess
import time

START = time.monotonic()
MAX_TEXT = 65536


def text(path, maximum=4096):
    try:
        with open(path, 'rb') as f:
            data = f.read(maximum + 1)
        if len(data) > maximum:
            return {'error': 'size_limit'}
        return data.rstrip(b'\x00\r\n').decode('utf-8', errors='replace')
    except OSError as exc:
        return {'error': type(exc).__name__, 'errno': exc.errno}


def link(path):
    try:
        return os.readlink(path)
    except OSError as exc:
        return {'error': type(exc).__name__, 'errno': exc.errno}


def command(args):
    try:
        p = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                           timeout=8, env={**os.environ, 'LC_ALL': 'C', 'SYSTEMD_PAGER': 'cat'})
        return {'command': args, 'returncode': p.returncode,
                'stdout': p.stdout[:MAX_TEXT].decode('utf-8', errors='replace'),
                'stderr': p.stderr[:MAX_TEXT].decode('utf-8', errors='replace'),
                'truncated': len(p.stdout) > MAX_TEXT or len(p.stderr) > MAX_TEXT}
    except subprocess.TimeoutExpired:
        return {'command': args, 'error': 'timeout'}
    except OSError as exc:
        return {'command': args, 'error': type(exc).__name__, 'errno': exc.errno}


def file_facts(path, maximum=4 * 1024 * 1024):
    """Existing ordinary library/header only; never load/link the object."""
    path = Path(path)
    try:
        s = path.stat()
        if not stat.S_ISREG(s.st_mode) or s.st_size > maximum:
            return {'path': str(path), 'error': 'not_bounded_regular_file'}
        h = hashlib.sha256()
        with path.open('rb') as f:
            remaining = maximum + 1
            while remaining:
                block = f.read(min(65536, remaining))
                if not block:
                    break
                h.update(block)
                remaining -= len(block)
        after = path.stat()
        stable = (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns) == (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)
        return {'path': str(path), 'resolved': str(path.resolve()), 'bytes': s.st_size,
                'sha256': h.hexdigest() if remaining else None, 'metadata_unchanged': stable,
                'uid': s.st_uid, 'gid': s.st_gid, 'mode': oct(stat.S_IMODE(s.st_mode))}
    except OSError as exc:
        return {'path': str(path), 'error': type(exc).__name__, 'errno': exc.errno}


def target_usb():
    matches = []
    base = Path('/sys/bus/usb/devices')
    for path in sorted(base.iterdir()):
        if ':' in path.name or not (path / 'idVendor').exists():
            continue
        if text(path / 'idVendor') != '03f0' or text(path / 'idProduct') != '042a':
            continue
        names = ('idVendor', 'idProduct', 'serial', 'manufacturer', 'product', 'busnum',
                 'devnum', 'devpath', 'bConfigurationValue', 'bNumConfigurations',
                 'bNumInterfaces', 'bcdDevice', 'bcdUSB', 'speed', 'authorized')
        facts = {'sysfs_name': path.name, 'resolved': str(path.resolve()),
                 'attributes': {name: text(path / name) for name in names},
                 'power': {name: text(path / 'power' / name) for name in ('control', 'runtime_status')},
                 'interfaces': []}
        # Cached binary descriptor file, NOT /dev/bus/usb or a device request.
        try:
            with (path / 'descriptors').open('rb') as f:
                raw = f.read(65537)
            facts['cached_descriptors'] = {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(),
                                           'hex': raw.hex() if len(raw) <= 65536 else None,
                                           'within_budget': len(raw) <= 65536}
        except OSError as exc:
            facts['cached_descriptors'] = {'error': type(exc).__name__, 'errno': exc.errno}
        for interface in sorted(base.glob(path.name + ':*')):
            values = ('bInterfaceNumber', 'bAlternateSetting', 'bNumEndpoints',
                      'bInterfaceClass', 'bInterfaceSubClass', 'bInterfaceProtocol', 'interface')
            entry = {'sysfs_name': interface.name, 'driver_symlink': link(interface / 'driver'),
                     'attributes': {name: text(interface / name) for name in values}, 'endpoints': []}
            for endpoint in sorted(interface.glob('ep_*')):
                values = ('bEndpointAddress', 'bmAttributes', 'wMaxPacketSize', 'bInterval',
                          'direction', 'type', 'interval')
                entry['endpoints'].append({'name': endpoint.name,
                                          'attributes': {name: text(endpoint / name) for name in values}})
            facts['interfaces'].append(entry)
        bus, address = facts['attributes']['busnum'], facts['attributes']['devnum']
        if isinstance(bus, str) and bus.isdecimal() and isinstance(address, str) and address.isdecimal():
            node = Path('/dev/bus/usb') / f'{int(bus):03d}' / f'{int(address):03d}'
            try:
                s = node.lstat()  # Metadata ONLY; never open this path.
                facts['device_node'] = {'path': str(node), 'uid': s.st_uid, 'gid': s.st_gid,
                                        'mode': oct(stat.S_IMODE(s.st_mode)),
                                        'is_character_device': stat.S_ISCHR(s.st_mode),
                                        'user_read_access': os.access(node, os.R_OK),
                                        'user_write_access': os.access(node, os.W_OK), 'opened': False}
            except OSError as exc:
                facts['device_node'] = {'path': str(node), 'error': type(exc).__name__, 'errno': exc.errno}
        matches.append(facts)
    return matches


def holders(nodes):
    """Only resolve fd symlinks, do not open any fd targets or collect other paths."""
    result = {'matched_fds': [], 'pid_count': 0, 'fd_directories_denied': 0,
              'races_or_other_errors': 0, 'truncated': False,
              'whole_device_exclusivity_proved': False}
    pids = sorted(p for p in Path('/proc').iterdir() if p.name.isdecimal())
    if len(pids) > 4096:
        result['truncated'] = True
    for proc in pids[:4096]:
        if time.monotonic() - START > 70:
            result['truncated'] = True
            break
        result['pid_count'] += 1
        try:
            fds = list((proc / 'fd').iterdir())
            if len(fds) > 4096:
                result['truncated'] = True
            for fd in fds[:4096]:
                try:
                    target = os.readlink(fd)
                except OSError:
                    result['races_or_other_errors'] += 1
                    continue
                if target.removesuffix(' (deleted)') in nodes:
                    result['matched_fds'].append({'pid': int(proc.name), 'fd': fd.name,
                                                  'comm': text(proc / 'comm', 256), 'target': target})
        except PermissionError:
            result['fd_directories_denied'] += 1
        except OSError:
            result['races_or_other_errors'] += 1
    return result


def main():
    report = {'started': datetime.datetime.now().astimezone().isoformat(),
              'scope': 'authorized read-only preflight, not a device query or deployment',
              'uid': os.getuid(), 'gid': os.getgid(), 'groups': os.getgroups(),
              'hostname': platform.node(), 'uname': list(os.uname()),
              'python': platform.python_version(), 'python_pointer_bits': struct.calcsize('P') * 8,
              'model': text('/proc/device-tree/model'), 'os_release': text('/etc/os-release'),
              'uptime': text('/proc/uptime'), 'operations': []}
    meminfo = text('/proc/meminfo', 16384)
    report['memory'] = [line for line in meminfo.splitlines() if line.split(':')[0] in (
        'MemTotal', 'MemAvailable', 'SwapTotal', 'SwapFree')] if isinstance(meminfo, str) else meminfo
    v = os.statvfs('/')
    report['root_storage'] = {'total_bytes': v.f_blocks * v.f_frsize,
                               'available_bytes': v.f_bavail * v.f_frsize}
    packages = ['libusb-1.0-0', 'libusb-1.0-0-dev', 'libc6', 'gcc', 'build-essential',
                'pkg-config', 'pkgconf', 'cups', 'hplip', 'libsane-hpaio']
    report['packages'] = command(['dpkg-query', '-W', '-f=${binary:Package}\t${Version}\t${Architecture}\t${db:Status-Status}\n', *packages])
    report['libraries'] = [file_facts(p) for p in (
        '/usr/lib/arm-linux-gnueabihf/libusb-1.0.so.0', '/usr/include/libusb-1.0/libusb.h',
        '/usr/lib/arm-linux-gnueabihf/pkgconfig/libusb-1.0.pc')]
    report['tools'] = {name: shutil.which(name) for name in ('cc', 'gcc', 'pkg-config', 'readelf', 'make', 'sha256sum')}
    for args in (['cc', '--version'], ['cc', '-dumpmachine'], ['pkg-config', '--modversion', 'libusb-1.0'],
                 ['pkg-config', '--cflags', '--libs', 'libusb-1.0'],
                 ['readelf', '-h', '/usr/lib/arm-linux-gnueabihf/libusb-1.0.so.0'],
                 ['readelf', '-A', '/usr/lib/arm-linux-gnueabihf/libusb-1.0.so.0']):
        report['operations'].append(command(args))
    units = ['cups.service', 'cups.socket', 'cups.path', 'airsaned.service',
             'avahi-daemon.service', 'saned.socket']
    properties = ['Id', 'LoadState', 'ActiveState', 'SubState', 'UnitFileState', 'MainPID',
                  'Result', 'ActiveEnterTimestamp', 'Triggers', 'TriggeredBy']
    report['services'] = command(['systemctl', 'show', '--no-pager', *units,
                                   *['--property=' + name for name in properties]])
    cups_active = command(['systemctl', 'show', 'cups.service', '--property=ActiveState', '--value'])
    report['cups_active_check'] = cups_active
    socket = Path('/run/cups/cups.sock')
    try:
        socket_exists = stat.S_ISSOCK(socket.stat().st_mode)
    except OSError:
        socket_exists = False
    report['cups_socket_exists'] = socket_exists
    if cups_active.get('returncode') == 0 and cups_active.get('stdout', '').strip() == 'active' and socket_exists:
        report['queue_status'] = command(['lpstat', '-h', str(socket), '-p', 'HP_M1136', '-a', 'HP_M1136'])
        report['unfinished_jobs'] = command(['lpstat', '-h', str(socket), '-W', 'not-completed', '-o', 'HP_M1136'])
    else:
        report['queue_status'] = {'not_queried': 'CUPS not confirmed active with existing socket; avoid socket activation'}
    report['scanner_job_state'] = {'unknown': True, 'reason': 'No eSCL/SANE/HPLIP calls; service-active does not establish scanner idle'}
    report['usb_start'] = target_usb()
    nodes = {item['device_node']['path'] for item in report['usb_start'] if 'device_node' in item}
    report['visible_holders'] = holders(nodes)
    report['usb_end'] = target_usb()
    report['usb_metadata_equal_at_two_observations'] = report['usb_start'] == report['usb_end']
    report['ended'] = datetime.datetime.now().astimezone().isoformat()
    report['elapsed_seconds'] = round(time.monotonic() - START, 3)
    report['limits'] = {'device_nodes_opened': False, 'libusb_loaded': False,
                         'services_changed': False, 'code_or_dependencies_installed': False,
                         'print_or_scan_requested': False, 'remote_files_created_by_probe': False,
                         'root_privileges_used': False, 'hardware_readiness_proved': False}
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
