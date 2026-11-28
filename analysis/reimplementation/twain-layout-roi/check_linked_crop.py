"""Link original DS CropImage to original SDK Trim arithmetic and error flow."""
from pathlib import Path
import collections,json,struct
from unicorn import x86_const as X
from original_roi import Original
from original_trim import Wrapper
HERE=Path(__file__).resolve().parent
class Linked(Original):
    def __init__(self):self.sdk=Wrapper();self.sdk_result=None;super().__init__()
    def hook(self,m,address,count,context):
        if self.mode=='crop' and address==0x30000900:
            assert m.reg_read(X.UC_X86_REG_ECX)==0x20040000
            sp=m.reg_read(X.UC_X86_REG_ESP);target=struct.unpack('<I',m.mem_read(sp+4,4))[0]
            self.trim=tuple(struct.unpack('<4i',m.mem_read(target,16)));self.sdk_result=self.sdk.trim(self.trim,self.width,self.height)
            self.returned(self.sdk_result['result'],4);return
        super().hook(m,address,count,context)
def main():
    o=Linked();cases=json.loads((HERE/'crop-cases.json').read_bytes());gold=(HERE/'original-crop-vectors.bin').read_bytes();rows=[]
    for case in cases:
        o.sdk_result=None;r=o.crop(case['rect'],case['width'],case['height'],case['dpi'],case['units'])
        expected=struct.unpack_from('<4i',gold,case['offset']);assert r['rect']==expected
        assert r['accepted']==int(o.sdk_result is None or o.sdk_result['result']==1)
        assert r['condition']==(0 if r['accepted'] else 1)
        rows.append(dict(input=case,DS=r,SDK=o.sdk_result))
    result=dict(result='PASS-linked-original-DS-crop-and-SDK-Trim-coordinate-error-flow',cases=len(rows),DS_accepted=sum(r['DS']['accepted'] for r in rows),DS_rejected=sum(not r['DS']['accepted'] for r in rows),SDK_results=dict(collections.Counter(r['SDK']['result'] for r in rows if r['SDK'] is not None)),DS_sha256=o.sha,wrapper_sha256=o.sdk.sha,kernel_sha256=o.sdk.kernel.sha,SDK_CopyBitmapRect_success_fixture=True,original_SDK_pixel_copy_executed=False,original_full_SDK_ABI_verified=False,Windows_execution=False,USB_opened=False,driver_complete=False)
    (HERE/'linked-crop-cases.json').write_text(json.dumps(rows,separators=(',',':'))+'\n');(HERE/'linked-crop-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
