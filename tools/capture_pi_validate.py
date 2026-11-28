"""Run the native acquisition and bound DS fixtures with synthetic APIs on Pi."""
import ast
import base64
import datetime
import hashlib
import os
import secrets
from tools.print_pi_first_page_prepare import ROOT, exchange, save

NATIVE = ('scanner_acquire.h', 'scanner_acquire.c', 'scanner_capture_win32.h', 'scanner_capture_win32.c',
          'scanner_usb_win32.h', 'scanner_usb_win32.c', 'scanner_win32_api.h',
          'twain_core.h', 'twain_core.c', 'twain_scan_settings.h', 'twain_scan_settings.c', 'twain_dib.h', 'twain_dib.c', 'twain_file.h', 'twain_file.c', 'twain_bmp.h', 'twain_bmp.c', 'twain_file_win32.h', 'twain_file_win32.c', 'twain_capture_win32.c')
FILES = tuple('driver_reimplementation/native/'+name for name in NATIVE)+('test_scanner_acquire.c', 'test_capture_win32.c')


def main():
    os.umask(0o077)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work = ROOT/'analysis/reimplementation/scan-acquire/pi-validation'/stamp
    work.mkdir(mode=0o700, parents=True, exist_ok=False)
    files = {name: (ROOT/name).read_bytes() for name in FILES}
    pins = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    for name, data in files.items():
        target = work/'sources'/name
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        target.write_bytes(data)
    save(work, 'source-pins.json', pins)
    program = ('FILES='+repr({name: base64.b64encode(data).decode() for name, data in files.items()})+
               '\nPINS='+repr(pins)+'\nRUN_NAME='+repr('capture-core-'+stamp)+'\n').encode()
    program += (ROOT/'tools/capture_pi_validate_remote.py').read_bytes()
    ast.parse(program.decode('ascii'), feature_version=(3, 11))
    scope = 'uid1000 ARMv6 C compile, 12 native acquisition groups and six bound DS scenarios using synthetic Win32 APIs; no root, USB, services, vendor DLL, Windows PE or image capture'
    return 0 if exchange(work, program, scope=scope) == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
