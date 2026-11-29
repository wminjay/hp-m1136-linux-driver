# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the shared USB lease before systemd activates a legacy service."""
import argparse
from pathlib import Path

from driver_reimplementation.usb_lease import usb_lease


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('lease', type=Path)
    args = parser.parse_args(argv)
    try:
        with usb_lease(args.lease):
            return 0
    except (OSError, ValueError) as error:
        parser.exit(1, f'{error}\n')
