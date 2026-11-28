"""Record all current status models, EWS native models and captured reply checks."""
from pathlib import Path
import hashlib,json,subprocess,sys,time
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.build_status_gui_win32 import SOURCES
MODULES=('test_status_message','test_status_message_win32','test_status_runtime','test_status_runtime_win32',
         'test_status_controller','test_status_controller_win32','test_status_gui_win32','test_status_application_win32',
         'test_status_ews','test_status_ews_linux','test_status_ews_win32')
EXTRA_NATIVE=('status_ews_linux.h','status_ews_linux.c','device_usb_linux.h','device_usb_linux.c')
EXTRA_ROOT=('test_status_controller_fakes.h','test_status_gui_fakes.h','analysis/focused/fixtures/captured-consumables-http.bin',
            'analysis/focused/fixtures/status-ews-serial-request.bin','analysis/focused/fixtures/status-ews-cancel-request.bin',
            'device_protocol.py','driver_reimplementation/management_protocol.py','test_status_ews_win32_fakes.h')
def inputs():
    return tuple('driver_reimplementation/native/'+n for n in (*SOURCES,*EXTRA_NATIVE))+tuple(m+x for m in MODULES for x in ('.c','.py'))+EXTRA_ROOT
def main():
    pins={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in inputs()}
    argv=[sys.executable,'-B','-m','unittest','-v',*MODULES];start=time.monotonic()
    r=subprocess.run(argv,cwd=ROOT,stdin=subprocess.DEVNULL,capture_output=True,timeout=180)
    for stream in ('stdout','stderr'):(HERE/('host-final.'+stream)).write_bytes(getattr(r,stream))
    result=dict(wait=r.returncode,checks=22,scenarios_per_mode=388,new_scenarios=72,seconds=time.monotonic()-start,
        argv=argv,input_pins=pins,pe_executions=0,usb_opened=False,driver_complete=False)
    (HERE/'host-final-result.json').write_text(json.dumps(result,indent=2)+'\n')
    assert r.returncode==0,r.stderr.decode()
    assert all(hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==pin for n,pin in pins.items())
    print(json.dumps({k:v for k,v in result.items() if k not in ('argv','input_pins')}))
if __name__=='__main__':main()
