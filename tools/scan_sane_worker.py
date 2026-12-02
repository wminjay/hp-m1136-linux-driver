# SPDX-License-Identifier: GPL-2.0-or-later
"""Serve one local SANE acquisition through the coordinated Pi capture entry point."""
import argparse
import hashlib
import os
from pathlib import Path
import pwd
import re
from secrets import token_hex
import stat
import struct
import sys

from driver_reimplementation.print_cups_usb import device_address
from driver_reimplementation.scanner_capture import PROFILES, RESOLUTIONS
from driver_reimplementation.scanner_capture_run import plan
from driver_reimplementation.scanner_settings import ScanRect
from driver_reimplementation import scanner_capture_profile as full_platen
from driver_reimplementation.usb_lease import UsbUnavailable
from tools.scan_capture_once import (CANCELLED, ScanWindowBusy, capture_cancellation, execute_capture, read_template,
                                     require_legacy_idle, require_paused, require_pi_account, require_scanner_identity)

CONFIG = Path('/etc/m1136-independent')
STATE = Path('/var/lib/m1136-independent/sane')
SERVICE_STATE = Path('/var/lib/m1136-independent-airsane')
MAINTENANCE_UID = 1000
CGROUP_FILE = Path('/proc/self/cgroup')
SERVICE_CGROUP = '0::/system.slice/m1136-airsaned.service'
IO_ERROR, BUSY, ACCESS, INVALID, CANCEL = 2, 3, 4, 5, 130
PIXEL_BLOCK_BYTES = 64 * 1024


def require_scan_service():
    try:
        account = pwd.getpwnam('saned')
    except KeyError as exc:
        raise PermissionError('SANE service account is not installed') from exc
    require_pi_account(account.pw_uid)
    if os.getgid() != account.pw_gid or os.getegid() != account.pw_gid:
        raise PermissionError('SANE service group required')
    if SERVICE_CGROUP not in CGROUP_FILE.read_text(encoding='ascii').splitlines():
        raise PermissionError('Dedicated M1136 AirSane system service required')


def admit_service(address):
    require_scan_service()
    require_legacy_idle()
    require_scanner_identity(address)


