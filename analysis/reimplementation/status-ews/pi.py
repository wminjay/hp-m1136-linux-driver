"""Run current native status/EWS models and compile the real Linux EWS binding."""
import ast,base64,datetime,hashlib,json,os,secrets,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange,save
from tools.build_status_gui_win32 import SOURCES
from test_status_ews import CASES as EWS_CASES
from test_status_ews_linux import CASES as LINUX_CASES
from test_status_controller import CASES as CONTROLLER_CASES
from test_status_controller_win32 import CASES as SERVICES_CASES
from test_status_gui_win32 import CASES as GUI_CASES
from test_status_application_win32 import CASES as APP_CASES
def main():
    os.umask(0o077);stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=HERE/'pi-validation'/stamp;work.mkdir(mode=0o700,parents=True)
    native=(*SOURCES,'status_ews_linux.h','status_ews_linux.c','device_usb_linux.h','device_usb_linux.c')
    tests=('test_status_ews','test_status_ews_linux','test_status_controller','test_status_controller_win32','test_status_gui_win32','test_status_application_win32')
    captured='analysis/focused/fixtures/captured-consumables-http.bin'
    names=tuple('driver_reimplementation/native/'+n for n in native)+tuple(n+'.c' for n in tests)+('test_status_controller_fakes.h','test_status_gui_fakes.h',captured,
        'analysis/focused/fixtures/status-ews-serial-request.bin','analysis/focused/fixtures/status-ews-cancel-request.bin',
        'device_protocol.py','driver_reimplementation/management_protocol.py')
    files={n:(ROOT/n).read_bytes() for n in names};pins={n:hashlib.sha256(b).hexdigest() for n,b in files.items()}
    for n,b in files.items():
        p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True,mode=0o700);p.write_bytes(b)
    save(work,'source-pins.json',pins)
    inputs=tuple(n+'.py' for n in tests)+tuple(str((HERE/n).relative_to(ROOT)) for n in ('pi.py','pi_remote.py'))
    save(work,'validation-input-pins.json',{n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in inputs})
    prior=HERE/'pi-validation/20261127-045810-f3ff23'
    assert json.loads((prior/'ssh-result.json').read_text())['ssh_wait']==1
    variables=dict(FILES={n:base64.b64encode(b).decode() for n,b in files.items()},PINS=pins,
        EWS_CASES=EWS_CASES,LINUX_CASES=LINUX_CASES,CONTROLLER_CASES=CONTROLLER_CASES,SERVICES_CASES=SERVICES_CASES,
        GUI_CASES=GUI_CASES,APP_CASES=APP_CASES,CAPTURED=captured,RUN_NAME='status-ews-'+stamp,
        PRIOR=dict(directory='/home/jamie/m1136-driver-builds/status-ews-20261127-045810-f3ff23',pins=json.loads((prior/'source-pins.json').read_text())))
    program=('\n'.join(n+'='+repr(v) for n,v in variables.items())+'\n').encode()+(HERE/'pi_remote.py').read_bytes()
    ast.parse(program.decode('ascii'),feature_version=(3,11))
    return 0 if exchange(work,program,scope='uid1000 ARMv6 EWS/status C models plus real libusb EWS library compile/link only; decode retained captured reply, no new USB, POST, services, queues, printing or images')==0 else 1
if __name__=='__main__':raise SystemExit(main())
