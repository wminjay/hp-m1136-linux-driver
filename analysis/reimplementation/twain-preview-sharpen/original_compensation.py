"""Actual original preview parameter branch and sqrt/ftol, dimension fixture."""
from pathlib import Path
import hashlib,struct
import pefile,unicorn
from unicorn import x86_const as X
ROOT=Path(__file__).resolve().parents[3]
class Compensation:
    def __init__(self):
        raw=(ROOT/'extracted/catalog/English/ScanDriver/M1130.ds').read_bytes();assert hashlib.sha256(raw).hexdigest()=='da1d5d74d3bde07df85f4fe6792520712b8414766aed06e982914663d4671253';p=pefile.PE(data=raw);self.end=0x10000000+p.OPTIONAL_HEADER.SizeOfImage
        self.mu=m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32);m.mem_map(0x10000000,(p.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(0x10000000,p.get_memory_mapped_image());m.mem_map(0x20000000,0x20000);m.mem_map(0x30000000,4096);m.mem_write(0x10055348,struct.pack('<I',0x30000100));m.hook_add(unicorn.UC_HOOK_CODE,self.hook);self.calls=0
    def hook(self,m,a,size,_):
        if a==0x30000100:
            p=m.reg_read(X.UC_X86_REG_ECX);assert p in (0x20012000,0x20013000);sp=m.reg_read(X.UC_X86_REG_ESP);target=struct.unpack('<I',m.mem_read(sp,4))[0];m.reg_write(X.UC_X86_REG_EAX,self.height if p==0x20012000 else self.master);m.reg_write(X.UC_X86_REG_ESP,sp+4);m.reg_write(X.UC_X86_REG_EIP,target)
        else:assert 0x10000000<=a<self.end,hex(a)
    def level(self,value,height,master,pixel):
        self.height,self.master=height,master;m=self.mu;sp=0x20008000;m.mem_write(sp-256,bytes(512));m.mem_write(sp+0x24,struct.pack('<2I',1,0x20013000 if master else 0));m.mem_write(0x20011000,struct.pack('<Ii',3,value));m.mem_write(0x1007a514,struct.pack('<H',pixel))
        for reg,n in ((X.UC_X86_REG_ESP,sp),(X.UC_X86_REG_ESI,0x20012000),(X.UC_X86_REG_EDI,0x20011000),(X.UC_X86_REG_EBX,0x30000100),(X.UC_X86_REG_FPCW,0x27f),(X.UC_X86_REG_FPSW,0),(X.UC_X86_REG_FPTAG,0xffff),(X.UC_X86_REG_EFLAGS,2)):m.reg_write(reg,n)
        m.emu_start(0x10007aa0,0x10007b10,count=100000,timeout=1000000);assert m.reg_read(X.UC_X86_REG_EIP)==0x10007b10 and m.reg_read(X.UC_X86_REG_ESP)==sp and m.reg_read(X.UC_X86_REG_ESI)==0x20012000;actual=m.reg_read(X.UC_X86_REG_EDI);self.calls+=1;return actual-(1<<32) if actual>=1<<31 else actual
