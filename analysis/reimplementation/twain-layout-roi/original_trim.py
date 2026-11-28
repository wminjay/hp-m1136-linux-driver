"""Execute actual Ltwvc Trim overloads and ltkrn clipping before bitmap copy.

Dictionary membership is explicitly absent, RecordError is a recorder, and
CopyBitmapRect is a success recorder. No bitmap allocation or pixel-copy claim.
"""
from pathlib import Path
import hashlib,json,struct
import pefile,unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
class Machine:
    def __init__(self,path,sha):
        raw=Path(path).read_bytes();self.sha=hashlib.sha256(raw).hexdigest();assert self.sha==sha
        pe=pefile.PE(data=raw);self.mu=m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32)
        self.end=0x10000000+pe.OPTIONAL_HEADER.SizeOfImage
        m.mem_map(0x10000000,(pe.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(0x10000000,pe.get_memory_mapped_image())
        m.mem_map(0x20000000,0x80000);m.mem_map(0x30000000,0x10000);m.hook_add(unicorn.UC_HOOK_CODE,self.hook)
    def returned(self,value=0,pop=0):
        m=self.mu;sp=m.reg_read(X.UC_X86_REG_ESP);target=struct.unpack('<I',m.mem_read(sp,4))[0]
        m.reg_write(X.UC_X86_REG_EAX,value&0xffffffff);m.reg_write(X.UC_X86_REG_ESP,sp+4+pop);m.reg_write(X.UC_X86_REG_EIP,target)
    def run(self,address,args,this=None,pop=0):
        m=self.mu;sp=0x20008000;m.mem_write(sp,struct.pack('<'+'I'*(len(args)+1),0x30000000,*[v&0xffffffff for v in args]))
        saved=(X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI)
        for r in saved:m.reg_write(r,0x51515151)
        for r,v in ((X.UC_X86_REG_ESP,sp),(X.UC_X86_REG_FPCW,0x27f),(X.UC_X86_REG_FPSW,0),(X.UC_X86_REG_FPTAG,0xffff)):
            m.reg_write(r,v)
        if this is not None:m.reg_write(X.UC_X86_REG_ECX,this)
        m.emu_start(address,0x30000000,count=100000,timeout=1000000)
        assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==sp+4+pop
        assert all(m.reg_read(r)==0x51515151 for r in saved)
        result=m.reg_read(X.UC_X86_REG_EAX);return result if result<0x80000000 else result-0x100000000
class Kernel(Machine):
    def __init__(self):super().__init__(ROOT/'extracted/support/ltkrn15u.dll','4eed2333beb66899129f23843c7fd95adc6360b5b9aeabab9730e588c5467c5b')
    def hook(self,m,a,n,context):
        assert 0x10000000<=a<self.end
        if a==0x1000a270:
            sp=m.reg_read(X.UC_X86_REG_ESP);dest,source,size,left,top,width,height=struct.unpack('<7I',m.mem_read(sp+4,28))
            assert dest==0 and source==0x20010000 and size==0xa8
            self.clip=(left,top,width,height);self.returned(1,28)
    def trim(self,args,width,height):
        m=self.mu;m.mem_write(0x20010000,bytes(0xa8));m.mem_write(0x20010000,struct.pack('<I',0xa8));m.mem_write(0x2001000c,struct.pack('<2i',width,height));m.mem_write(0x20010024,b'\x01')
        self.clip=None;result=self.run(0x1000a440,(0x20010000,*args),pop=20);return result,self.clip
class Wrapper(Machine):
    def __init__(self):
        self.kernel=Kernel();super().__init__(ROOT/'extracted/support/Ltwvc15u.dll','8a58f8418efb2fa50b34172e243fd023fe540ea3dd3f9fde05424916ba3fb449')
    def hook(self,m,a,n,context):
        sp=m.reg_read(X.UC_X86_REG_ESP)
        if a==0x10018fa0:
            self.errors.append(struct.unpack('<i',m.mem_read(sp+4,4))[0]);self.returned();return
        if a==0x1004f770:self.returned(0,4);return
        if a==0x30000100:
            bitmap,*args=struct.unpack('<5i',m.mem_read(sp+4,20));assert bitmap==0x20020000
            self.arguments=tuple(args);result,self.clip=self.kernel.trim(args,self.width,self.height);self.returned(result,20);return
        assert 0x10000000<=a<self.end,hex(a)
    def trim(self,rect,width,height):
        m=self.mu;self.width,self.height=width,height;self.arguments=self.clip=None;self.errors=[]
        m.mem_write(0x20010000,bytes(0x400));m.mem_write(0x20010000,struct.pack('<I',0x20011000));m.mem_write(0x2001114c,struct.pack('<I',0x1001e850))
        m.mem_write(0x200102f8,b'\x01');m.mem_write(0x2001037c,struct.pack('<I',0x20020000));m.mem_write(0x20012000,struct.pack('<4i',*rect));m.mem_write(0x102097b8,struct.pack('<I',0x30000100))
        result=self.run(0x1001e9d0,(0x20012000,),this=0x20010000,pop=4)
        return dict(result=result,kernel_arguments=self.arguments,copy_rectangle=self.clip,recorded_errors=self.errors)
def main():
    rows=json.loads((HERE/'crop-cases.json').read_bytes());gold=(HERE/'original-crop-vectors.bin').read_bytes();o=Wrapper();out=[]
    for r in rows:
        rect=struct.unpack_from('<4i',gold,r['offset']);out.append(dict(input=r,pixel_rect=rect,observed=o.trim(rect,r['width'],r['height'])))
    result=dict(result='PASS-original-SDK-Trim-overloads-and-kernel-clipping-boundary',wrapper_sha256=o.sha,kernel_sha256=o.kernel.sha,cases=len(out),wrapper_rejections=sum(r['observed']['result']==-2002 for r in out),kernel_calls=sum(r['observed']['kernel_arguments'] is not None for r in out),copy_calls=sum(r['observed']['copy_rectangle'] is not None for r in out),pixels_copied=False,original_BitmapDictionary_and_RecordError_are_fixtures=True,original_CopyBitmapRect_is_success_fixture=True,Windows_execution=False,USB_opened=False,driver_complete=False)
    (HERE/'SDK-trim-cases.json').write_text(json.dumps(out,separators=(',',':'))+'\n');(HERE/'SDK-trim-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
