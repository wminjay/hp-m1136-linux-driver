"""Build/review the independent SCAN settings query on Pi; no device open."""
import argparse
import base64
import datetime
import hashlib
import os
from pathlib import Path
import secrets

from tools.print_pi_first_page_prepare import ROOT,exchange,save

MODEL_TEST_COUNT=10
SOURCES=('driver_reimplementation/native/scanner_usb_linux.c','driver_reimplementation/native/scanner_usb_linux.h',
         'test_scanner_usb_linux.c','tools/scan_settings_probe.c')
EXTRA_SOURCES=('driver_reimplementation/__init__.py','driver_reimplementation/loader.py',
    'driver_reimplementation/scanner_settings.py','driver_reimplementation/scanner_wire.py',
    'driver_reimplementation/scanner_transport.py','driver_reimplementation/scanner_session.py',
    'driver_reimplementation/scanner_completion.py','driver_reimplementation/scanner_linux.py',
    'driver_reimplementation/scanner_bridge.py','driver_reimplementation/scanner_capture.py',
    'driver_reimplementation/scanner_capture_files.py','driver_reimplementation/scanner_capture_profile.py',
    'driver_reimplementation/scanner_capture_run.py','driver_reimplementation/scanner_configure.py',
    'driver_reimplementation/scanner_rows.py','driver_reimplementation/scanner_transport_simulation.py',
    'test_scanner_capture.py','test_scanner_linux.py')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build-only',action='store_true',help='build native evidence while the canonical usblp print interface can remain bound')
    args=parser.parse_args()
    os.umask(0o077)
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=ROOT/'analysis/reimplementation/scan-usb/pi-build'/stamp;work.mkdir(mode=0o700,parents=True,exist_ok=False)
    files={Path(name).name:(ROOT/name).read_bytes() for name in SOURCES}
    files.update({name:(ROOT/name).read_bytes() for name in EXTRA_SOURCES})
    for name in SOURCES+EXTRA_SOURCES:
        target=work/'source'/name;target.parent.mkdir(mode=0o700,parents=True,exist_ok=True);target.write_bytes((ROOT/name).read_bytes())
    save(work,'source-pins.json',{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in SOURCES+EXTRA_SOURCES})
    program=('FILES='+repr({n:base64.b64encode(d).decode() for n,d in files.items()})+'\nRUN_NAME='+repr('scan-settings-'+stamp)+
             '\nBUILD_ONLY='+repr(args.build_only)+'\nMODEL_TEST_COUNT='+str(MODEL_TEST_COUNT)+'\n').encode()
    program+=(ROOT/'tools/scan_settings_prepare_remote.py').read_bytes()
    return 0 if exchange(work,program,scope='uid1000 build and run link-time fake tests; real SCAN binary compile/static check only; no root/device/services')==0 else 1


if __name__=='__main__':raise SystemExit(main())
