"""Finite multi-page ownership through the public TWAIN transfer entry points."""
from pathlib import Path
import json,shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
CASES=('matrix','reject','dirty','duplicate','snapshot','fail-first','fail-third','cancel','end-before-start','disable','partial-reset','alias-next','close')
class Pending(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-pending-') as td:
            n=ROOT/'driver_reimplementation/native';binary=Path(td)/'test'
            r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-pthread',*flags,'-I'+str(n),*[str(n/(s+'.c')) for s in ('twain_core','twain_scan_settings','twain_dib','twain_file')],str(ROOT/'test_twain_pending.c'),'-o',str(binary)],capture_output=True,timeout=60)
            self.assertEqual(r.returncode,0,r.stderr.decode(errors='replace'))
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=45)
                    self.assertEqual(r.returncode,0,r.stderr.decode(errors='replace'))
                    self.assertEqual(r.stdout,(case+' pending transfer ownership passed; synthetic pages only\n').encode());self.assertFalse(r.stderr)
            reference=json.loads((ROOT/'analysis/reimplementation/scan-pending-transfers/original-reference.json').read_bytes())
            rows=[]
            for row in reference['GET']:
                if row['state'] in (4,5,6,7) and row['thread']==0:
                    expected=(row['return_code'],row['condition'],int.from_bytes(bytes.fromhex(row['pending_bytes'])[:2],'little'),row['state'],0xa5a5a5a5,0)
                    rows.append(((1,row['state'],row['count'],row['preview_done_flag'],0),expected))
            for row in reference['rows']:
                if row['state'] in (6,7) and not row['cancel'] and not row['receiving'] and not row['live'] and (row['op']=='ENDXFER' or not row['active']):
                    msg=0x701 if row['op']=='ENDXFER' else 7
                    expected=(row['return_code'],row['condition'],row['output_count'],row['next_state'],0xa5a5a5a5,len(row['released']))
                    rows.append(((msg,row['state'],row['queued'],1,row['active']),expected))
            self.assertEqual(len(rows),42)
            r=subprocess.run([str(binary),'reference'],input=''.join(' '.join(map(str,args))+'\n' for args,_ in rows).encode(),capture_output=True,timeout=30)
            self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            actual=[tuple(map(int,line.split())) for line in r.stdout.splitlines()]
            self.assertEqual(actual,[expected for _,expected in rows])
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
