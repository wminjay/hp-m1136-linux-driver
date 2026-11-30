#!/usr/bin/python3
"""Observe the fixed printer's cached USB state without sending a request."""
import argparse
import json
from pathlib import Path
import time


PORT = Path('/sys/bus/usb/devices/1-1.3')
FIVE_HOURS_MS = 5 * 60 * 60 * 1000


def sample():
    def field(name):
        return (PORT / name).read_text(encoding='ascii').strip()

    boot_id = Path('/proc/sys/kernel/random/boot_id').read_text(encoding='ascii').strip()
    inode = PORT.stat().st_ino
    identity = tuple(field(key) for key in ('idVendor', 'idProduct', 'serial', 'busnum', 'devpath'))
    if identity != ('03f0', '042a', '000000000QHDAGR6PR1a', '1', '1.3'):
        raise ValueError('Unexpected printer identity at the fixed USB port')
    address = int(field('devnum'))
    connected_ms = int(field('power/connected_duration'))
    boot_ms = time.clock_gettime_ns(time.CLOCK_BOOTTIME) // 1_000_000
    urb_count = int(field('urbnum'))
    if inode != PORT.stat().st_ino or address != int(field('devnum')):
        raise ValueError('Printer changed during the cached USB observation')
    if not 1 <= address <= 127 or connected_ms < 0 or urb_count < 0:
        raise ValueError('Unexpected cached USB counter or address')
    return dict(boot_id=boot_id, boot_ms=boot_ms, connected_ms=connected_ms,
                port_inode=inode, usb_address=address, urb_count=urb_count)


def uninterrupted_delta(before, after):
    if any(before[key] != after[key] for key in ('boot_id', 'port_inode', 'usb_address')):
        raise ValueError('Pi boot or printer enumeration changed')
    elapsed = after['boot_ms'] - before['boot_ms']
    connected = after['connected_ms'] - before['connected_ms']
    if min(elapsed, connected) < 0 or abs(connected - elapsed) > 1000:
        raise ValueError('USB connection duration did not track the host clock')
    if after['urb_count'] != before['urb_count']:
        raise ValueError('The printer USB counter changed during the observation')
    return min(elapsed, connected)


def compare(before, after, *, live=None):
    idle = uninterrupted_delta(before, after)
    if idle < FIVE_HOURS_MS:
        raise ValueError('The observed interval is shorter than five hours')
    result = dict(observed_idle_ms=idle, urb_count=after['urb_count'], usb_address=after['usb_address'])
    if live is not None:
        result['unchanged_since_after_ms'] = uninterrupted_delta(after, live)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compare', type=Path, nargs=2, metavar=('BEFORE', 'AFTER'))
    parser.add_argument('--check-current', action='store_true', help='also confirm no USB use after the saved sample')
    args = parser.parse_args()
    if args.check_current and not args.compare:
        parser.error('--check-current requires --compare')
    try:
        if args.compare:
            before, after = (json.loads(path.read_bytes()) for path in args.compare)
            result = compare(before, after, live=sample() if args.check_current else None)
        else:
            result = sample()
    except (KeyError, OSError, ValueError) as exc:
        parser.exit(1, f'{exc}\n')
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
