"""Run the native WIA policy/bridge against synthetic WIA services on Pi."""
import ast
import base64
import datetime
import hashlib
import os
import secrets
from tools.print_pi_first_page_prepare import ROOT, exchange, save

FILES=tuple('driver_reimplementation/native/'+name for name in ('wia_properties.h','wia_properties.c','wia_services_win32.h','wia_services_win32.c'))+('test_wia_properties.c',)


def main():
    os.umask(0o077)
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=ROOT/'analysis/reimplementation/wia-properties/pi-validation'/stamp;work.mkdir(mode=0o700,parents=True,exist_ok=False)
    files={name:(ROOT/name).read_bytes() for name in FILES};pins={name:hashlib.sha256(data).hexdigest() for name,data in files.items()}
    for name,data in files.items():
        target=work/'sources'/name;target.parent.mkdir(mode=0o700,parents=True,exist_ok=True);target.write_bytes(data)
    save(work,'source-pins.json',pins)
    program=('FILES='+repr({name:base64.b64encode(data).decode() for name,data in files.items()})+'\nPINS='+repr(pins)+'\nRUN_NAME='+repr('wia-properties-'+stamp)+'\n').encode()
    program+=(ROOT/'tools/wia_properties_pi_validate_remote.py').read_bytes();ast.parse(program.decode('ascii'),feature_version=(3,11))
    return 0 if exchange(work,program,scope='uid1000 ARMv6 C compile and 13 WIA property groups/198 synthetic requests only; no Windows/vendor DLL, root, USB, service changes, registration or image capture')==0 else 1


if __name__=='__main__':raise SystemExit(main())
