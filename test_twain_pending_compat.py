"""Original pending Count/state decisions and retained RESET ownership."""
from pathlib import Path
import json,shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
STEMS=('twain_core','twain_scan_settings','twain_dib','twain_file')
def corpus():
    data=json.loads((ROOT/'analysis/reimplementation/twain-pending-compat/original-pending.json').read_bytes())
    rows=[r for r in data['rows'] if not (r['msg']==1 and r['active'])]
    # The original resident export is distinct from the producer's first page
    # already prefetched into Source. GET+active is observed but not projected
    # onto that different staging representation by this matrix.
    args=[];wanted=[]
    for r in rows:
        args.append(' '.join(map(str,(r['msg'],r['state'],r['queued'],r['flag'],r['active'],r['input_count']))))
        order=[4 if n==0x2005f000 else 1+(n-0x20050000)//0x1000 for n in r['released']]
        deferred=int(r['msg']==7 and r['state'] in (6,7) and r['active'])
        wanted.append((r['return_code'],r['condition'],r['output_count'],r['next_state'],0xa5a5a5a5,len(order),deferred,*order))
    assert len(rows)==720
    return ('\n'.join(args)+'\n').encode(),wanted
def check(binary):
    data,wanted=corpus();r=subprocess.run([str(binary),'matrix'],input=data,capture_output=True,timeout=30)
    assert not r.returncode and not r.stderr,r.stderr.decode()
    got=[tuple(map(int,line.split())) for line in r.stdout.splitlines()]
    assert got==wanted,next(((i,a,b) for i,(a,b) in enumerate(zip(got,wanted)) if a!=b),('rows',len(got),len(wanted)))
    r=subprocess.run([str(binary),'lifecycle'],capture_output=True,timeout=30)
    assert not r.returncode and not r.stderr,r.stderr.decode()
    assert r.stdout==b'24 retained RESET lifecycle cases passed\n'
class PendingCompat(unittest.TestCase):
    def run_build(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-pending-compat-') as folder:
            native=ROOT/'driver_reimplementation/native';binary=Path(folder)/'test'
            r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror',*flags,'-I'+str(native),
                 *[str(native/(s+'.c')) for s in STEMS],str(ROOT/'test_twain_pending_compat.c'),'-o',str(binary)],capture_output=True,timeout=60)
            self.assertEqual(r.returncode,0,r.stderr.decode());check(binary)
    def test_optimized(self):self.run_build(['-O2'])
    def test_sanitizers(self):self.run_build(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
