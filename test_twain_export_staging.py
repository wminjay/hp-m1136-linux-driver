"""INFO retains masters, invalid headers never consume, final pixels stay frozen."""
from pathlib import Path
import json,shutil,subprocess,tempfile,unittest
from test_capture_win32 import STEMS
from test_twain_preview_transfer import check_pixels,references
ROOT=Path(__file__).resolve().parent
CASES=tuple((mode,str(pixel),str(method)) for mode in ('normal','alloc') for pixel in range(4) for method in range(3))
CASES+=tuple(('clear-fail',str(pixel),'2') for pixel in range(4))
def corpus():
    rows=json.loads((ROOT/'analysis/reimplementation/twain-export-staging/original-export.json').read_bytes())['rows']
    rows=[r for r in rows if r['dat']==0x103 and (not r['present'] or r['length']<16384 or r['length']>0x7fffffff)]
    assert len(rows)==300 and sum(r['cancel'] for r in rows)==12
    data=''.join(' '.join(map(str,(r['state'],r['queued'],r['active'],r['length'],r['present'],r['cancel'])))+'\n' for r in rows).encode()
    wanted=[(r['return_code'],r['condition'],r['next_state'],r['remaining'],int(bool(r['active_after']))) for r in rows]
    return data,wanted
def verify(binary):
    data,wanted=corpus();r=subprocess.run([str(binary),'--invalid'],input=data,capture_output=True,timeout=30)
    assert not r.returncode and not r.stderr,r.stderr.decode()
    assert [tuple(map(int,line.split())) for line in r.stdout.splitlines()]==wanted
    gold=references()
    for case in CASES:
        r=subprocess.run([str(binary),*case],capture_output=True,timeout=45)
        assert not r.returncode and not r.stderr,(case,r.stderr.decode())
        if case[0]!='clear-fail':check_pixels(r.stdout,int(case[1]),int(case[2]),'normal',gold)
        else:assert not r.stdout
class ExportStaging(unittest.TestCase):
    def run_build(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-export-staging-') as td:
            native=ROOT/'driver_reimplementation/native';binary=Path(td)/'test'
            r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-DSW_TEST_API','-pthread',*flags,
                 '-I'+str(native),*[str(native/(n+'.c')) for n in STEMS],str(ROOT/'test_twain_export_staging.c'),'-o',str(binary)],capture_output=True,timeout=90)
            self.assertEqual(r.returncode,0,r.stderr.decode());verify(binary)
    def test_optimized(self):self.run_build(['-O2'])
    def test_sanitizers(self):self.run_build(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
