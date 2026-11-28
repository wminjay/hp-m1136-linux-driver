"""Public transfers from actual retained UI masters; no scanner rescan."""
from pathlib import Path
import hashlib
import json
import shutil
import struct
import subprocess
import tempfile
import unittest
from test_capture_win32 import STEMS
ROOT=Path(__file__).resolve().parent
CASES=tuple((mode,str(pixel),str(method)) for mode in ('normal','edited') for pixel in range(4) for method in range(3))
CASES+=tuple((mode,str(pixel),'2') for mode in ('reset-before','reset-queued','end-before','reset-active','cancel','alloc','master-free','release-free') for pixel in range(4))
CASES+=tuple(('crop',str(pixel),str(method)) for pixel in (1,2) for method in range(3))
def references():
    folder=ROOT/'analysis/reimplementation/scan-live-provider'
    gold=(folder/'legacy-provider-references.bin').read_bytes();out={}
    for row in json.loads((folder/'legacy-provider-references.json').read_bytes())['rows']:
        data=gold[row['offset']:row['offset']+row['bytes']]
        assert hashlib.sha256(data).hexdigest()==row['sha256']
        count,=struct.unpack_from('<I',data);offset=4;pages=[]
        for _ in range(count):
            fields=struct.unpack_from('<11I',data,offset);offset+=44
            size,colors=fields[6],fields[10];palette=data[offset:offset+4*colors];offset+=4*colors
            pixels=data[offset:offset+size];offset+=size;pages.append((fields,palette,pixels))
        assert offset==len(data);out[tuple(row['parameters'])]=pages
    return out
def logical_rows(data,width,height,stride,pixel):
    n=(width+7)//8 if pixel==0 else width*(3 if pixel==2 else 1)
    return [data[y*stride:y*stride+n] for y in range(height)]
def colors(rows,width,pixel,palette,bgr=False):
    out=bytearray()
    for row in rows:
        for x in range(width):
            if pixel==2:
                value=row[3*x:3*x+3];out.extend(value[::-1] if bgr else value)
            else:
                index=(row[x//8]>>(7-x%8))&1 if pixel==0 else row[x]
                if palette:out.extend(palette[index*4:index*4+3][::-1])
                else:out.extend(bytes([index*255 if pixel==0 else index])*3)
    return bytes(out)
def check_pixels(raw,pixel,method,mode,gold):
    offset=0
    for index in range(3):
        fields=struct.unpack_from('<8I',raw,offset);offset+=32
        w,h,xd,yd,kind,actual_method,stride,size=fields
        payload=raw[offset:offset+size];offset+=size
        variant=1 if mode=='edited' and index in (0,2) else 0
        expected,palette,pixels=gold[pixel,method,variant][index]
        if mode=='crop' and not index:
            expected=list(expected);expected[3]=2;expected[4]=1
            expected[5]=2*(3 if pixel==2 else 1);pixels=pixels[:expected[5]]
        assert (w,h,xd,yd,kind,actual_method)==(expected[3],expected[4],expected[7],expected[8],expected[9],method),(fields,expected)
        rows=logical_rows(pixels,w,h,expected[5],pixel)
        if method==2:
            assert logical_rows(payload,w,h,stride,pixel)==rows,(mode,pixel,method,index)
        else:
            dib=payload[14:] if method==1 else payload
            header,dw,dh,planes,bits=struct.unpack_from('<IiiHH',dib)
            assert header==40 and dw==w and abs(dh)==h and planes==1
            count=struct.unpack_from('<I',dib,32)[0] or (1<<bits if bits<=8 else 0)
            actual_palette=dib[40:40+count*4];actual_stride=((w*bits+31)//32)*4
            actual_pixel=2 if bits==24 else 0 if bits==1 else 3
            actual=logical_rows(dib[40+count*4:],w,h,actual_stride,actual_pixel)
            if dh>0:actual.reverse()
            assert colors(actual,w,actual_pixel,actual_palette,True)==colors(rows,w,pixel,palette),(mode,pixel,method,index)
    assert offset==len(raw)
class PreviewTransfer(unittest.TestCase):
    def check(self,flags):
        gold=references()
        with tempfile.TemporaryDirectory(prefix='m1136-preview-transfer-') as tmp:
            native=ROOT/'driver_reimplementation/native';binary=Path(tmp)/'test'
            r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-DSW_TEST_API','-pthread',*flags,
                '-I'+str(native),*[str(native/(s+'.c')) for s in STEMS],str(ROOT/'test_twain_preview_transfer.c'),'-o',str(binary)],capture_output=True,timeout=90)
            self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),*case],capture_output=True,timeout=45)
                    self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
                    if case[0] in ('normal','edited','alloc','crop'):check_pixels(r.stdout,int(case[1]),int(case[2]),case[0],gold)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
