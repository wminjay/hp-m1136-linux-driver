# SPDX-License-Identifier: GPL-2.0-or-later
"""Run the real CUPS backend in the isolated lab without a USB implementation."""
from pathlib import Path
from types import SimpleNamespace
import os
import sys

from driver_reimplementation import print_cups_usb as backend


ROOT = Path('/tmp/m1136-layout')


def main():
    assert ROOT.joinpath('isolated-fake-usb').is_file()
    args = sys.argv[1:]
    backend.device_address = lambda: 1
    sys.argv[1:] = [
        '--cups-socket', str(ROOT / 'cups.sock'),
        '--render-token', str(ROOT / 'render-token'),
        '--device-lock', str(ROOT / 'lease/device.lock'),
        '--state', str(ROOT / 'backend-state'),
        '--library', str(ROOT / 'absent-fake-device.so'),
        '--sha256', '0' * 64,
        *args,
    ]
    if not args:
        return backend.main()
    job = args[0]
    assert job.isascii() and job.isdecimal()
    capture = ROOT / 'capture'
    events = capture / f'{job}.usb-events'
    payload = capture / f'{job}.usb-zjs'
    handle = object()

    def event(message):
        with events.open('a', encoding='ascii') as log:
            log.write(message + '\n')

    boundary = object()

    def library(path, pin):
        assert (path, pin) == (ROOT / 'absent-fake-device.so', '0' * 64)
        return boundary

    class Device:
        possibly_inflight = False

        def __init__(self, api, address, interface, *, cups_print):
            assert api is boundary and (address, interface, cups_print) == (1, 0, True)
            event('open')

        def claim(self, timeout):
            assert timeout == 5000
            assert (ROOT / 'lease/device.lock').read_bytes() == b'print\n'
            event('claim')
            return SimpleNamespace(acquired=True, settled=True, error=0, handle=handle)

        def write(self, actual, data, timeout):
            assert actual is handle and timeout == 10000
            assert (ROOT / 'lease/device.lock').read_bytes() == b'print\n'
            with payload.open('ab') as output:
                output.write(data)
            event(f'write {len(data)}')
            return SimpleNamespace(settled=True, error=0, count=len(data))

        def close(self, actual, timeout):
            assert actual is handle and timeout == 5000
            event('close')
            return SimpleNamespace(released=True, settled=True, error=0)

    backend.DeviceLibrary = library
    backend.DeviceBackend = Device
    event(f'backend euid={os.geteuid()} argv={len(args)} type={os.getenv("CONTENT_TYPE", "")}')
    result = backend.main()
    event(f'return {result}')
    return result


if __name__ == '__main__':
    raise SystemExit(main())
