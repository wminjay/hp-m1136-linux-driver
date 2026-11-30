"""Validate native monitor factory and IPC/worker regression on the project Pi, uid1000."""
import ast,base64,datetime,hashlib,os,secrets
from tools.print_pi_first_page_prepare import ROOT,exchange,save
from tools.build_language_monitor_factory_win32 import SOURCES
from test_language_monitor_factory import CASES, SOURCES as COMPILE
from test_language_monitor_ipc import CASES as IPC_CASES, SOURCES as IPC_COMPILE
from test_language_monitor_workers import CASES as WORKER_CASES, SOURCES as WORKER_COMPILE
def main():
    os.umask(0o077)
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=ROOT/'analysis/reimplementation/language-monitor-factory/pi-validation'/stamp
    work.mkdir(mode=0o700,parents=True)
    names=tuple('driver_reimplementation/native/'+n for n in SOURCES)+(
        'test_language_monitor_factory.c','test_language_monitor_ipc.c','test_language_monitor_workers.c',
        'test_language_monitor_shared_fakes.h','test_language_monitor_launch_fakes.h')
    files={n:(ROOT/n).read_bytes() for n in names}
    pins={n:hashlib.sha256(b).hexdigest() for n,b in files.items()}
    for n,b in files.items():
        path=work/'sources'/n;path.parent.mkdir(mode=0o700,parents=True,exist_ok=True);path.write_bytes(b)
    save(work,'source-pins.json',pins)
    inputs=('test_language_monitor_factory.py','test_language_monitor_ipc.py','test_language_monitor_workers.py',
            'tools/language_monitor_factory_pi_validate.py','tools/language_monitor_factory_pi_validate_remote.py')
    save(work,'validation-input-pins.json',{n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in inputs})
    variables=dict(FILES={n:base64.b64encode(b).decode() for n,b in files.items()},PINS=pins,
                   CASES=CASES,COMPILE=COMPILE,IPC_CASES=IPC_CASES,IPC_COMPILE=IPC_COMPILE,WORKER_CASES=WORKER_CASES,WORKER_COMPILE=WORKER_COMPILE,
                   RUN_NAME='language-monitor-factory-'+stamp)
    program=('\n'.join(n+'='+repr(v) for n,v in variables.items())+'\n').encode()+(ROOT/'tools/language_monitor_factory_pi_validate_remote.py').read_bytes()
    ast.parse(program.decode('ascii'),feature_version=(3,11))
    return 0 if exchange(work,program,scope='uid1000 ARMv6 native factory/IPC/worker pthread fixtures only; no root, Windows PE, USB, services, queue, printing or private images')==0 else 1
if __name__=='__main__':raise SystemExit(main())
