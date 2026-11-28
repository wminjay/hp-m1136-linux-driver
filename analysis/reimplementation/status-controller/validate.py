"""Record host protocol/client checks and real-pthread ThreadSanitizer results."""
from pathlib import Path
import hashlib,json,subprocess,sys,time
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.build_status_gui_win32 import SOURCES
from test_status_message import CASES as MESSAGE_CASES
from test_status_runtime import CASES
from test_status_message_win32 import CASES as CLIENT_CASES
from test_status_runtime_win32 import CASES as OWNER_CASES
from test_status_controller import CASES as CONTROLLER_CASES
from test_status_controller_win32 import CASES as SERVICES_CASES
from test_status_gui_win32 import CASES as GUI_CASES
from test_status_application_win32 import CASES as APP_CASES
def main():
    modules=('test_status_message','test_status_message_win32','test_status_runtime','test_status_runtime_win32',
             'test_status_controller','test_status_controller_win32','test_status_gui_win32','test_status_application_win32')
    names=tuple('driver_reimplementation/native/'+n for n in SOURCES)+tuple(m+ext for m in modules for ext in ('.c','.py'))+('test_status_controller_fakes.h','test_status_gui_fakes.h')
    pins={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in names}
    jobs=(('host-final',[sys.executable,'-B','-m','unittest','-v','test_status_message','test_status_message_win32','test_status_runtime','test_status_runtime_win32','test_status_controller','test_status_controller_win32','test_status_gui_win32','test_status_application_win32'],16),
          ('thread-sanitizer',[sys.executable,'-B','-c',
           'import unittest;from test_status_message_win32 import StatusClient;'
           'StatusClient.test_optimized=lambda self:self.scenarios(["-O1","-fsanitize=thread","-fno-omit-frame-pointer"]);'
           'from test_status_runtime_win32 import StatusOwner;'
           'StatusOwner.test_optimized=lambda self:self.scenarios(["-O1","-fsanitize=thread","-fno-omit-frame-pointer"]);'
           'r=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([StatusClient("test_optimized"),StatusOwner("test_optimized")]));'
           'raise SystemExit(not r.wasSuccessful())'],2))
    for label,argv,checks in jobs:
        start=time.monotonic();r=subprocess.run(argv,cwd=ROOT,stdin=subprocess.DEVNULL,capture_output=True,timeout=180)
        for stream in ('stdout','stderr'):(HERE/(label+'.'+stream)).write_bytes(getattr(r,stream))
        result=dict(result=label+'-passed' if not r.returncode else label+'-failed',wait=r.returncode,checks=checks,
                    seconds=time.monotonic()-start,argv=argv,input_pins=pins,core_scenarios=len(CASES),owner_scenarios=len(OWNER_CASES),controller_scenarios=len(CONTROLLER_CASES),services_scenarios=len(SERVICES_CASES),GUI_scenarios=len(GUI_CASES),application_scenarios=len(APP_CASES),message_scenarios=len(MESSAGE_CASES),client_scenarios=len(CLIENT_CASES),
                    pe_executions=0,driver_complete=False)
        (HERE/(label+'-result.json')).write_text(json.dumps(result,indent=2)+'\n')
        assert not r.returncode,r.stderr.decode()
        assert all(hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==h for n,h in pins.items())
        print(json.dumps(dict(label=label,wait=r.returncode,checks=checks,seconds=result['seconds'])),flush=True)
if __name__=='__main__':main()
