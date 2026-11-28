"""Record current-source host regressions and ThreadSanitizer, without PE execution."""
from pathlib import Path
import hashlib,json,subprocess,sys,time
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT))
from tools.build_language_monitor_factory_win32 import SOURCES
from test_language_monitor_factory import CASES
from test_language_monitor_shared import CASES as SHARED_CASES
MODULES=('test_language_monitor_factory','test_language_monitor_queue_stop','test_language_monitor_shared','test_language_monitor_ipc','test_language_monitor_cache','test_language_monitor_workers',
         'test_language_monitor_reply','test_language_monitor_system','test_language_monitor_end',
         'test_language_monitor_stream','test_language_monitor')
def main():
    names=tuple('driver_reimplementation/native/'+n for n in SOURCES)+tuple(m+ext for m in MODULES for ext in ('.c','.py'))+('test_language_monitor_shared_fakes.h',)
    pins={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in names}
    jobs=[('host-final',[sys.executable,'-B','-m','unittest','-v',*MODULES]),
          ('thread-sanitizer',[sys.executable,'-B','-c',
           'import unittest;from test_language_monitor_factory import Factory;'
           'Factory.test_optimized=lambda self:self.scenarios(["-O1","-fsanitize=thread","-fno-omit-frame-pointer"]);'
           'from test_language_monitor_shared import Shared;'
           'from test_language_monitor_queue_stop import QueueStop;'
           'QueueStop.test_optimized=lambda self:self.scenarios(["-O1","-fsanitize=thread","-fno-omit-frame-pointer"]);'
           'Shared.test_optimized=lambda self:self.scenarios(["-O1","-fsanitize=thread","-fno-omit-frame-pointer"]);'
           'r=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([Factory("test_optimized"),Shared("test_optimized"),QueueStop("test_optimized")]));'
           'raise SystemExit(not r.wasSuccessful())'])]
    for label,argv in jobs:
        started=time.monotonic();r=subprocess.run(argv,cwd=ROOT,stdin=subprocess.DEVNULL,capture_output=True,timeout=180)
        (HERE/(label+'.stdout')).write_bytes(r.stdout);(HERE/(label+'.stderr')).write_bytes(r.stderr)
        result=dict(result=label+'-passed' if r.returncode==0 else label+'-failed',wait=r.returncode,
                    seconds=time.monotonic()-started,argv=argv,input_pins=pins,factory_scenarios=len(CASES),shared_scenarios=len(SHARED_CASES),
                    pe_executions=0,physical_printing=False,driver_complete=False)
        if label=='host-final':result['checks']=29
        (HERE/(label+'-result.json')).write_text(json.dumps(result,indent=2)+'\n')
        assert r.returncode==0,r.stderr.decode()
        assert all(hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==h for n,h in pins.items())
        print(json.dumps(dict(label=label,wait=r.returncode,seconds=result['seconds'],factory_scenarios=len(CASES))),flush=True)
if __name__=='__main__':main()
