"""Controlled shutdown-race counterexample against our saved pre-fix worker."""
from pathlib import Path
import hashlib,json,subprocess,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT))
from test_language_monitor_workers import SOURCES
def sha(data):return hashlib.sha256(data).hexdigest()
def main():
    work=HERE/'queue-stop-proof';work.mkdir(mode=0o700)
    native=ROOT/'driver_reimplementation/native'
    before=HERE/'before/driver_reimplementation/native/language_monitor_workers.c'
    expected=json.loads((HERE.parent/'language-monitor-requests/current-source-pins.json').read_text())
    assert sha(before.read_bytes())==expected['driver_reimplementation/native/language_monitor_workers.c']
    records=[]
    for label,worker in (('before',before),('fixed',native/'language_monitor_workers.c')):
        binary=work/label
        argv=['cc','-std=c11','-O2','-Wall','-Wextra','-Werror','-DLM_TEST_API','-pthread','-ffp-contract=off','-I'+str(native),
              *(str(worker) if n=='language_monitor_workers.c' else str(native/n) for n in SOURCES),
              str(ROOT/'test_language_monitor_queue_stop.c'),'-o',str(binary)]
        r=subprocess.run(argv,capture_output=True,timeout=90)
        (work/(label+'-build.stdout')).write_bytes(r.stdout);(work/(label+'-build.stderr')).write_bytes(r.stderr)
        assert not r.returncode,r.stderr.decode()
        for i in range(1 if label=='before' else 20):
            r=subprocess.run([str(binary),'race'],capture_output=True,timeout=10)
            (work/(label+'-'+str(i)+'.stdout')).write_bytes(r.stdout);(work/(label+'-'+str(i)+'.stderr')).write_bytes(r.stderr)
            if label=='before':assert r.returncode!=0 and b'close_result' in r.stderr
            else:assert not r.returncode and not r.stderr and r.stdout==b'race language monitor queue stop passed; controlled pthread interleaving only\n'
            records.append(dict(label=label,run=i,wait=r.returncode,stdout_sha256=sha(r.stdout),stderr_sha256=sha(r.stderr)))
    result=dict(result='controlled-before-fails-fixed-passes',records=records,
        before_worker_sha256=sha(before.read_bytes()),fixed_worker_sha256=sha((native/'language_monitor_workers.c').read_bytes()),
        fixture_sha256=sha((ROOT/'test_language_monitor_queue_stop.c').read_bytes()),
        original_vendor_execution=False,pe_executions=0,physical_printing=False,driver_complete=False)
    (HERE/'queue-stop-proof.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(result=result['result'],fixed_runs=20)))
if __name__=='__main__':main()
