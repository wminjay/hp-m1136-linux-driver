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


if sys.argv[1] == 'Gray8':
    if Path('worker.lineart').exists():
        if sys.argv[1:] != ['Gray8', '600', '0', '0', '200', '100']:
            raise SystemExit(5)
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

sys.stdout.buffer.write(struct.pack('>4sIII', b'M113', 2, 2, 3) + b'0123456789ab')
