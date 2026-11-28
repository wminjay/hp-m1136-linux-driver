"""Ordinary-user existing-port C pipeline tests on authorized Pi; fake APIs."""
import ast,base64,datetime,hashlib,os,secrets
from tools.print_pi_first_page_prepare import ROOT,exchange,save
NATIVE=('scanner_acquire.h','scanner_acquire.c','scanner_usb_win32.h','scanner_usb_win32.c','scanner_win32_api.h','scanner_capture_port_win32.h','scanner_capture_port_win32.c')
FILES=tuple('driver_reimplementation/native/'+n for n in NATIVE)+('test_scanner_win32.c','test_scanner_borrow_win32.c','test_scanner_capture_port.c')
def main():
    os.umask(0o077);stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=ROOT/'analysis/reimplementation/scan-port/pi-validation'/stamp;work.mkdir(mode=0o700,parents=True,exist_ok=False)
    files={n:(ROOT/n).read_bytes() for n in FILES};pins={n:hashlib.sha256(b).hexdigest() for n,b in files.items()}
    for n,b in files.items():
        p=work/'sources'/n;p.parent.mkdir(mode=0o700,parents=True,exist_ok=True);p.write_bytes(b)
    save(work,'source-pins.json',pins)
    program=('FILES='+repr({n:base64.b64encode(b).decode() for n,b in files.items()})+'\nPINS='+repr(pins)+'\nRUN_NAME='+repr('scan-port-'+stamp)+'\n').encode()+(ROOT/'tools/scan_port_pi_validate_remote.py').read_bytes()
    ast.parse(program.decode('ascii'),feature_version=(3,11))
    return 0 if exchange(work,program,scope='uid1000 ARMv6 compile/run; 16 legacy/3 borrowed transport groups and31 existing-port capture scenarios using synthetic Win32 APIs; no root, USB, services, registry, Windows PE or image capture')==0 else 1
if __name__=='__main__':raise SystemExit(main())
