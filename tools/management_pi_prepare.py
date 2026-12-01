"""Build and prepare a fresh fixed management query package on Pi."""
import base64
import datetime
import hashlib
import json
import os
import secrets
from tools import management_package as package
from tools import print_first_page_root_client as client
from tools.print_pi_first_page_prepare import ROOT,exchange,save

ROOT_MODULES=('device_protocol','driver_reimplementation.management_protocol','driver_reimplementation.usb_lease','tools.scan_capture_package',
              'tools.management_package','tools.management_verify','tools.management_root')
MODEL_MODULES=('test_device_linux','test_management_run','test_management_protocol','test_management_evidence_replay',
               'test_media_details_fields')
MODEL_TEST_COUNT=50
MODELS=(*(name+'.py' for name in MODEL_MODULES),'test_device_usb_linux.c',
    'driver_reimplementation/native/device_usb_linux.c','driver_reimplementation/native/device_usb_linux.h',
    'tools/scan_capture_package.py','tools/management_package.py','tools/management_verify.py','query_printer.py','query_consumables.py',
    'analysis/focused/fixtures/captured-consumables-http.bin',
    'analysis/reimplementation/management-usb/execution/20261126-102913-c8bb9b/artifacts/POWERSAVETIME.response')


def main():
    os.umask(0o077)
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=ROOT/'analysis/reimplementation/management-usb/preparation'/stamp;work.mkdir(mode=0o700,parents=True,exist_ok=False)
    files={name:(ROOT/name).read_bytes() for name in package.SOURCES}
    files['root-payload.json']=client.payload_from_sources({name:(ROOT/(name.replace('.','/')+'.py')).read_bytes() for name in client.MODULES})
    files['root-sources.json']=package.encoded({name:(ROOT/(name.replace('.','/')+'.py')).read_bytes().hex() for name in ROOT_MODULES})
    models={name:(ROOT/name).read_bytes() for name in MODELS}
    for name,data in {**files,**models}.items():
        target=work/'sources'/name;target.parent.mkdir(mode=0o700,parents=True,exist_ok=True);target.write_bytes(data)
    save(work,'source-pins.json',{n:hashlib.sha256(d).hexdigest() for n,d in {**files,**models}.items()})
    program=('FILES='+repr({n:base64.b64encode(d).decode() for n,d in files.items()})+
        '\nMODELS='+repr({n:base64.b64encode(d).decode() for n,d in models.items()})+
        '\nMODEL_MODULES='+repr(MODEL_MODULES)+'\nMODEL_TEST_COUNT='+repr(MODEL_TEST_COUNT)+
        '\nRUN_NAME='+repr('management-package-'+stamp)+'\nMODEL_NAME='+repr('management-model-'+stamp)+
        '\nOUTPUT_NAME='+repr('management-run-'+stamp)+'\n').encode()+(ROOT/'tools/management_prepare_remote.py').read_bytes()
    return 0 if exchange(work,program,scope='uid1000 fresh ARMv6 libusb build, 123 link-time fake C scenarios, Python models, plan-only entry and sysfs cache; no real library load/device/root/services')==0 else 1


if __name__=='__main__':raise SystemExit(main())
