"""Prepare one reviewed copy-test package without opening the device."""
import argparse
import ast
import base64
import datetime
import hashlib
import json
import os
import secrets
from driver_reimplementation.print_copies_run import plan
from tools import print_copies_package as package
from tools import print_first_page_root_client as client
from tools.print_pi_first_page_prepare import ROOT,exchange,save

ROOT_MODULES=('tools.scan_capture_package','tools.management_package','tools.print_copies_package','tools.print_copies_verify','tools.print_copies_root')
TWO_COPY_FIXTURE='analysis/reimplementation/print-copies/candidate-v2/job.bin'
COLLATED_FIXTURE='analysis/reimplementation/print-collate-pi/job.bin'
CUPS_COLLATED_FIXTURE='analysis/reimplementation/print-cups-usb/job.bin'
MODELS=('test_print_copies_run.py','tools/scan_capture_package.py','tools/management_package.py',
        'tools/print_copies_package.py','tools/print_copies_verify.py',TWO_COPY_FIXTURE,COLLATED_FIXTURE,CUPS_COLLATED_FIXTURE)
MODEL_TESTS=9
NATIVE='/home/jamie/m1136-driver-builds/management-package-20261126-103137-cb86f0/libdevice_usb_linux.so'
NATIVE_PIN='c0d4d3d0b447cbe17b3c65056c4323c57c3ba366631659fdc422f152609c1860'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    jobs=parser.add_mutually_exclusive_group()
    jobs.add_argument('--collated',dest='fixture',action='store_const',const=COLLATED_FIXTURE,
                      help='Prepare the reviewed three-page, two-set test')
    jobs.add_argument('--cups-collated',dest='fixture',action='store_const',const=CUPS_COLLATED_FIXTURE,
                      help='Prepare the reviewed three-page, two-set capture from the CUPS file port')
    parser.set_defaults(fixture=TWO_COPY_FIXTURE)
    args=parser.parse_args()
    os.umask(0o077)
    job=(ROOT/args.fixture).read_bytes();preview=plan(job)
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=ROOT/'analysis/reimplementation/print-copies/preparation'/stamp;work.mkdir(mode=0o700,parents=True,exist_ok=False)
    files={name:(ROOT/name).read_bytes() for name in package.SOURCES};files['job.bin']=job
    files['root-payload.json']=client.payload_from_sources({name:(ROOT/(name.replace('.','/')+'.py')).read_bytes() for name in client.MODULES})
    files['root-sources.json']=package.encoded({name:(ROOT/(name.replace('.','/')+'.py')).read_bytes().hex() for name in ROOT_MODULES})
    models={name:(ROOT/name).read_bytes() for name in MODELS}
    for name,data in {**files,**models}.items():
        target=work/'sources'/name;target.parent.mkdir(mode=0o700,parents=True,exist_ok=True);target.write_bytes(data)
    save(work,'source-pins.json',{n:hashlib.sha256(d).hexdigest() for n,d in {**files,**models}.items()})
    program=('FILES='+repr({n:base64.b64encode(d).decode() for n,d in files.items()})+'\nMODELS='+
        repr({n:base64.b64encode(d).decode() for n,d in models.items()})+'\nRUN_NAME='+repr('print-copies-package-'+stamp)+
        '\nMODEL_NAME='+repr('print-copies-model-'+stamp)+'\nOUTPUT_NAME='+repr('print-copies-run-'+stamp)+
        '\nNATIVE='+repr(NATIVE)+'\nNATIVE_PIN='+repr(NATIVE_PIN)+'\nPLAN='+repr(preview)+
        '\nMODEL_TESTS='+repr(MODEL_TESTS)+'\n').encode()
    program+=(ROOT/'tools/print_copies_prepare_remote.py').read_bytes();ast.parse(program.decode('ascii'),feature_version=(3,11))
    return 0 if exchange(work,program,scope=f'uid1000 {preview["schema"]}, native library copy, {MODEL_TESTS} synthetic runner/receipt cases, entry plan and sysfs cache; no device open')==0 else 1


if __name__=='__main__':raise SystemExit(main())
