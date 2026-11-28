"""Run the independent status decoder and client models on the project Pi."""
import ast,base64,datetime,hashlib,os,secrets
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[3]))
from tools.print_pi_first_page_prepare import ROOT,exchange,save
from tools.build_status_gui_win32 import SOURCES
from test_status_controller import CASES as CORE_CASES
from test_status_controller_win32 import CASES as SERVICES_CASES
from test_status_gui_win32 import CASES as GUI_CASES
from test_status_application_win32 import CASES as APP_CASES
def main():
    os.umask(0o077)
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=ROOT/'analysis/reimplementation/status-controller/pi-validation'/stamp;work.mkdir(mode=0o700,parents=True)
    names=tuple('driver_reimplementation/native/'+n for n in SOURCES)+('test_status_controller.c','test_status_controller_win32.c','test_status_gui_win32.c','test_status_application_win32.c','test_status_controller_fakes.h','test_status_gui_fakes.h')
    files={n:(ROOT/n).read_bytes() for n in names};pins={n:hashlib.sha256(b).hexdigest() for n,b in files.items()}
    for name,blob in files.items():
        path=work/'sources'/name;path.parent.mkdir(mode=0o700,parents=True,exist_ok=True);path.write_bytes(blob)
    save(work,'source-pins.json',pins)
    inputs=('test_status_controller.py','test_status_controller_win32.py','test_status_gui_win32.py','test_status_application_win32.py','analysis/reimplementation/status-controller/pi.py','analysis/reimplementation/status-controller/pi_remote.py')
    save(work,'validation-input-pins.json',{n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in inputs})
    variables=dict(FILES={n:base64.b64encode(b).decode() for n,b in files.items()},PINS=pins,
                   CORE_CASES=CORE_CASES,SERVICES_CASES=SERVICES_CASES,GUI_CASES=GUI_CASES,APP_CASES=APP_CASES,RUN_NAME='status-controller-'+stamp)
    program=('\n'.join(n+'='+repr(v) for n,v in variables.items())+'\n').encode()+(ROOT/'analysis/reimplementation/status-controller/pi_remote.py').read_bytes()
    ast.parse(program.decode('ascii'),feature_version=(3,11))
    return 0 if exchange(work,program,scope='uid1000 ARMv6 status-controller core and synthetic pipe/pthread client only; no root, Windows execution, USB, services, queues, printing or private images')==0 else 1
if __name__=='__main__':raise SystemExit(main())
