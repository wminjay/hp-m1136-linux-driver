"""Run the processing core fixtures on the authorized Pi with synthetic APIs."""
import ast,base64,datetime,hashlib,json,os,secrets
from tools.print_pi_first_page_prepare import ROOT,exchange,save
from tools.build_image_filter_win32 import SOURCES
from test_image_filter import CASES,OUTPUTS,EXPECTED_DIGEST
FILES=tuple('driver_reimplementation/native/'+n for n in SOURCES)+('test_image_filter.c',)
def main():
    os.umask(0o077);stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=ROOT/'analysis/reimplementation/image-filter-core/pi-validation'/stamp;work.mkdir(mode=0o700,parents=True,exist_ok=False)
    files={n:(ROOT/n).read_bytes() for n in FILES};pins={n:hashlib.sha256(b).hexdigest() for n,b in files.items()}
    for n,b in files.items():
        path=work/'sources'/n;path.parent.mkdir(mode=0o700,parents=True,exist_ok=True);path.write_bytes(b)
    save(work,'source-pins.json',pins)
    inputs=('test_image_filter.py','tools/image_filter_pi_validate.py','tools/image_filter_pi_validate_remote.py')
    save(work,'validation-input-pins.json',{n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in inputs})
    program=('FILES='+repr({n:base64.b64encode(b).decode() for n,b in files.items()})+'\nPINS='+repr(pins)+
             '\nCASES='+repr(CASES)+'\nOUTPUTS='+repr(OUTPUTS)+'\nEXPECTED_DIGEST='+repr(EXPECTED_DIGEST)+
             '\nRUN_NAME='+repr('image-filter-core-'+stamp)+'\n').encode()+(ROOT/'tools/image_filter_pi_validate_remote.py').read_bytes()
    ast.parse(program.decode('ascii'),feature_version=(3,11))
    return 0 if exchange(work,program,scope=f'uid1000 ARMv6 compilation and {len(CASES)} synthetic GDI+/IStream cases, including both numeric profiles over 1002001 pairs and {len(OUTPUTS)} synthetic BMP decodes; no root, USB, services, Windows PE, private image or real image acquisition')==0 else 1
if __name__=='__main__':raise SystemExit(main())
