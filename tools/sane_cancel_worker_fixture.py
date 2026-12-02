#!/usr/bin/python3
"""Synthetic SANE worker for test_sane_m1136_cancel.c."""
from pathlib import Path
import signal
import struct
import sys
import time


def cancelled(_signum, _frame):
    Path('worker.term').touch()
    raise SystemExit(2 if Path('worker.fail').exists() else 130)


if Path('worker.brightness').exists():
    if sys.argv[1:] == ['Gray8', '150', '0', '0', '1169', '826']:
        pixels = bytes((0, 1, 63, 64, 126, 127, 128, 191, 192, 254, 255))
        width, components = 11, 1
    elif sys.argv[1:] == ['RGB8', '150', '0', '0', '1169', '826']:
        pixels = bytes((0, 1, 125, 126, 127, 128, 129, 190, 254, 255, 50, 200))
        width, components = 4, 3
    else:
        raise SystemExit(5)
    sys.stdout.buffer.write(struct.pack('>4sIII', b'M113', width, 1, components) + pixels)
    raise SystemExit(0)

if Path('worker.preview').exists():
    if sys.argv[1:] not in (
        ['RGB8', '150', '0', '0', '1169', '826'],
        ['RGB8', '75', '100', '50', '300', '150'],
        ['RGB8', '600', '100', '50', '300', '150'],
    ):
        raise SystemExit(5)
    sys.stdout.buffer.write(struct.pack('>4sIII', b'M113', 2, 2, 3) + b'0123456789ab')
    raise SystemExit(0)

if Path('worker.full-lineart').exists():
    if sys.argv[1:] != ['Gray8', '600', '0', '0', '1169', '850', '--profile', 'full-platen-600-gray-v1']:
        raise SystemExit(5)
    width, height = 5001, 6900
    sys.stdout.buffer.write(struct.pack('>4sIII', b'M113', width, height, 1))
    row = bytes(width)
    for _ in range(height):
        sys.stdout.buffer.write(row)
    raise SystemExit(0)

if sys.argv[1] == 'Gray8':
    if Path('worker.lineart').exists():
        if sys.argv[1:] != ['Gray8', '600', '0', '0', '200', '100']:
            raise SystemExit(5)
        if Path('worker.wide').exists():
            width, height = 32771, 3
            sys.stdout.buffer.write(struct.pack('>4sIII', b'M113', width, height, 1))
            for y in range(height):
                sys.stdout.buffer.write(bytes((x + 13 * y) % 256 for x in range(width)))
            raise SystemExit(0)
        row = bytes((0, 63, 64, 127, 128, 191, 192, 254, 255, 20, 200))
        sys.stdout.buffer.write(struct.pack('>4sIII', b'M113', 11, 2, 1) + row + row[::-1])
        raise SystemExit(0)
    if signal.getsignal(signal.SIGTERM) == signal.SIG_DFL:
        Path('worker.default').touch()
    signal.signal(signal.SIGTERM, cancelled)
    Path('worker.ready').touch()
    time.sleep(15)
    raise SystemExit(2)

if sys.argv[2] == '600':
    if sys.argv[1:] != ['RGB8', '600', '0', '0', '200', '100']:
        raise SystemExit(5)
    Path('worker.600').touch()

if Path('worker.cancel-delivery').exists():
    sys.stdout.buffer.write(struct.pack('>4sIII', b'M113', 2, 2, 3) + b'012')
    raise SystemExit(130)

if Path('worker.large').exists():
    width, height = 4093, 2277
    sys.stdout.buffer.write(struct.pack('>4sIII', b'M113', width, height, 3))
    block = bytes(range(256)) * 256
    total = width * height * 3
    for offset in range(0, total, len(block)):
        sys.stdout.buffer.write(block[:total - offset])
else:
    sys.stdout.buffer.write(struct.pack('>4sIII', b'M113', 2, 2, 3) + b'0123456789ab')
if Path('worker.trailing').exists():
    sys.stdout.buffer.write(b'X')
if Path('worker.after-output-failure').exists():
    raise SystemExit(2)
