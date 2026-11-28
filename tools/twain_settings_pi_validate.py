"""Run TWAIN settings/legacy/bound synthetic fixtures on the authorized Pi."""
import ast
import base64
import datetime
import hashlib
import os
import secrets
from tools.print_pi_first_page_prepare import ROOT, exchange, save
from tools.capture_pi_validate import NATIVE

FILES = tuple('driver_reimplementation/native/'+name for name in NATIVE)+(
    'test_twain_scan_settings.c', 'test_twain_native.c', 'test_twain_core.c', 'test_capture_win32.c')


def main():
    os.umask(0o077)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work = ROOT/'analysis/reimplementation/twain-settings/pi-validation'/stamp
    work.mkdir(mode=0o700, parents=True, exist_ok=False)
    files = {name: (ROOT/name).read_bytes() for name in FILES}
    pins = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    for name, data in files.items():
        target = work/'sources'/name
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        target.write_bytes(data)
    save(work, 'source-pins.json', pins)
    program = ('FILES='+repr({name: base64.b64encode(data).decode() for name, data in files.items()})+
               '\nPINS='+repr(pins)+'\nRUN_NAME='+repr('twain-settings-'+stamp)+'\n').encode()
    program += (ROOT/'tools/twain_settings_pi_validate_remote.py').read_bytes()
    ast.parse(program.decode('ascii'), feature_version=(3, 11))
    scope = 'uid1000 ARMv6 C compile and synthetic settings/legacy/bound tests only; no root, device, service, vendor DLL, Windows PE or image capture'
    return 0 if exchange(work, program, scope=scope) == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
