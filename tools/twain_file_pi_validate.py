"""Validate file and native DIB transfers on Pi using synthetic pixels and Win32 APIs."""
import ast
import base64
import datetime
import hashlib
import os
import secrets
from tools.print_pi_first_page_prepare import ROOT, exchange, save
from tools.twain_settings_pi_validate import FILES as PREVIOUS_FILES

FILES = PREVIOUS_FILES+('test_twain_file.c',)


def main():
    os.umask(0o077)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work = ROOT/'analysis/reimplementation/twain-file/pi-validation'/stamp
    work.mkdir(mode=0o700, parents=True, exist_ok=False)
    files = {name: (ROOT/name).read_bytes() for name in FILES}
    pins = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    for name, data in files.items():
        target = work/'sources'/name
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        target.write_bytes(data)
    save(work, 'source-pins.json', pins)
    program = ('FILES='+repr({name: base64.b64encode(data).decode() for name, data in files.items()})+
               '\nPINS='+repr(pins)+'\nRUN_NAME='+repr('twain-file-'+stamp)+'\n').encode()
    program += (ROOT/'tools/twain_file_pi_validate_remote.py').read_bytes()
    ast.parse(program.decode('ascii'), feature_version=(3, 11))
    scope = 'uid1000 ARMv6 C compile; 12 native DIB, 12 settings, 12 legacy groups, 15 file scenarios and 14 bound synthetic scenarios; no root, USB, services, Windows PE or image capture'
    return 0 if exchange(work, program, scope=scope) == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
