"""Build and exercise the new base port layer on the authorized project Pi."""
import ast,base64,datetime,hashlib,os,secrets
from tools.print_pi_first_page_prepare import ROOT,exchange,save
from tools.build_language_monitor_win32 import SOURCES
from test_language_monitor import CASES
FILES=tuple('driver_reimplementation/native/'+n for n in SOURCES)+('test_language_monitor.c',)
def main():
    os.umask(0o077);stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=ROOT/'analysis/reimplementation/language-monitor-base/pi-validation'/stamp;work.mkdir(mode=0o700,parents=True,exist_ok=False)
    files={n:(ROOT/n).read_bytes() for n in FILES};pins={n:hashlib.sha256(b).hexdigest() for n,b in files.items()}
    for n,b in files.items():
        path=work/'sources'/n;path.parent.mkdir(mode=0o700,parents=True,exist_ok=True);path.write_bytes(b)
    save(work,'source-pins.json',pins)
    inputs=('test_language_monitor.py','tools/language_monitor_pi_validate.py','tools/language_monitor_pi_validate_remote.py')
    save(work,'validation-input-pins.json',{n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in inputs})
    program=('FILES='+repr({n:base64.b64encode(b).decode() for n,b in files.items()})+'\nPINS='+repr(pins)+'\nCASES='+repr(CASES)+'\nRUN_NAME='+repr('language-monitor-base-'+stamp)+'\n').encode()+(ROOT/'tools/language_monitor_pi_validate_remote.py').read_bytes()
    ast.parse(program.decode('ascii'),feature_version=(3,11))
    return 0 if exchange(work,program,scope=f'uid1000 ARMv6 compilation and {len(CASES)} synthetic port/spooler/Win32 cases; no root, Windows PE, USB, services, print queue, physical printing or private images')==0 else 1
if __name__=='__main__':raise SystemExit(main())