def configured_pin(directory):
    fd = os.open(directory / 'sane-template.sha256', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise PermissionError('Administrator-owned scan template pin required')
        digest = os.read(fd, 67)
        if not re.fullmatch(rb'[0-9a-f]{64}\n?', digest):
            raise PermissionError('Invalid scan template pin')
        return digest.strip().decode('ascii')
    finally:
        os.close(fd)


class DeliveryCancelled(Exception):
    """A canceled delivery of an already closed capture."""


def send_pixels(path, receipt, mode, stream, *, profile=None, stopped=lambda: False):
    def check_cancel():
        if stopped():
            raise DeliveryCancelled

    check_cancel()
    extension, components, magic = ('ppm', 3, 'P6') if mode == 'RGB8' else ('pgm', 1, 'P5')
    width, height = receipt['width'], receipt['height']
    if type(width) is not int or type(height) is not int or not 1 <= width <= 65536 or height < 1:
        raise OSError('Invalid captured image geometry')
    prefix = f'{magic}\n{width} {height}\n255\n'.encode('ascii')
    if profile is None:
        allowed = height <= 10000 and width * height <= 9*1024*1024
    else:
        plan=receipt['plan']
        allowed = profile == plan.get('profile')
        roi_1200 = full_platen.reviewed_1200(
            full_platen.ACQUISITIONS_1200, profile, mode, plan['resolution_dpi'], plan['rect'])
        if roi_1200:
            allowed = allowed and roi_1200.geometry_ok(width, height)
        else:
            allowed = allowed and full_platen.selected(
                profile, mode, plan['resolution_dpi'], plan['rect']) and full_platen.geometry_ok(width,height)
    if not allowed:
        raise OSError('Captured image exceeds the worker limit')
    pixel_bytes = width * height * components
    offsets = range(0, pixel_bytes, PIXEL_BLOCK_BYTES)
    digest = hashlib.sha256(prefix)
    checkpoints = []
    with (path / f'image.{extension}').open('rb') as image:
        if image.read(len(prefix)) != prefix:
            raise OSError('Captured image differs from its receipt')
        for offset in offsets:
            check_cancel()
            length = min(PIXEL_BLOCK_BYTES, pixel_bytes - offset)
            block = image.read(length)
            if len(block) != length:
                raise OSError('Captured image differs from its receipt')
            digest.update(block)
            checkpoints.append(digest.digest())
        if image.read(1) or digest.hexdigest() != receipt[f'{extension}_sha256']:
            raise OSError('Captured image differs from its receipt')

        # Verify all input before the header, then transmit only blocks that
        # still match that verification. The SANE backend checks worker exit
        # before publishing any image.
        image.seek(len(prefix))
        digest = hashlib.sha256(prefix)
        check_cancel()
        stream.write(struct.pack('>4sIII', b'M113', width, height, components))
        for offset, verified in zip(offsets, checkpoints):
            check_cancel()
            length = min(PIXEL_BLOCK_BYTES, pixel_bytes - offset)
            block = image.read(length)
            digest.update(block)
            if len(block) != length or digest.digest() != verified:
                raise OSError('Captured image changed during delivery')
            stream.write(block)
        if image.read(1):
            raise OSError('Captured image changed during delivery')
    check_cancel()
    stream.flush()
    check_cancel()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=tuple(PROFILES))
    parser.add_argument('dpi', type=int, choices=(*RESOLUTIONS, 1200))
    parser.add_argument('roi', type=int, nargs=4)
    parser.add_argument('--profile', choices=(*full_platen.MODES, full_platen.SERVICE_1200))
    parser.add_argument('--library', type=Path, required=True)
    parser.add_argument('--library-sha256', required=True)
    parser.add_argument('--device-lock', type=Path, required=True)
    args = parser.parse_args(argv)
    live_1200 = args.profile == full_platen.SERVICE_1200
    try:
        data = read_template(CONFIG / 'sane-template.bin', configured_pin(CONFIG))
        rect = ScanRect(*args.roi)
        if live_1200:
            from tools import scan_sane_1200
            scan_sane_1200.reviewed_plan(data, rect, args.mode, args.dpi)
        else:
            plan(data, rect, mode=args.mode, dpi=args.dpi, profile=args.profile)
    except (FileNotFoundError, PermissionError):
        return ACCESS
    except ValueError:
        return INVALID
    except OSError:
        return IO_ERROR
    try:
        service = os.geteuid() != MAINTENANCE_UID
        if service:
            require_scan_service()
        state = SERVICE_STATE if service else STATE
        info = state.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700):
            return ACCESS
        address = device_address()
        output = state / f'capture-{token_hex(16)}'
        if live_1200:
            receipt = scan_sane_1200.execute(output, data, rect, address, args.library, args.library_sha256,
                                             args.device_lock, admit=admit_service if service else require_paused)
            pixels, profile = output / 'capture', full_platen.CAPTURE_1200
        else:
            receipt = execute_capture(output, data, rect, address, args.library, args.library_sha256, args.device_lock,
                                      mode=args.mode, dpi=args.dpi, admit=admit_service if service else None,
                                      profile=args.profile)
            pixels, profile = output, args.profile
        if receipt['result'] in CANCELLED:
            return CANCEL
        if receipt['result'] != 'scan-complete-and-closed':
            return IO_ERROR
        # Only a confirmed closed capture reaches delivery. Cancellation here
        # must not mask an uncertain USB result during acquisition.
        with capture_cancellation() as stopped:
            send_pixels(pixels, receipt, args.mode, sys.stdout.buffer, profile=profile, stopped=stopped)
        return 0
    except DeliveryCancelled:
        return CANCEL
    except (FileNotFoundError, PermissionError):
        return ACCESS
    except (UsbUnavailable, ScanWindowBusy):
        return BUSY
    except (OSError, RuntimeError, ValueError):
        return IO_ERROR


if __name__ == '__main__':
    raise SystemExit(main())
