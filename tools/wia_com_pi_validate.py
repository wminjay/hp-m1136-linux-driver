"""Validate COM and the native WIA stream chain on the authorized Pi; fake APIs."""
import argparse,ast,base64,datetime,hashlib,os,secrets
from pathlib import Path
from tools.print_pi_first_page_prepare import ROOT,exchange,save
from tools.build_wia_com_win32 import SOURCES
from test_wia_acquire import CASES,OUTPUTS
from test_wia_item_actions import CASES as ACTION_CASES
FILES=tuple('driver_reimplementation/native/'+n for n in SOURCES)+('test_wia_properties.c','test_wia_hardware.c','test_wia_init.c','test_wia_tree.c','test_wia_capabilities.c','test_wia_formats.c','test_wia_com.c','test_wia_acquire_fixture.c','test_wia_acquire.c','test_wia_acquire.py','test_scanner_capture_port.c','test_wia_item_actions_fixture.c','test_wia_item_actions.c','test_wia_item_actions.py')
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-parent',type=Path,default=ROOT/'analysis/reimplementation/wia-item-actions/pi-validation')
    args=parser.parse_args()
    os.umask(0o077);stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=args.output_parent.absolute()/stamp;work.mkdir(mode=0o700,parents=True,exist_ok=False)
    files={n:(ROOT/n).read_bytes() for n in FILES};pins={n:hashlib.sha256(b).hexdigest() for n,b in files.items()}
    for n,b in files.items():
        p=work/'sources'/n;p.parent.mkdir(mode=0o700,parents=True,exist_ok=True);p.write_bytes(b)
    save(work,'source-pins.json',pins)
    program=('FILES='+repr({n:base64.b64encode(b).decode() for n,b in files.items()})+'\nPINS='+repr(pins)+'\nCASES='+repr(CASES)+'\nACTION_CASES='+repr(ACTION_CASES)+'\nRUN_NAME='+repr('wia-item-actions-'+stamp)+'\n').encode()+(ROOT/'tools/wia_com_pi_validate_remote.py').read_bytes()
    ast.parse(program.decode('ascii'),feature_version=(3,11))
    scope=f'uid1000 ARMv6 compile/run; COM suite plus{len(CASES)} native WIA/stream/USB/ASP scenarios and{len(OUTPUTS)} independent synthetic BMP/RAW decodes;25 item action scenarios, write-before-acquire and synthetic file deletion; no root, USB, services, registry writes, Windows PE, real file deletion or real image capture'
    return 0 if exchange(work,program,scope=scope)==0 else 1
if __name__=='__main__':raise SystemExit(main())
