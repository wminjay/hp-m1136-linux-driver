"""Execute original EndPage selection geometry and first preview crop boundary."""
from pathlib import Path
import importlib.util,struct
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('receiver_original_base',HERE.parent/'twain-layout-roi/original_roi.py');base=importlib.util.module_from_spec(s);s.loader.exec_module(base)
class Receiver(base.Original):
    def hook(self,m,a,n,context):
        sp=m.reg_read(X.UC_X86_REG_ESP)
        if self.mode=='receiver':
            if a in (0x1001bd10,0x10022290):self.returned();return
            if a==0x10020b20:
                assert struct.unpack('<I',m.mem_read(sp+4,4))[0]==0x20040000;self.added+=1;self.returned(1);return
            if a==0x30000920:
                assert m.reg_read(X.UC_X86_REG_ECX)==0x20040000;args=struct.unpack('<4I',m.mem_read(sp+4,16));assert args==(0,0,self.width,self.rows);self.height=self.rows;self.height_trim=args;self.returned(1,16);return
            if a in self.imports:
                name=self.imports[a][1]
                if 'GetWidth@LBitmapBase' in name or 'GetHeight@LBitmapBase' in name:
                    assert m.reg_read(X.UC_X86_REG_ECX)==0x20040000;self.returned(self.width if 'GetWidth@' in name else self.height);return
                if name=='SetRect':
                    target,l,t,r,b=struct.unpack('<I4i',m.mem_read(sp+4,20));m.mem_write(target,struct.pack('<4i',l,t,r,b));self.returned(1,20);return
                if name=='InflateRect':
                    target,x,y=struct.unpack('<I2i',m.mem_read(sp+4,12));l,t,r,b=struct.unpack('<4i',m.mem_read(target,16));m.mem_write(target,struct.pack('<4i',l-x,t-y,r+x,b+y));self.returned(1,12);return
        super().hook(m,a,n,context)
    def end_page(self,width,height,rows,dpi,default):
        self.reset();self.mode='receiver';self.width,self.height,self.rows=width,height,rows;self.added=0;self.height_trim=None
        m=self.mu;sp=0x20008000;state=0x20010000;bitmap=0x20040000
        m.mem_write(state,bytes(0x200));m.mem_write(state+0x6c,struct.pack('<I',rows));m.mem_write(state+0xd4,struct.pack('<I',dpi));m.mem_write(state+0x13c,struct.pack('<I',width));m.mem_write(state+0x148,struct.pack('<I',bitmap));m.mem_write(bitmap,struct.pack('<I',0x20042000));m.mem_write(0x2004214c,struct.pack('<I',0x30000920));m.mem_write(bitmap+0x7b4,b'\x01');m.mem_write(0x1007d9cc,struct.pack('<4i',*default));m.mem_write(sp,struct.pack('<2I',0x30000000,state));m.reg_write(X.UC_X86_REG_ESP,sp)
        m.emu_start(0x10020c00,0x30000000,count=100000,timeout=1000000)
        assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==sp+8 and self.added==1
        assert not struct.unpack('<I',m.mem_read(state+0x148,4))[0] and m.mem_read(bitmap+0x7b4,1)==b'\x00'
        return dict(region=struct.unpack('<4i',m.mem_read(bitmap+0x7a4,16)),height_trim=self.height_trim)
if __name__=='__main__':
    o=Receiver()
    for shape in ((1296,1754,1754,150),(601,903,902,300),(3,2,2,150)):
        print(shape,o.end_page(*shape,(0,0,8500,11690)))
