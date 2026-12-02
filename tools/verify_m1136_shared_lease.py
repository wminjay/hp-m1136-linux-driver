#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise extracted M1136 USB admission paths on private files, without USB."""
import argparse
import fcntl
import grp
import os
from pathlib import Path
import pwd
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch


class AdmissionBoundary(Exception):
    """The empty-lease control reached the deliberately blocked next stage."""


def require(condition, message):
    if not condition:
        raise ValueError(message)


def require_isolation():
    try:
        Path('/sys/bus/usb/devices/1-1.3/devnum').stat()
    except (FileNotFoundError, PermissionError):
        cache_hidden = True
    else:
        cache_hidden = False
    require(sys.platform == 'linux' and not Path('/dev/bus/usb').exists() and cache_hidden and
            (os.geteuid() != 0 or os.readlink('/proc/self/ns/net') != os.readlink('/proc/1/ns/net')),
            'Run in a private network/device namespace with USB sysfs inaccessible')


def reject_hardware(event, args):
    if event == 'ctypes.dlopen' and args[0] is not None:
        raise RuntimeError('Native library load forbidden in admission replay')
    if event in ('subprocess.Popen', 'os.system', 'os.fork', 'os.posix_spawn'):
        raise RuntimeError('Child processes forbidden in admission replay')
    if event == 'open' and isinstance(args[0], (bytes, str)):
        path = os.fsdecode(args[0])
        if path.startswith(('/dev/bus/usb/', '/sys/bus/usb/', '/var/lib/m1136-independent')):
            raise RuntimeError('Production USB or state open forbidden in admission replay')


