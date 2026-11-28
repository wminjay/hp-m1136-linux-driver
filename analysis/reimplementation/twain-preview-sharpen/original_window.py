"""Actual SDK ZOOM_FIT branch; Win32 window/state/positive MulDiv fixtures.
Execute SetZoomMode entry through its destination-size decision, stopping
before repaint/centering. No bitmap resampling or original Windows execution.
"""
from pathlib import Path
import hashlib,struct
import pefile,unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
class Zoom:
    def __init__(self):
        raw=(ROOT/'extracted/support/Ltwvc15u.dll').read_bytes();self.sha=hashlib.sha256(raw).hexdigest();assert self.sha=='8a58f8418efb2fa50b34172e243fd023fe540ea3dd3f9fde05424916ba3fb449';p=pefile.PE(data=raw);assert p.OPTIONAL_HEADER.ImageBase==0x10000000
        export=next(s for s in p.DIRECTORY_ENTRY_EXPORT.symbols if s.name==b'?SetZoomMode@LBitmapWindow@@QAEHIH@Z');assert export.address==0x47100
        self.mu=m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32);self.end=0x10000000+p.OPTIONAL_HEADER.SizeOfImage;m.mem_map(0x10000000,(p.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(0x10000000,p.get_memory_mapped_image());m.mem_map(0x20000000,0x20000);m.mem_map(0x30000000,4096)
        for at,callback in ((0x100a72c0,0x30000100),(0x10209294,0x30000110),(0x100a726c,0x30000120),(0x100a70f0,0x30000130)):m.mem_write(at,struct.pack('<I',callback))
        m.hook_add(unicorn.UC_HOOK_CODE,self.hook)
    def hook(self,m,a,size,_):
        sp=m.reg_read(X.UC_X86_REG_ESP)
        def ret(value,pop=0):
            target=struct.unpack('<I',m.mem_read(sp,4))[0];m.reg_write(X.UC_X86_REG_EAX,value&0xffffffff);m.reg_write(X.UC_X86_REG_ESP,sp+4+pop);m.reg_write(X.UC_X86_REG_EIP,target)
        if a==0x10018fa0:ret(1)
        elif a==0x1004a2d0:ret(self.sw)
        elif a==0x1004a3c0:ret(self.sh)
        elif a==0x30000100:ret(1,4)
        elif a==0x30000110:ret(0,8)
        elif a==0x30000120:ret(0,4)
        elif a==0x30000130:
            left,right,denominator=struct.unpack('<3I',m.mem_read(sp+4,12));assert left<=65535 and right<=65535 and 0<denominator<=65535
            self.muldiv.append((left,right,denominator));value=(left*right+denominator//2)//denominator;ret(value if value<=0x7fffffff else -1,12)
        else:assert 0x10000000<=a<self.end,hex(a)
    def fit(self,sw,sh,cw,ch):
        self.sw,self.sh=sw,sh;self.muldiv=[];m=self.mu;obj=0x20010000;m.mem_write(obj,bytes(0xc00));m.mem_write(obj+0x2f8,b'\x01');m.mem_write(obj+0x424,struct.pack('<4I',0,0,cw,ch));sp=0x20008000;m.mem_write(sp,struct.pack('<3I',0x30000000,0,1));m.reg_write(X.UC_X86_REG_ESP,sp);m.reg_write(X.UC_X86_REG_ECX,obj)
        m.emu_start(0x10047100,0x1004735c,count=10000,timeout=1000000);assert m.reg_read(X.UC_X86_REG_EIP)==0x1004735c
        return m.reg_read(X.UC_X86_REG_EDI),m.reg_read(X.UC_X86_REG_EBX),list(self.muldiv)
    def center(self,w,h,cw,ch):
        m=self.mu;obj=0x20010000;rect=0x2000a000;delta=rect+32;sp=0x20008000
        m.mem_write(obj+0xa30,struct.pack('<I',1));m.mem_write(obj+0x424,struct.pack('<4I',0,0,cw,ch));m.mem_write(rect,struct.pack('<4I',0,0,w,h));m.mem_write(delta,bytes(8));m.mem_write(sp,struct.pack('<3I',0x30000000,delta,rect));m.reg_write(X.UC_X86_REG_ESP,sp);m.reg_write(X.UC_X86_REG_ECX,obj)
        m.emu_start(0x10045790,0x30000000,count=10000,timeout=1000000);assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==sp+12
        return struct.unpack('<4I',m.mem_read(rect,16))
    def default_center(self):
        m=self.mu;obj=0x20010000;m.mem_write(obj,bytes(0xc00));m.reg_write(X.UC_X86_REG_ESI,obj);m.reg_write(X.UC_X86_REG_EDI,0);m.reg_write(X.UC_X86_REG_FPCW,0x27f);m.reg_write(X.UC_X86_REG_FPSW,0);m.reg_write(X.UC_X86_REG_FPTAG,0xffff)
        m.emu_start(0x100411d0,0x10041271,count=10000,timeout=1000000);assert m.reg_read(X.UC_X86_REG_EIP)==0x10041271
        return struct.unpack('<I',m.mem_read(obj+0xa30,4))[0]
if __name__=='__main__':
    z=Zoom()
    for shape in ((21,32,32,24),(32,21,32,24),(24,15,32,24),(1,2,2,38)):print(shape,z.fit(*shape))
