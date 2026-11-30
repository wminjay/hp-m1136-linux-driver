"""Prepare/review one complete capture package; execution is a separate action."""
import argparse
import base64
import datetime
import hashlib
import json
import os
from pathlib import Path
import secrets

from driver_reimplementation.scanner_capture_run import plan
from driver_reimplementation.scanner_capture import PROFILES,RESOLUTIONS
from driver_reimplementation import scanner_capture_profile as full_platen
from driver_reimplementation.scanner_settings import ScanRect
from tools import print_first_page_root_client as client
from tools import scan_capture_package as package
from tools.print_pi_first_page_prepare import ROOT,exchange,save

ROOT_MODULES=('driver_reimplementation.scanner_capture_profile',
              'tools.m1136_idle_observation','tools.scan_capture_package','tools.scan_capture_verify','tools.scan_capture_root')
MODEL_TEST_COUNT=48
MODEL_MODULES=('test_scanner_capture','test_scanner_capture_run','test_scan_capture_verify')
MODEL_SOURCES=('test_scanner_capture.py','test_scanner_capture_run.py','test_scan_capture_verify.py',
    'driver_reimplementation/scanner_transport_simulation.py','tools/scan_capture_package.py','tools/scan_capture_verify.py')


def model_suite(profile):
    if profile==full_platen.RGB_1200.capture:
        return MODEL_MODULES+('test_scan_capture_rgb_qualified',),MODEL_TEST_COUNT+7
    return MODEL_MODULES,MODEL_TEST_COUNT


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--native-build',type=Path,required=True)
    parser.add_argument('--mode',choices=tuple(PROFILES),default='Gray8')
    parser.add_argument('--dpi',type=int,choices=(*RESOLUTIONS,1200),default=150)
    parser.add_argument('--profile',choices=(full_platen.NAME,full_platen.CAPTURE_1200,full_platen.RGB_1200.capture))
    parser.add_argument('--qualified-by',help='exact configuration package whose receipt is required at execution')
    parser.add_argument('--qualification-sha256',help='independently reviewed configuration receipt SHA-256 for RGB 1200 dpi')
    parser.add_argument('--after-idle',metavar='PI_OBSERVATION_DIR',help='verify a five-hour USB idle receipt before starting')
    parser.add_argument('--roi',type=int,nargs=4,metavar=('TOP','LEFT','BOTTOM','RIGHT'),default=(0,0,1169,826))
    parser.add_argument('--address',type=int,choices=range(1,128),metavar='USB_ADDRESS')
    args=parser.parse_args();os.umask(0o077)
    built=args.native_build.resolve(strict=True)
    package.need(built.parent==(ROOT/'analysis/reimplementation/scan-usb/pi-build').resolve(strict=True),'known native build evidence')
    receipt=json.loads((built/'ssh-result.json').read_bytes());raw=(built/'ssh.stdout').read_bytes()
    package.need(receipt['ssh_wait']==0 and not (built/'ssh.stderr').read_bytes() and
        receipt['ssh.stdout']['sha256']==hashlib.sha256(raw).hexdigest(),'clean native build')
    native=json.loads(raw)
    rgb_first_image=args.profile==full_platen.RGB_1200.capture and bool(full_platen.RGB_1200.first_image_ms)
    native_tests=(10,) if rgb_first_image else (6,10)
    package.need(native['fake_scenarios']==37 and native['python_binding_tests'] in
                 [dict(tests=count,success=True,skips=0) for count in native_tests],'native integration evidence')
    if rgb_first_image:
        package.need('su_read_first_image' in native.get('library_exports',()),'reviewed native RGB first-image read export')
    for name in ('scanner_usb_linux.c','scanner_usb_linux.h'):
        package.need(hashlib.sha256((ROOT/'driver_reimplementation/native'/name).read_bytes()).hexdigest()==native['source_pins'][name],'native source changed')
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=ROOT/'analysis/reimplementation/scan-usb/capture-entry-prep'/stamp;work.mkdir(mode=0o700,parents=True,exist_ok=False)
    files={name:(ROOT/name).read_bytes() for name in package.SOURCES}
    files['root-payload.json']=client.payload_from_sources({name:(ROOT/(name.replace('.','/')+'.py')).read_bytes() for name in client.MODULES})
    root_sources={name:(ROOT/(name.replace('.','/')+'.py')).read_bytes().hex() for name in ROOT_MODULES}
    files['root-sources.json']=package.encoded(root_sources)
    source=ROOT/'analysis/reimplementation/scan-usb/settings-query/20261126-085232-19a34c/received/settings.bin'
    files['template.bin']=source.read_bytes()
    known=json.loads((source.parent.parent/'assessment.json').read_bytes())
    package.need(hashlib.sha256(files['template.bin']).hexdigest()==known['settings_sha256'],'observed settings snapshot')
    prepared=dict(capture=plan(files['template.bin'],ScanRect(*args.roi),mode=args.mode,dpi=args.dpi,profile=args.profile),address=args.address or native['address'],
                  library_sha256=native['library_sha256'],library_bytes=native['library_bytes'],output_name='scan-capture-run-'+stamp)
    if args.after_idle is not None:
        prepared['idle_observation']=str(package.idle_observation_path(args.after_idle,prepared['capture']))
    if args.profile in (full_platen.CAPTURE_1200,full_platen.RGB_1200.capture):
        prepared['qualified_by']=package.configuration_reference(args.qualified_by)
    else:
        package.need(args.qualified_by is None,'configuration receipt belongs to the 1200 dpi capture profile')
    if args.qualification_sha256 is not None:
        prepared['rgb_qualification_sha256']=args.qualification_sha256
    package.rgb_qualification_reference(prepared)
    for name,data in files.items():
        target=work/'package'/name;target.parent.mkdir(mode=0o700,parents=True,exist_ok=True);target.write_bytes(data)
    modules,expected_tests=model_suite(args.profile)
    extra=('test_scan_capture_rgb_qualified.py',) if args.profile==full_platen.RGB_1200.capture else ()
    models={name:(ROOT/name).read_bytes() for name in MODEL_SOURCES+extra}
    save(work,'plan.json',prepared);save(work,'native-build-reference.json',dict(evidence=str(built),**native))
    save(work,'source-pins.json',{name:hashlib.sha256(data).hexdigest() for name,data in {**files,**models}.items()})
    program=('FILES='+repr({n:base64.b64encode(d).decode() for n,d in files.items()})+
        '\nMODELS='+repr({n:base64.b64encode(d).decode() for n,d in models.items()})+
        '\nRUN_NAME='+repr('scan-capture-package-'+stamp)+'\nMODEL_NAME='+repr('scan-capture-model-entry-'+stamp)+
        '\nNATIVE_DIRECTORY='+repr(native['directory'])+'\nNATIVE_PIN='+repr(native['library_sha256'])+
        '\nNATIVE_BYTES='+str(native['library_bytes'])+'\nPLAN='+repr(prepared)+
        '\nMODEL_MODULES='+repr(modules)+'\nMODEL_TEST_COUNT='+str(expected_tests)+'\n').encode()
    program+=(ROOT/'tools/scan_capture_prepare_remote.py').read_bytes()
    return 0 if exchange(work,program,scope='uid1000 capture package copy, synthetic entry/file/receipt cases, CLI plan only, sysfs cache; no native library load/root/services/scan')==0 else 1


if __name__=='__main__':raise SystemExit(main())
