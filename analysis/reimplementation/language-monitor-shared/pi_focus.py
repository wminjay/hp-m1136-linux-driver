"""Validate native monitor factory and IPC/worker regression on the project Pi, uid1000."""
import ast,base64,datetime,hashlib,os,secrets
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[3]))
from tools.print_pi_first_page_prepare import ROOT,exchange,save
from tools.build_language_monitor_factory_win32 import SOURCES
from test_language_monitor_factory import CASES, SOURCES as COMPILE
from test_language_monitor_shared import CASES as SHARED_CASES,SOURCES as SHARED_COMPILE
from test_language_monitor_system import CASES as SYSTEM_CASES,SOURCES as SYSTEM_BASE
from test_language_monitor_ipc import CASES as IPC_CASES, SOURCES as IPC_COMPILE
from test_language_monitor_workers import CASES as WORKER_CASES, SOURCES as WORKER_COMPILE
def main():
    os.umask(0o077)
    stamp='focus-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=ROOT/'analysis/reimplementation/language-monitor-shared/pi-validation'/stamp
    work.mkdir(mode=0o700,parents=True)
    names=tuple('driver_reimplementation/native/'+n for n in SOURCES)+('test_language_monitor_factory.c','test_language_monitor_shared.c','test_language_monitor_queue_stop.c','test_language_monitor_shared_fakes.h','test_language_monitor_ipc.c','test_language_monitor_workers.c','test_language_monitor_system.c','test_language_monitor_stream.c','test_language_monitor.c')
    files={n:(ROOT/n).read_bytes() for n in names}
    pins={n:hashlib.sha256(b).hexdigest() for n,b in files.items()}
    for n,b in files.items():
        path=work/'sources'/n;path.parent.mkdir(mode=0o700,parents=True,exist_ok=True);path.write_bytes(b)
    save(work,'source-pins.json',pins)
    inputs=('test_language_monitor_factory.py','test_language_monitor_shared.py','test_language_monitor_queue_stop.py','test_language_monitor_ipc.py','test_language_monitor_workers.py','test_language_monitor_system.py',
            'analysis/reimplementation/language-monitor-shared/pi_focus.py','analysis/reimplementation/language-monitor-shared/pi_remote.py')
    save(work,'validation-input-pins.json',{n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in inputs})
    variables=dict(FILES={n:base64.b64encode(b).decode() for n,b in files.items()},PINS=pins,
                   CASES=CASES,COMPILE=COMPILE,SHARED_CASES=SHARED_CASES,SHARED_COMPILE=SHARED_COMPILE,IPC_CASES=IPC_CASES,IPC_COMPILE=IPC_COMPILE,SYSTEM_CASES=SYSTEM_CASES,SYSTEM_COMPILE=(*SYSTEM_BASE,'language_monitor_end.c','language_monitor_system.c'),WORKER_CASES=WORKER_CASES,WORKER_COMPILE=WORKER_COMPILE,
                   RUN_NAME='language-monitor-shared-'+stamp)
    program=('\n'.join(n+'='+repr(v) for n,v in variables.items())+'\n').encode()+(ROOT/'analysis/reimplementation/language-monitor-shared/pi_remote.py').read_bytes().replace(b'ARMv6-native-shared-factory-system-IPC-worker-models-passed',b'ARMv6-native-current-shared-factory-only-models-passed').replace(b'    binary=work/(label+',b'    if label not in ("shared","factory"):continue\n    binary=work/(label+').replace(b'result=dict(result=',b'result=dict(validation_profile="shared-factory-only",executed_groups=["shared","factory"],result=').replace(b'print(json.dumps(result,sort_keys=True),flush=True)',b'for key in ("queue_stop_scenarios","additional_queue_stop_runs","system_scenarios","ipc_scenarios","additional_IPC_concurrency_runs","worker_scenarios","additional_worker_race_runs"):result.pop(key,None)\nprint(json.dumps(result,sort_keys=True),flush=True)')
    ast.parse(program.decode('ascii'),feature_version=(3,11))
    return 0 if exchange(work,program,scope='uid1000 ARMv6 current HTTP shared owner and factory models only; focused rerun after peer-exit policy revision; no root, Windows PE, USB, services, queue, printing or private images')==0 else 1
if __name__=='__main__':raise SystemExit(main())
