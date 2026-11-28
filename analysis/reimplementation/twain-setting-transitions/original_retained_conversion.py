"""Original final Apply operation order plus SDK RGB-to-gray row references.

SDK virtuals, channel/index/BW/scaling entry points and threshold arithmetic
inside the Apply-order probe are recording fixtures. Actual Apply/getters run.
A separate original SDK row converter and DS threshold arithmetic execute for
synthetic retained-page expected bytes. No whole SDK pipeline/OS/device claim.
"""
from pathlib import Path
import importlib.util,itertools,json,struct,sys
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.dont_write_bytecode=True
s=importlib.util.spec_from_file_location('retained_transition_original',HERE/'original_transitions.py');base=importlib.util.module_from_spec(s);s.loader.exec_module(base)
class Original(base.Original):
    def hook(self,m,a,n,c):
        if self.applying:
            sp=m.reg_read(X.UC_X86_REG_ESP);arg=lambda n:struct.unpack('<I',m.mem_read(sp+4*n,4))[0]
            if a==0x30000c00:self.operations.append(['invert']);self.returned(1);return
            if a==0x30000c10:self.returned(self.gray);return
            if a==0x30000c20:self.operations.append(['gray']);self.gray=1;assert arg(1)==8;self.returned(1,4);return
            if a==0x10007070:self.operations.append(['channels',arg(2),arg(3),arg(4)]);self.returned(1,16);return
            if a==0x10006f70:self.operations.append(['indexed']);self.returned(1,8);return
            if a==0x100233e0:self.returned(128);return
            if a==0x10026b80:self.operations.append(['bw',arg(2),arg(3)&255,arg(4)&255]);self.returned(1);return
            if a==0x10007270:self.operations.append(['brightness',arg(2)]);self.returned(1,8);return
            if a==0x10007480:self.operations.append(['scale']);self.returned(1,16);return
        super().hook(m,a,n,c)
    def observe(self,pixel,invert,gray,preview):
        self.seed(2,'rgb',1,1,1,300);self.applying=True;self.operations=[];self.gray=gray;m=self.mu
        m.mem_write(self.banks[1]+8,struct.pack('<I',int(bool(invert))));m.mem_write(self.storage[1],struct.pack('<Ii',0,invert))
        for offset,target in ((0x298,0x30000c00),(0x114,0x30000c10),(0x10c,0x30000c20)):m.mem_write(0x20030000+offset,struct.pack('<I',target))
        m.mem_write(0x1007a514,struct.pack('<H',pixel));m.mem_write(0x1007a538,struct.pack('<H',300));m.mem_write(0x1007dde1,b'\1');m.mem_write(0x1007dde2,b'\0')
        self.invoke(0x10007720,(0x20050000,0,preview,0),this=self.banks[1],pop=16);self.applying=False
        expected=[]
        if invert:expected.append(['invert'])
        if pixel>=2:expected.append(['channels',0,0,0])
        if pixel==3:expected.append(['indexed'])
        if pixel==0:expected.append(['bw',127,0 if preview else 1,invert if preview else 0])
        else:
            if pixel==1 and not gray:expected.append(['gray'])
            expected.append(['brightness',0])
        if not preview:expected.append(['scale'])
        assert self.operations==expected,(pixel,invert,gray,preview,self.operations,expected)
        return dict(pixel=pixel,invert=invert,input_gray=gray,preview=preview,operations=self.operations)
    def __init__(self):self.applying=False;super().__init__()
def main():
    path=HERE/'original-retained-conversion.json';assert not path.exists();o=Original();operations=[o.observe(*v) for v in itertools.product(range(4),(0,1),(0,1),(0,1))]
    source=HERE.parent/'twain-live-preview/verify_original.py';sp=importlib.util.spec_from_file_location('retained_sdk_reference',source);sdk=importlib.util.module_from_spec(sp);sp.loader.exec_module(sdk)
    conversion=sdk.conversion.Reference();arithmetic=sdk.brightness.Arithmetic('extracted/catalog/English/ScanDriver/M1130.ds',[(0x100233e0,0x1002342c),(0x1003a920,0x1003a9cb)])
    threshold=255-arithmetic.interpolate(0,0,255,0x27f);assert threshold==127;pages=[]
    for index,invert in itertools.product(range(3),(0,1)):
        w,h=3+index,2+index;raw=bytes((index*53+x*31+y*79+c*47)&255 for y in range(h) for x in range(w) for c in range(3));effective=bytes(255-v for v in raw) if invert else raw
        bgr=bytes(v for i in range(w*h) for v in effective[3*i:3*i+3][::-1])
        gray=b''.join(conversion.convert(bgr[y*w*3:(y+1)*w*3],w,24,0) for y in range(h))
        stride=((w+31)//32)*4;bw=bytearray(stride*h)
        for y in range(h):
            for x in range(w):
                if gray[y*w+x]>=threshold:bw[y*stride+x//8]|=128>>(x&7)
        pages.append(dict(index=index,width=w,height=h,invert=invert,RGB=raw.hex(),gray=gray.hex(),BW=bytes(bw).hex(),BW_stride=stride,threshold=threshold))
    import hashlib
    result=dict(result='PASS-original-Apply-order-and-composed-SDK-retained-format-reference',DS_sha256=o.sha,Apply_cases=len(operations),operations=operations,synthetic_pages=pages,SDK_kernel_sha256=hashlib.sha256((ROOT/'extracted/support/ltkrn15u.dll').read_bytes()).hexdigest(),recorded_Apply_callees_are_fixtures=True,actual_SDK_row_conversion_and_DS_threshold_arithmetic=True,whole_final_pipeline_executed=False,Windows_execution=False,USB_opened=False,driver_complete=False)
    path.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('operations','synthetic_pages')},indent=2))
if __name__=='__main__':main()
