"""Actual numeric tracker setter, selected/no-preview commits and ratio refresh."""
from pathlib import Path
import importlib.util,struct
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent
path=HERE.parent/'twain-size-edit/original_size.py';s=importlib.util.spec_from_file_location('focus_reference',path);base=importlib.util.module_from_spec(s);s.loader.exec_module(base)
class Original(base.Original):
    def __init__(self):
        self.bounds=(0,0,162,286);self.tracker=(1,1,161,285);self.minimum=(1,1);self.no_preview=False;self.execute_tracker=False;self.invalidations=0
        super().__init__()
    def hook(self,m,a,n,context):
        sp=m.reg_read(X.UC_X86_REG_ESP)
        if self.mode in ('tracker','edit','ratio'):
            if a==0x1001bd10:self.returned();return
            if a==0x100255d0:
                target,rect=struct.unpack('<2I',m.mem_read(sp+4,8));assert 0x20000000<=rect<0x20080000
                m.mem_write(target,struct.pack('<I',0x20050010));m.mem_write(0x2005000c,struct.pack('<I',3));self.returned(target);return
            if a==0x1001cd20 and (self.no_preview or self.mode=='ratio'):self.returned(0 if self.no_preview else 0x20040000);return
            if a==0x1000a0e0 and self.mode=='edit' and self.execute_tracker:
                self.setter=struct.unpack('<2d',m.mem_read(sp+4,16));return
            if a in self.imports:
                name=self.imports[a][1]
                if name=='InvalidateRect':
                    window,rect,erase=struct.unpack('<3I',m.mem_read(sp+4,12));assert not rect and not erase;self.invalidations+=1;self.returned(1,12);return
                if name=='IsWindow' and self.mode=='tracker':self.returned(1,4);return
            if self.mode=='ratio' and a==0x1000d180:self.returned();return
        super().hook(m,a,n,context)
    def setup_tracker(self,obj):
        m=self.mu;m.mem_write(obj+0xc4,struct.pack('<4i',*self.bounds));m.mem_write(obj+0x60,struct.pack('<4i',*self.tracker));m.mem_write(obj+0xec,struct.pack('<2i',*self.minimum))
    def rotation(self,orientation):
        value=super().rotation(orientation);self.setup_tracker(0x20010160);return value
    def resize(self,bounds,tracker,factors,minimum=(1,1)):
        self.reset();self.mode='tracker';self.invalidations=0;self.bounds=bounds;self.tracker=tracker;self.minimum=minimum;m=self.mu;obj=0x20010000;sp=0x20008000
        m.mem_write(0,struct.pack('<I',0xffffffff));m.mem_write(obj,bytes(0x400));self.setup_tracker(obj);m.mem_write(sp,struct.pack('<I2d',0x30000000,*factors));m.reg_write(X.UC_X86_REG_ESP,sp);m.reg_write(X.UC_X86_REG_ECX,obj)
        m.emu_start(0x1000a0e0,0x30000000,count=100000,timeout=1000000)
        assert m.reg_read(X.UC_X86_REG_ESP)==sp+20 and self.invalidations==1
        rect=struct.unpack('<4i',m.mem_read(obj+0x60,16));saved=struct.unpack('<4i',m.mem_read(obj+0xd4,16));mins=struct.unpack('<2i',m.mem_read(obj+0xec,8));assert rect==saved
        return rect,mins
    def commit(self,sw,sh,source_dpi,dpi,rect,unit,orientation,axis,constrain,ratio,w,h,*,bounds=(0,0,162,286),tracker=(1,1,161,285),physical=None):
        self.bounds=bounds;self.tracker=tracker;self.minimum=(1,1);self.execute_tracker=True;self.no_preview=physical is not None;self.invalidations=0;m=self.mu
        if physical is not None:
            m.mem_write(0x1007d920,struct.pack('<2I',*physical));m.mem_write(0x1007d9cc,struct.pack('<4i',*rect))
        value=super().edit(sw,sh,source_dpi,dpi,rect,unit,orientation,axis,constrain,ratio,w,h)
        if physical is not None:value['rect']=struct.unpack('<4i',m.mem_read(0x1007d9cc,16))
        value['tracker']=struct.unpack('<4i',m.mem_read(0x200101c0,16));value['invalidations']=self.invalidations
        assert self.invalidations==int(value['accepted']);return value
    def scaled_ratio(self,w,h,percent,orientation):
        self.logical_dimensions(w,h,150,percent,0,orientation);m=self.mu;obj=0x20010000;sp=0x20008000;scaled=struct.unpack('<4i',m.mem_read(obj+0x130,16))
        self.reset();self.mode='ratio';self.no_preview=False;m.mem_write(0,struct.pack('<I',0xffffffff));m.mem_write(sp,struct.pack('<I',0x30000000));m.reg_write(X.UC_X86_REG_ESP,sp);m.reg_write(X.UC_X86_REG_ECX,obj)
        m.emu_start(0x1000d6d0,0x30000000,count=10000,timeout=1000000);assert m.reg_read(X.UC_X86_REG_ESP)==sp+4
        return scaled,bytes(m.mem_read(obj+0x150,8))
    def refresh_physical(self,unit=0,dpi=150,legal=0):
        self.reset();self.mode='physical';m=self.mu;sp=0x20008000
        m.mem_write(0x1007d9c4,struct.pack('<I',unit));m.mem_write(0x1007dbce,bytes([legal]));m.mem_write(0x1007a538,struct.pack('<I',dpi));m.mem_write(sp,struct.pack('<I',0x30000000));m.reg_write(X.UC_X86_REG_ESP,sp)
        m.emu_start(0x10016ee0,0x30000000,count=10000,timeout=1000000);assert m.reg_read(X.UC_X86_REG_ESP)==sp+4
        return struct.unpack('<2I',m.mem_read(0x1007d920,8))
if __name__=='__main__':
    o=Original();print(o.resize((0,0,162,286),(1,1,161,285),(.5,.5),(0,0)))
    print(o.scaled_ratio(2001,3003,50,0));print(o.commit(1275,1754,150,150,(1000,2000,5000,8000),0,0,0,0,2/3,2,3))
