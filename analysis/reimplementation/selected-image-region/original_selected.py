"""Original full SetupSelectedImagePreview control flow and actual crop pixels.

The original selected pointer lookup and crop/normalization/once flag execute.
Window/control setters, edit readers, preview copy/apply and OS cursor calls
are explicit recording fixtures. SDK resident allocator/CRT fixtures are those
documented by the frozen scan-crop stage. No whole UI, OS or scanner execution.
"""
from pathlib import Path
import importlib.util,sys,struct
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'scan-crop'))
s=importlib.util.spec_from_file_location('selected_crop_base',HERE.parent/'scan-crop/make_reference.py');base=importlib.util.module_from_spec(s);s.loader.exec_module(base)
class Original(base.DSCrop):
    def hook(self,m,a,n,context):
        sp=m.reg_read(X.UC_X86_REG_ESP)
        args=lambda count:struct.unpack('<'+'I'*count,m.mem_read(sp+4,count*4))
        if self.mode=='selected':
            if a==0x1001cd20:return # Execute the actual vector/index lookup.
            if a==0x10007f10:self.crop_calls+=1
            if a==0x10013fe8:self.crop_result=m.reg_read(X.UC_X86_REG_EAX)&255
            if a==0x30000900:
                p=args(1)[0];rect=struct.unpack('<4i',m.mem_read(p,16));self.trim=rect
                self.sdk_result=self.sdk.trim(self.source,self.width,self.height,self.pixel,rect)
                result,pixels,shape,events=self.sdk_result
                if result['result']==1:self.source=pixels;self.width,self.height=shape[:2]
                self.returned(result['result'],4);return
            # DumpBitmap is cdecl. CropImage reuses its two stack arguments;
            # popping them here corrupts its saved nonvolatile registers.
            if a==0x10023f80:self.returned();return
            if a in (0x1001bd10,0x10022290,0x1001b470):self.returned();return
            if a==0x10027500:self.events.append(('preview.Copy',args(1)[0]));self.returned(1);return
            if a==0x10007ce0:self.events.append(('preview.Apply',args(1)[0]));self.returned(1);return
            if a in (0x10013d90,0x10011060):self.returned(0,4);return
            if a in (0x1000d6d0,0x10011250):self.returned();return
            if a in (0x10007680,0x100076a0,0x10007690,0x100076c0,0x100076d0,0x100076e0,0x100076f0,0x10007700,0x100076b0,0x10007710):
                m.reg_write(X.UC_X86_REG_EDX,0);self.returned(0);return
            if a in (0x100043a0,0x100091a0,0x100092b0,0x1000d770,0x10016be0,0x10005f90,0x100060a0,0x100061b0,0x100062c0,0x1000c280,0x1000c2c0,0x1000c2e0):self.returned(0,4);return
            if a in self.imports:
                name=self.imports[a][1]
                if name=='LoadCursorW':self.returned(0x1111,8);return
                if name=='SetCursor':self.returned(0x1111,4);return
                if 'EnableAutoPaint@LBitmapWindow' in name:self.returned(1,4);return
                if 'Repaint@LBitmapWindow' in name:self.returned(1,4);return
                if 'GetXResolution@LBitmapBase' in name:self.returned(self.dpi);return
                if 'GetWidth@LBitmapBase' in name or 'GetHeight@LBitmapBase' in name:self.returned(self.width if 'GetWidth@' in name else self.height);return
                if name=='EqualRect':
                    left,right=args(2);self.crop_rect=struct.unpack('<4i',m.mem_read(left,16));self.returned(int(m.mem_read(left,16)==m.mem_read(right,16)),8);return
        super().hook(m,a,n,context)
    def initialize(self,width,height,pixel,dpi,region,flag=0,controls=True):
        self.reset();self.mode='selected';self.width,self.height,self.pixel,self.dpi=width,height,pixel,dpi
        self.source=base.source(width,height,pixel,1136);self.sdk.pixels.dpi=dpi;self.sdk_result=None;self.events=[];self.crop_calls=0;self.crop_result=None
        m=self.mu;dialog=0x20010000;bitmap=0x20040000
        m.mem_write(dialog,bytes(0x400));m.mem_write(bitmap,bytes(0x1000));m.mem_write(bitmap,struct.pack('<I',0x20042000));m.mem_write(0x20042148,struct.pack('<I',0x30000900))
        m.mem_write(bitmap+0x7a4,struct.pack('<4i',*region));m.mem_write(bitmap+0x7b4,bytes([flag]))
        for offset in (0x178,0x17c,0x180,0x184,0x188,0x18c):m.mem_write(dialog+offset,struct.pack('<I',0x20020000 if controls else 0))
        m.mem_write(0x20045000,struct.pack('<I',bitmap));m.mem_write(0x1007ecec,struct.pack('<2I',0x20045000,0x20045004));m.mem_write(0x1007a55c,bytes(4));m.mem_write(0x1007dde2,b'\0');m.mem_write(0x1007dbcc,bytes(2))
        m.mem_write(0x1007d9cc,struct.pack('<4i',1000,2000,3000,5000))
    def select(self,index=0):
        m=self.mu;sp=0x20008000;m.mem_write(sp,struct.pack('<2I',0x30000000,index&0xffffffff));m.reg_write(X.UC_X86_REG_ESP,sp);m.reg_write(X.UC_X86_REG_ECX,0x20010000)
        saved=(X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI)
        for i,r in enumerate(saved):m.reg_write(r,0x51515150+i)
        m.emu_start(0x10013e60,0x30000000,count=200000,timeout=2000000)
        assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==sp+8,(list(self.trace),hex(m.reg_read(X.UC_X86_REG_EIP)),hex(m.reg_read(X.UC_X86_REG_ESP)))
        assert all(m.reg_read(r)==0x51515150+i for i,r in enumerate(saved))
        assert struct.unpack('<4i',m.mem_read(0x1007d9cc,16))==(1000,2000,3000,5000)
        return dict(region=struct.unpack('<4i',m.mem_read(0x200407a4,16)),flag=m.mem_read(0x200407b4,1)[0],width=self.width,height=self.height,crop_calls=self.crop_calls,crop_result=self.crop_result,events=self.events[:])
    def current_layout(self,unit,dpi):
        m=self.mu;sp=0x20008000;request=0x20011000;output=0x20012000
        for target,value in ((0x1007d9c4,unit),(0x1007a538,dpi),(0x1007a550,5)):m.mem_write(target,struct.pack('<I',value))
        m.mem_write(output-16,b'\xa5'*76);m.mem_write(request,struct.pack('<4I',0,0,0,output));m.mem_write(sp,struct.pack('<2I',0x30000000,request));m.reg_write(X.UC_X86_REG_ESP,sp)
        m.emu_start(0x1001b500,0x30000000,count=100000,timeout=1000000)
        assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==sp+4 and not m.reg_read(X.UC_X86_REG_EAX)&65535
        assert m.mem_read(output-16,16)==b'\xa5'*16 and m.mem_read(output+28,32)==b'\xa5'*32
        return bytes(m.mem_read(output,28))
if __name__=='__main__':
    o=Original();o.initialize(1296,9,1,150,(70,0,8570,60));print(o.select());print(o.select())
