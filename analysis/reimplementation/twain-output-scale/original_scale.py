"""Execute original ApplyScaling; dimensions, logger, storage and Size are fixtures.

The original x87 factor, tolerance branch and rounding helper execute. Size
records its arguments and reports success; this does not execute SDK pixels,
Windows, USB, the disk conversion branch, or the complete CImageEdits::Apply.
"""
from pathlib import Path
import hashlib,struct
import pefile,unicorn
from unicorn import x86_const as X
ROOT=Path(__file__).resolve().parents[3]
class Scale:
    def __init__(self):
        raw=(ROOT/'extracted/catalog/English/ScanDriver/M1130.ds').read_bytes()
        self.sha=hashlib.sha256(raw).hexdigest();assert self.sha=='da1d5d74d3bde07df85f4fe6792520712b8414766aed06e982914663d4671253'
        p=pefile.PE(data=raw);self.end=0x10000000+p.OPTIONAL_HEADER.SizeOfImage
        self.mu=m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32)
        m.mem_map(0x10000000,(p.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(0x10000000,p.get_memory_mapped_image())
        m.mem_map(0x20000000,0x20000);m.mem_map(0x30000000,4096)
        for at,callback in ((0x10055334,0x30000100),(0x10055358,0x30000110),(0x10055348,0x30000120),(0x1005534c,0x30000130)):
            m.mem_write(at,struct.pack('<I',callback))
        m.mem_write(0x20010000,struct.pack('<I',0x20011000));m.mem_write(0x20011134,struct.pack('<I',0x30000140))
        m.hook_add(unicorn.UC_HOOK_CODE,self.hook)
    def hook(self,m,a,size,_):
        sp=m.reg_read(X.UC_X86_REG_ESP)
        def ret(value,pop=0):
            target=struct.unpack('<I',m.mem_read(sp,4))[0];m.reg_write(X.UC_X86_REG_EAX,value&0xffffffff);m.reg_write(X.UC_X86_REG_ESP,sp+4+pop);m.reg_write(X.UC_X86_REG_EIP,target)
        if a in (0x1001bd10,0x10023f80):ret(0)
        elif a in (0x30000100,0x30000110,0x30000120,0x30000130):
            assert m.reg_read(X.UC_X86_REG_ECX)==0x20010000
            ret({0x30000100:self.source_dpi,0x30000110:0,0x30000120:self.height,0x30000130:self.width}[a])
        elif a==0x30000140:
            assert m.reg_read(X.UC_X86_REG_ECX)==0x20010000
            w,h,flags=struct.unpack('<3I',m.mem_read(sp+4,12));assert flags==4
            self.sizes.append((w,h,flags));ret(1,12)
        else:assert 0x10000000<=a<self.end,hex(a)
    def extent(self,width,height,source_dpi,output_dpi,percent):
        self.width,self.height,self.source_dpi=width,height,source_dpi;self.sizes=[];m=self.mu;sp=0x20008000
        m.mem_write(sp-256,bytes(512));m.mem_write(sp,struct.pack('<IIid',0x30000000,0x20010000,percent,float(output_dpi)))
        guards=((X.UC_X86_REG_EBX,0x13572468),(X.UC_X86_REG_EBP,0x24681357),(X.UC_X86_REG_ESI,0x35792468),(X.UC_X86_REG_EDI,0x46813579))
        for reg,n in (*guards,(X.UC_X86_REG_ESP,sp),(X.UC_X86_REG_FPCW,0x27f),(X.UC_X86_REG_FPSW,0),(X.UC_X86_REG_FPTAG,0xffff),(X.UC_X86_REG_EFLAGS,2)):m.reg_write(reg,n)
        m.emu_start(0x10007480,0x30000000,count=20000,timeout=1000000)
        assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==sp+20
        assert all(m.reg_read(reg)==n for reg,n in guards) and m.reg_read(X.UC_X86_REG_FPCW)==0x27f
        assert m.reg_read(X.UC_X86_REG_EAX)&255==1 and len(self.sizes)<=1
        return (1,*self.sizes[0][:2]) if self.sizes else (0,width,height)
if __name__=='__main__':
    probe=Scale()
    for inputs in ((3,2,1200,2400,50),(13,17,150,150,50),(65535,1,1000,999,100),(65535,1,1000,1001,100)):
        print(inputs,probe.extent(*inputs))
