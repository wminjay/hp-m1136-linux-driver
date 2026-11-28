"""Validate native transport with synthetic Windows APIs on the authorized Pi."""
import ast
import base64
import datetime
import hashlib
import os
import secrets
from tools.print_pi_first_page_prepare import ROOT, exchange, save

FILES = ('driver_reimplementation/native/scanner_usb_win32.h',
         'driver_reimplementation/native/scanner_usb_win32.c',
         'driver_reimplementation/native/scanner_win32_api.h', 'test_scanner_win32.c')


def main():
    os.umask(0o077)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work = ROOT/'analysis/reimplementation/scan-win32/pi-validation'/stamp
    work.mkdir(mode=0o700, parents=True, exist_ok=False)
    files = {name: (ROOT/name).read_bytes() for name in FILES}
    pins = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    for name, data in files.items():
        target = work/'sources'/name
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        target.write_bytes(data)
    save(work, 'source-pins.json', pins)
    program = ('FILES='+repr({name: base64.b64encode(data).decode() for name, data in files.items()})+
               '\nPINS='+repr(pins)+'\nRUN_NAME='+repr('scan-win32-'+stamp)+'\n').encode()
    program += (ROOT/'tools/scan_win32_pi_validate_remote.py').read_bytes()
    ast.parse(program.decode('ascii'), feature_version=(3, 11))
    scope = 'uid1000 ARMv6 native C compile and 16 synthetic Win32 API groups; no Windows PE, vendor DLL, root, USB, service or registry operations'
    return 0 if exchange(work, program, scope=scope) == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
