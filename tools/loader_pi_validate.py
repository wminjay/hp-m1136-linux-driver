"""Compile/run only synthetic loader callbacks on the authorized ARMv6 Pi."""
import ast
import base64
import datetime
import hashlib
import json
import os
import secrets
from tools.print_pi_first_page_prepare import ROOT,exchange,save
from tools.generate_loader_native import generate

FILES=('driver_reimplementation/native/loader_core.h','driver_reimplementation/native/loader_core.c',
       'driver_reimplementation/native/loader_tables.inc','test_loader_core.c')


def main():
    os.umask(0o077)
    if (ROOT/FILES[2]).read_bytes()!=generate():raise ValueError('Stale reviewed native tables')
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=ROOT/'analysis/reimplementation/loader-native/pi-validation'/stamp;work.mkdir(mode=0o700,parents=True,exist_ok=False)
    files={name:(ROOT/name).read_bytes() for name in FILES};pins={name:hashlib.sha256(data).hexdigest() for name,data in files.items()}
    for name,data in files.items():
        target=work/'sources'/name;target.parent.mkdir(mode=0o700,parents=True,exist_ok=True);target.write_bytes(data)
    save(work,'source-pins.json',pins)
    program=('FILES='+repr({n:base64.b64encode(d).decode() for n,d in files.items()})+'\nPINS='+repr(pins)+
        '\nRUN_NAME='+repr('loader-native-'+stamp)+'\n').encode()+(ROOT/'tools/loader_pi_validate_remote.py').read_bytes()
    ast.parse(program.decode('ascii'),feature_version=(3,11))
    return 0 if exchange(work,program,scope='ordinary uid1000 ARMv6 C core compile and 358 synthetic callback cases; no Windows/vendor DLL, root, libusb/device, service or registry operation')==0 else 1


if __name__=='__main__':raise SystemExit(main())
