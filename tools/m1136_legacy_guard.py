# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the selected startup mode and USB lease before service activation."""
import argparse
import json
from pathlib import Path
import stat

from driver_reimplementation.usb_lease import usb_lease
from tools import m1136_boot_mode as mode


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('lease', type=Path)
    parser.add_argument('--independent', action='store_true')
    args = parser.parse_args(argv)
    try:
        receipt = args.lease.parent / 'cutover' / mode.BOOT
        enabled = mode.exists(receipt)
        boot_link = mode.boot_links()[-1][0]
        if args.independent:
            if not enabled:
                if mode.exists(boot_link):
                    raise ValueError('Independent startup link has no cutover receipt')
                # Temporary cutover already holds the device lease.
                return 0
            mode.require_root_directory(receipt.parent)
            info = receipt.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or stat.S_IMODE(info.st_mode) != 0o600:
                raise ValueError('Invalid independent startup receipt')
            if mode.exists(receipt.with_name(mode.RESTORING)):
                raise ValueError('Conflicting startup and restoration receipts')
            with receipt.open('rb') as stream:
                raw = stream.read(65537)
            if len(raw) > 65536:
                raise ValueError('Independent startup receipt exceeds its size limit')
            record = json.loads(raw)
            if not isinstance(record, dict):
                raise ValueError('Invalid independent startup receipt')
            mode.check_links(complete=True, override=record.get('airsane_override'))
        elif enabled or mode.exists(boot_link):
            raise ValueError('Independent service boot mode blocks legacy activation')
        with usb_lease(args.lease):
            return 0
    except (OSError, ValueError) as error:
        parser.exit(1, f'{error}\n')
