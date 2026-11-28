"""Raw streaming receive loop against original method callback observations."""
from pathlib import Path
import json,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
MESSAGE=b'216 native stream flows and15 failure/counter/empty groups passed; synthetic frames only\n'
def original_vectors():
    source=json.loads((ROOT/'analysis/reimplementation/scan-pending-transfers/original-scan-stream.json').read_bytes())
    assert source['cases']==36 and source['DS_sha256']=='da1d5d74d3bde07df85f4fe6792520712b8414766aed06e982914663d4671253'
    rows=[]
    for r in source['rows']:
        ops=[];pages=[];sheet=-1;sheet_page=0;data=bytearray();header=None
        for c in r['callbacks']:
            kind=c['callback']
            if kind==8:header=c['header'];data=bytearray()
            elif kind==9:data.extend(bytes.fromhex(c['data']))
            else:
                ops.append((9,10,11,14,24,13,12)[kind])
                if kind==1:sheet+=1;sheet_page=0
                if kind==3:
                    assert header and len(data)%header[5]==0
                    width,stride=header[4:6];height=len(data)//stride;pixels=b''.join(data[y*stride:y*stride+width] for y in range(height))
                    pages.append(struct.pack('<10I',len(pages),sheet,sheet_page,width,height,stride,1,150,len(data),len(pixels))+data+pixels);sheet_page+=1
        wanted=struct.pack('<I',len(ops))+struct.pack('<'+'I'*len(ops),*ops)+struct.pack('<I',len(pages))+b''.join(pages)
        rows.append(((r['sheets'],r['pages_per_sheet'],r['explicit_NewPage']),wanted))
    return rows
class Stream(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-stream-') as td:
            n=ROOT/'driver_reimplementation/native';binary=Path(td)/'test'
            r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror',*flags,'-I'+str(n),str(n/'scanner_acquire.c'),str(ROOT/'test_scanner_stream.c'),'-o',str(binary)],capture_output=True,timeout=60)
            self.assertEqual(r.returncode,0,r.stderr.decode())
            r=subprocess.run([str(binary)],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertEqual(r.stdout,MESSAGE);self.assertFalse(r.stderr)
            for args,wanted in original_vectors():
                with self.subTest(args=args):
                    r=subprocess.run([str(binary),'--vectors',*map(str,args)],capture_output=True,timeout=15)
                    self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,wanted)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
