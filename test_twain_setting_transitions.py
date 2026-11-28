"""Actual original setting transitions and guarded Win32 UI/Accept workflows."""
from pathlib import Path
import itertools,json,shutil,struct,subprocess,tempfile,unittest
from test_capture_win32 import STEMS
from test_twain_preview_transfer import references,check_pixels
ROOT=Path(__file__).resolve().parent
CASES=tuple(('format',str(old),str(target),str(shared),str(paper),str(reply),str(present))
    for old,target,shared,paper,reply,present in itertools.product(range(4),range(4),range(2),range(2),range(3),range(2)))
CASES+=tuple(('dpi','2',str(target),str(shared),str(paper),str(reply),str(present))
    for target,shared,paper,reply,present in itertools.product(range(11),range(2),range(2),range(3),range(2)))
CASES+=tuple((mode,str(pixel),str(method),'1','1','1','1')
    for mode,pixel,method in itertools.product(('accept','accept-edited'),range(4),range(3)))
CASES+=tuple(('accept','1','2',str(shared),str(paper),'1',str(present))
    for shared,paper,present in itertools.product(range(2),range(2),range(2)) if not (shared and paper and present))
CASES+=(('sequence','1','0','1','1','1','1'),('master-free','1','2','1','1','1','1'),('modal-destroy','1','2','1','1','1','1'))
CASES+=tuple(('change-accept',str(old),str(target),str(method),'1','1','1') for old,target,method in itertools.product(range(4),range(4),range(3)))
CASES+=tuple(('change-inverted','2',str(target),str(method),'1','1','1') for target,method in itertools.product((0,1),range(3)))
CASES+=(('reopen','1','0','1','1','1','1'),)
def shared_references(gold):
    out={}
    for key,pages in gold.items():
        rows=[]
        for fields,palette,pixels in pages:
            fields=list(fields);fields[7]=fields[8]=300;rows.append((fields,palette,pixels))
        out[key]=rows
    return out
def converted_references(gold,inverted):
    out=gold.copy();rows=json.loads((ROOT/'analysis/reimplementation/twain-setting-transitions/original-retained-conversion.json').read_bytes())['synthetic_pages']
    for pixel,method in itertools.product((0,1),range(3)):
        pages=[]
        for index in range(3):
            r=next(r for r in rows if r['index']==index and r['invert']==int(inverted and index==2))
            fields=list(gold[pixel,method,0][index][0]);fields[5]=r['width'] if pixel else r['BW_stride'];data=bytes.fromhex(r['gray'] if pixel else r['BW']);fields[6]=len(data);fields[10]=0
            pages.append((fields,b'',data))
        out[pixel,method,0]=pages
    return out
def policy_corpus():
    v=json.loads((ROOT/'analysis/reimplementation/twain-setting-transitions/original-transitions.json').read_bytes())
    data=bytearray(struct.pack('<I',len(v['formats'])+len(v['resolutions'])));expected=bytearray()
    ids={'rgb':0x8016,'gray':0x801a,'indexed':0x8017,'none':0x8016}
    for row in v['formats']:
        data.extend(struct.pack('<8I',0,row['old'],row['target'],ids[row['image']],row['source'],row['paper'],row['reply'],0 if row['image']=='none' else 2))
        records=row['records'][0];enabled=sum(bit<<i for i,bit in enumerate(row['enabled']))
        expected.extend(struct.pack('<5I',row['accepted'],'prompt' in row['effects'],row['remaining'],enabled,len(records)))
        expected.extend(b''.join(struct.pack('<Ii',*r) for r in records))
    for row in v['resolutions']:
        data.extend(struct.pack('<8I',1,2,row['target'],row['current'] or 19200,row['source'],row['paper'],row['reply'],2 if row['current'] else 0))
        expected.extend(struct.pack('<5I','restore-dpi' not in row['effects'],'prompt' in row['effects'],row['remaining'],0,0))
    return bytes(data),bytes(expected)
class SettingTransitions(unittest.TestCase):
    def check(self,flags):
        data,wanted=policy_corpus();gold=references();shared_gold=shared_references(gold)
        # Unit scale ratios preserve frozen pixels when both source/output
        # resolutions change from150 to300; expected metadata changes only.
        converted=converted_references(shared_gold,False);inverted=converted_references(shared_gold,True)
        with tempfile.TemporaryDirectory(prefix='m1136-setting-transitions-') as tmp:
            native=ROOT/'driver_reimplementation/native';binary=Path(tmp)/'test'
            args=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-DSW_TEST_API','-pthread',*flags,'-I'+str(native),*[str(native/(s+'.c')) for s in STEMS],str(ROOT/'test_twain_setting_transitions.c'),'-o',str(binary)]
            r=subprocess.run(args,capture_output=True,timeout=90);self.assertEqual(r.returncode,0,r.stderr.decode())
            r=subprocess.run([str(binary),'--policy'],input=data,capture_output=True,timeout=30)
            self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,wanted)
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),*case],capture_output=True,timeout=45)
                    self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
                    if case[0] in ('accept','accept-edited') and case[3:5]==('1','1') and case[6]=='1':
                        check_pixels(r.stdout,int(case[1]),int(case[2]),'edited' if case[0]=='accept-edited' else 'normal',shared_gold)
                    elif case[0] in ('change-accept','change-inverted'):
                        expected=inverted if case[0]=='change-inverted' else converted if int(case[1])>=2 and int(case[2])<=1 else shared_gold
                        check_pixels(r.stdout,int(case[2]),int(case[3]),'normal',expected)
                    else:self.assertFalse(r.stdout)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