def child(runtime, root, job, channel):
    sys.path.insert(0, str(runtime))
    sys.addaudithook(reject_hardware)
    from driver_reimplementation import print_cups_usb, scanner_capture, scanner_settings, usb_lease
    from tools import management_once, scan_capture_once, scan_sane_worker

    require(all(Path(module.__file__).is_relative_to(runtime) for module in (
        print_cups_usb, scanner_capture, scanner_settings, usb_lease, management_once, scan_capture_once,
        scan_sane_worker)), 'Expected extracted package modules')
    lease = root / 'lease'
    work = root / channel
    common = ['--library', str(root / 'never-load.so'), '--library-sha256', '0' * 64, '--device-lock', str(lease)]

    def reached(*args):
        with lease.open('r+b') as second:
            try:
                fcntl.flock(second.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise AdmissionBoundary from None
        raise ValueError('Expected the caller to hold the private USB lock')

    try:
        if channel == 'print':
            print_cups_usb.write_once(work, 'M1136Test', '1', job.read_bytes(), reached, lambda: False,
                                      device_lock=lease)
        elif channel == 'management':
            with patch.object(management_once, 'require_paused', side_effect=reached):
                management_once.main(['--address', '5', '--output', str(work / 'output'),
                                      '--media-details', '--execute', *common])
        else:
            # Queue dispatch reached the worker. Substitute only the site
            # configuration and cached identity unavailable without real USB.
            words = (24, 6, 6, 600, 1, 1, 1, 1, 0, 0, 8, 0, 0, 0, 0, 2, 0, 0, 1100, 850, 0, 0, 1500, 850, 1)
            rect = scanner_settings.ScanRect(0, 0, 100, 100)
            template = scanner_capture.gray150_settings(scanner_settings.ScanJobSettings(words), rect).to_wire()
            with patch.object(scan_sane_worker, 'STATE', work), \
                    patch.object(scan_sane_worker, 'MAINTENANCE_UID', os.geteuid()), \
                    patch.object(scan_sane_worker, 'configured_pin', return_value='0' * 64), \
                    patch.object(scan_sane_worker, 'read_template', return_value=template), \
                    patch.object(scan_sane_worker, 'device_address', return_value=5), \
                    patch.object(scan_capture_once, 'require_paused', side_effect=reached):
                status = scan_sane_worker.main(['Gray8', '150', '0', '0', '100', '100', *common])
            require(status == scan_sane_worker.BUSY, f'Expected SANE worker busy; got {status}')
            print('busy-status')
            return
    except AdmissionBoundary:
        print('next-stage')
    except usb_lease.UsbBusy:
        print('flock-busy')
    except usb_lease.UsbUnavailable:
        print('pending-marker')
    else:
        raise ValueError('Unexpected admission result')


def parent(runtime, job):
    require(os.geteuid() == 0, 'Root required to provision a private root-owned lease')
    audience = {'print': 'lp', 'scan': 'saned', 'management': pwd.getpwuid(1000).pw_name}
    lp_group = grp.getgrnam('lp').gr_gid
    with TemporaryDirectory(prefix='m1136-lease-model-') as scratch:
        root = Path(scratch)
        root.chmod(0o755)
        lease = root / 'lease'
        lease.touch(mode=0o600)
        os.chown(lease, 0, lp_group)
        lease.chmod(0o660)
        for channel, name in audience.items():
            account = pwd.getpwnam(name)
            work = root / channel
            work.mkdir(mode=0o700)
            os.chown(work, account.pw_uid, account.pw_gid)

        with lease.open('r+b', buffering=0) as holder:
            for label, marker, locked in [('empty-control', b'', False), ('active-holder', b'', True), *[
                    (phase, phase.encode() + b'\n', False)
                    for phase in ('print', 'scan', 'scan-query', 'scan-settings', 'management')]]:
                holder.seek(0)
                holder.write(marker)
                holder.truncate()
                holder_stat = os.fstat(holder.fileno())
                if locked:
                    fcntl.flock(holder.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                try:
                    answers = []
                    for channel, name in audience.items():
                        account = pwd.getpwnam(name)
                        call = subprocess.run((sys.executable, '-I', '-B', str(Path(__file__).resolve()), str(runtime),
                                               str(job), '--child', channel, '--test-root', str(root)),
                                              user=account.pw_uid, group=account.pw_gid, extra_groups=[lp_group],
                                              capture_output=True, timeout=20)
                        expected = ('next-stage' if label == 'empty-control' else 'busy-status' if channel == 'scan'
                                    else 'flock-busy' if locked else 'pending-marker')
                        require(call.returncode == 0 and call.stdout == expected.encode() + b'\n' and not call.stderr,
                                f'{channel}/{label}: expected {expected}, got {call.stdout!r} {call.stderr!r}')
                        answers.append(f'{channel}={expected}')
                    current = lease.stat()
                    require((holder_stat.st_dev, holder_stat.st_ino, holder_stat.st_size, holder_stat.st_mtime_ns,
                             holder_stat.st_ctime_ns) == (current.st_dev, current.st_ino, current.st_size,
                                                          current.st_mtime_ns, current.st_ctime_ns) and
                            os.pread(holder.fileno(), len(marker) + 1, 0) == marker,
                            f'{label}: the private lease changed')
                    require(not list((root / 'scan').iterdir()) and not list((root / 'management').iterdir()) and
                            {p.name for p in (root / 'print').iterdir()} <= {'device.lock'}, 'Unexpected durable output')
                    print(f'{label}: ' + ', '.join(answers), flush=True)
                finally:
                    if locked:
                        fcntl.flock(holder.fileno(), fcntl.LOCK_UN)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runtime', type=Path, help='extracted package usr/lib/m1136-independent directory')
    parser.add_argument('job', type=Path, help='known valid synthetic single-page ZJS')
    parser.add_argument('--child', choices=('print', 'scan', 'management'), help=argparse.SUPPRESS)
    parser.add_argument('--test-root', type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    require_isolation()
    runtime, job = (path.resolve(strict=True) for path in (args.runtime, args.job))
    require(runtime != Path('/usr/lib/m1136-independent'), 'Use only an extracted package runtime')
    if args.child:
        require(args.test_root is not None and args.test_root.parent == Path('/tmp') and
                args.test_root.name.startswith('m1136-lease-model-'), 'Private fixture root required')
        child(runtime, args.test_root, job, args.child)
    else:
        parent(runtime, job)


if __name__ == '__main__':
    main()
