"""Build/review the independent SCAN settings query on Pi; no device open."""
import base64
import datetime
import hashlib
import os
from pathlib import Path
import secrets

from tools.print_pi_first_page_prepare import ROOT,exchange,save

SOURCES=('driver_reimplementation/native/scanner_usb_linux.c','driver_reimplementation/native/scanner_usb_linux.h',
         'test_scanner_usb_linux.c','tools/scan_settings_probe.c')
EXTRA_SOURCES=('driver_reimplementation/__init__.py','driver_reimplementation/loader.py',
    'driver_reimplementation/scanner_settings.py','driver_reimplementation/scanner_wire.py',
    'driver_reimplementation/scanner_transport.py','driver_reimplementation/scanner_session.py',
    'driver_reimplementation/scanner_completion.py','driver_reimplementation/scanner_linux.py','test_scanner_linux.py')


def main():
    os.umask(0o077)
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=ROOT/'analysis/reimplementation/scan-usb/pi-build'/stamp;work.mkdir(mode=0o700,parents=True,exist_ok=False)
    files={Path(name).name:(ROOT/name).read_bytes() for name in SOURCES}
    files.update({name:(ROOT/name).read_bytes() for name in EXTRA_SOURCES})
    for name in SOURCES+EXTRA_SOURCES:
        target=work/'source'/name;target.parent.mkdir(mode=0o700,parents=True,exist_ok=True);target.write_bytes((ROOT/name).read_bytes())
    save(work,'source-pins.json',{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in SOURCES+EXTRA_SOURCES})
    program=('FILES='+repr({n:base64.b64encode(d).decode() for n,d in files.items()})+'\nRUN_NAME='+repr('scan-settings-'+stamp)+'\n').encode()
    program+=(ROOT/'tools/scan_settings_prepare_remote.py').read_bytes()
    return 0 if exchange(work,program,scope='uid1000 build and run link-time fake tests; real SCAN binary compile/static check only; no root/device/services')==0 else 1


if __name__=='__main__':raise SystemExit(main())
