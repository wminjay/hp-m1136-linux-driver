"""Controlled Stop/ResetEvent interleaving: retained pre-fix source fails, fixed passes."""
from pathlib import Path
import hashlib,json,shutil,subprocess,time,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.build_status_runtime_win32 import SOURCES
def main():
    work=HERE/'wake-proof';work.mkdir(mode=0o700)
    old=HERE/'windows-x64-before-stop-wake-fix/status_runtime_win32.c'
    fixed=ROOT/'driver_reimplementation/native/status_runtime_win32.c'
    before='''  if(s->ready&&!wake(s))result=0;'''
    after='''  if(s->ready) {
    if(s->cs_owned)EnterCriticalSection(&s->cs);
    if(!wake(s))result=0;
    if(s->cs_owned)LeaveCriticalSection(&s->cs);
  }'''
    assert old.read_text().count(before)==1 and old.read_text().replace(before,after)==fixed.read_text()
    native=ROOT/'driver_reimplementation/native';records=[]
    names=tuple('driver_reimplementation/native/'+n for n in SOURCES)+('test_status_runtime_win32.c','test_status_message_win32.c')
    pins={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in names}
    def run(label,argv):
        r=subprocess.run(list(map(str,argv)),cwd=ROOT,stdin=subprocess.DEVNULL,capture_output=True,timeout=10)
        for stream in ('stdout','stderr'):(work/(label+'.'+stream)).write_bytes(getattr(r,stream))
        records.append(dict(label=label,wait=r.returncode));return r
    for label,source in (('before',old),('fixed',fixed)):
        command=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-DLM_TEST_API','-pthread','-I'+str(native),
                 *(native/n for n in ('status_message.c','status_message_win32.c','status_runtime.c')),source,
                 ROOT/'test_status_runtime_win32.c','-o',work/label]
        assert not run('compile-'+label,command).returncode
    r=run('before',[work/'before','stop-wake-race']);assert r.returncode and b'!stop_done' in r.stderr
    for i in range(20):
        r=run('fixed-'+str(i),[work/'fixed','stop-wake-race']);assert not r.returncode and not r.stderr
    result=dict(result='controlled-before-fails-fixed-passes',records=records,fixed_runs=20,input_pins=pins,
                old_source_sha256=hashlib.sha256(old.read_bytes()).hexdigest(),fixed_source_sha256=hashlib.sha256(fixed.read_bytes()).hexdigest(),
                pe_executions=0,driver_complete=False)
    (HERE/'wake-proof.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(result=result['result'],fixed_runs=20)))
if __name__=='__main__':main()
