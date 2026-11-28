"""Build and run COM routing and processor integration fixtures on the Pi."""
import ast,base64,datetime,hashlib,os,secrets
from tools.print_pi_first_page_prepare import ROOT,exchange,save
from test_image_filter_com import CASES
FILES=tuple('driver_reimplementation/native/'+n for n in ('image_filter.h','image_filter.c','image_filter_win32.h','image_filter_win32.c','image_filter_api.h','image_filter_com.h','image_filter_com.c'))+('test_image_filter.c','test_image_filter_com.c','test_image_filter_integration.c')
def main():
    os.umask(0o077);stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=ROOT/'analysis/reimplementation/image-filter-com/pi-validation'/stamp;work.mkdir(mode=0o700,parents=True,exist_ok=False)
    files={n:(ROOT/n).read_bytes() for n in FILES};pins={n:hashlib.sha256(b).hexdigest() for n,b in files.items()}
    for n,b in files.items():
        path=work/'sources'/n;path.parent.mkdir(mode=0o700,parents=True,exist_ok=True);path.write_bytes(b)
    save(work,'source-pins.json',pins)
    inputs=('test_image_filter_com.py','tools/image_filter_com_pi_validate.py','tools/image_filter_com_pi_validate_remote.py')
    save(work,'validation-input-pins.json',{n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in inputs})
    program=('FILES='+repr({n:base64.b64encode(b).decode() for n,b in files.items()})+'\nPINS='+repr(pins)+'\nCASES='+repr(CASES)+'\nRUN_NAME='+repr('image-filter-com-'+stamp)+'\n').encode()+(ROOT/'tools/image_filter_com_pi_validate_remote.py').read_bytes()
    ast.parse(program.decode('ascii'),feature_version=(3,11))
    return 0 if exchange(work,program,scope=f'uid1000 ARMv6 two compilations, {len(CASES)} synthetic COM cases and one COM-to-core synthetic GDI integration; no root, USB, services, private or real images, or Windows PE execution')==0 else 1
if __name__=='__main__':raise SystemExit(main())
