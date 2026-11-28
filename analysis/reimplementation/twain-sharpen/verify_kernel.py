"""Acquire the original sharpen export's 3x3 kernel construction only.
Allocation, convolution dispatch and free are fixtures. No image processing claim.
"""
from pathlib import Path
import hashlib,json,struct
import pefile,unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
class Original:
    def __init__(self):
        raw=(ROOT/'extracted/support/ltimgefx15u.dll').read_bytes();self.sha=hashlib.sha256(raw).hexdigest();assert self.sha=='0a77dd8b0042c214b923527a7190b14d9f9550172ba497c30882010681223c56';p=pefile.PE(data=raw);m=self.mu=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32);m.mem_map(0x10000000,(p.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(0x10000000,p.get_memory_mapped_image());m.mem_map(0x20000000,0x100000);m.mem_map(0x30000000,4096);m.hook_add(unicorn.UC_HOOK_CODE,self.guard);self.calls=0
    def guard(self,m,a,size,_):
        sp=m.reg_read(X.UC_X86_REG_ESP)
        def args(n):return struct.unpack('<'+'I'*n,m.mem_read(sp+4,4*n))
        def ret(value,pop):
            target=struct.unpack('<I',m.mem_read(sp,4))[0];m.reg_write(X.UC_X86_REG_EAX,value);m.reg_write(X.UC_X86_REG_ESP,sp+4+pop);m.reg_write(X.UC_X86_REG_EIP,target)
        if a==0x1002d0d0:assert args(4)==(52,1,0x25,0x1002ea48);self.allocated+=1;m.mem_write(0x20020000,b'\xa5'*84);ret(0x20020000,16)
        elif a==0x10027e10:
            assert args(2)==(0x20010000,0x20020000) and self.allocated==1 and self.kernel is None;self.kernel=list(struct.unpack('<13i',m.mem_read(0x20020000,52)));assert bytes(m.mem_read(0x20020000+52,32))==b'\xa5'*32;ret(1,8)
        elif a==0x1002d0dc:assert args(3)==(0x20020000,0x3f,0x1002ea48) and self.kernel is not None;self.freed+=1;ret(1,12)
        else:assert 0x10026150<=a<0x100262b3,hex(a)
    def apply(self,level):
        self.kernel=None;self.allocated=self.freed=0;m=self.mu;fields=[0]*42;fields[0]=168;fields[3:7]=[3,3,24,12];fields[9]=1;fields[13]=1;m.mem_write(0x20010000,struct.pack('<42I',*fields));sp=0x20008000;m.mem_write(sp,struct.pack('<3I',0x30000000,0x20010000,level&0xffffffff));m.reg_write(X.UC_X86_REG_ESP,sp);regs=(X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI)
        for r in regs:m.reg_write(r,0x51515151)
        m.emu_start(0x10026150,0x30000000,timeout=1000000,count=10000);assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==sp+12 and all(m.reg_read(r)==0x51515151 for r in regs);code=m.reg_read(X.UC_X86_REG_EAX);assert code==1 and self.allocated==self.freed==(level!=0);self.calls+=1;return self.kernel
def main():
    model=Original();rows=[]
    for level in range(-1000,1001):
        kernel=model.apply(level)
        if level:
            center=(1+71*(level+1000)//999) if level<0 else (9+71*(1000-level)//999);neighbor=1 if level<0 else -1;weights=[neighbor]*9;weights[4]=center;expected=[20,center+8*neighbor,0,3,*weights];assert kernel==expected,(level,kernel,expected)
        else:assert kernel is None
        rows.append(dict(level=level,kernel=kernel))
    data=(json.dumps(rows,indent=2)+'\n').encode();(HERE/'original-kernels.json').write_bytes(data);result=dict(result='PASS-original-sharpen-kernel-construction-only',module_sha256=model.sha,entry='0x10026150',levels=2001,calls=model.calls,kernels=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest()),coefficient_denominator=999,zero_level_skips_allocation_and_convolution=True,allocation_and_convolution_and_free_are_fixtures=True,image_processing_verified=False,implementation_complete=False,Windows_execution=False,USB_opened=False,driver_complete=False);(HERE/'kernel-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
