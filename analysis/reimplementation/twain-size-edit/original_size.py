"""Actual Size DDX/rotation and focus-commit arithmetic, with explicit fixtures."""
from pathlib import Path
import importlib.util,struct
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
path=HERE.parent/'twain-output-dimensions/original_dimensions.py';spec=importlib.util.spec_from_file_location('previous_dimension_probe',path);previous=importlib.util.module_from_spec(spec);spec.loader.exec_module(previous)
class Original(previous.Original):
    def __init__(self):
        self.bindings={};self.events={};self.kind='';self.valid={};self.validation_returns={};self.setter=None;self.handler_sp=None;self.stopped=False
        super().__init__();m=self.mu
        for callback,value in ((0x30000880,0x20031000),(0x30000890,0x20031008)):
            m.mem_write(callback,b'\xdd\x05'+struct.pack('<I',value)+b'\xc3')
        self.reset();self.mode='ddx';sp=0x20008000;m.mem_write(sp,struct.pack('<2I',0x30000000,0x20012000));m.reg_write(X.UC_X86_REG_ESP,sp);m.reg_write(X.UC_X86_REG_ECX,0x20010000)
        m.emu_start(0x1000c440,0x30000000,count=1000);assert m.reg_read(X.UC_X86_REG_ESP)==sp+8
        image=bytes(m.mem_read(0x10000000,self.end-0x10000000))
        for method in (0x1000e6c0,0x1000e720):
            at=image.find(struct.pack('<I',method));assert at>=20
            entry=struct.unpack('<6I',image[at-20:at+4]);assert entry[0]==0x111 and entry[1]==0x200 and entry[2]==entry[3] and entry[2] in (1007,1008);self.events[entry[2]]=method
        self.mode=''
    def hook(self,m,a,size,context):
        sp=m.reg_read(X.UC_X86_REG_ESP)
        if self.mode=='ddx' and a in (0x100357e3,0x10035ada,0x100356d7):
            exchange,ident,field=struct.unpack('<3I',m.mem_read(sp+4,12));assert exchange==0x20012000
            if a==0x10035ada:self.bindings[ident]=field-0x20010000
            self.returned(0,12);return
        if self.mode=='edit':
            if a in self.validation_returns:
                ident=self.validation_returns.pop(a);self.valid[ident]=m.reg_read(X.UC_X86_REG_EAX)&255
            if a in (0x1000c180,0x1000c1e0):self.validation_returns[struct.unpack('<I',m.mem_read(sp,4))[0]]=0 if a==0x1000c180 else 1
            if a in (0x1000da00,0x1000df80):self.handler_sp=sp;self.kind='width' if a==0x1000da00 else 'height'
            if a==0x1001bd10:self.returned();return
            if a==0x1002dd6d:self.returned(1,4);return
            if a==0x1001cd20:self.returned(0x20040000);return
            if a in (0x1000ca40,0x1000cb10):m.reg_write(X.UC_X86_REG_EIP,0x30000880 if a==0x1000ca40 else 0x30000890);return
            if 0x30000880<=a<=0x30000896:return
            if a==0x1000a0e0:self.setter=struct.unpack('<2d',m.mem_read(sp+4,16));self.returned(0,16);return
            if a==0x1000d180:self.stopped=True;self.returned();return
            if a==0x1003300a:self.stopped=True;m.emu_stop();return
            if a in self.imports:
                name=self.imports[a][1]
                if name in ('IsWindow','IsWindowVisible'):self.returned(1,4);return
                if 'GetXResolution@' in name or 'GetYResolution@' in name:self.returned(self.source_dpi);return
                if 'GetWidth@' in name:self.returned(self.source_width);return
                if 'GetHeight@' in name:self.returned(self.source_height);return
        super().hook(m,a,size,context)
    def rotation(self,orientation):
        self.reset();self.mode='rotation';m=self.mu;obj=0x20010000;sp=0x20008000
        m.mem_write(obj,bytes(0x400));m.mem_write(obj+0x270,b'\x01');angle=(0,90,180,-90)[orientation&3]
        m.mem_write(sp,struct.pack('<I2i',0x30000000,angle,0));m.reg_write(X.UC_X86_REG_ESP,sp);m.reg_write(X.UC_X86_REG_ECX,obj)
        m.emu_start(0x1000c280,0x30000000,count=1000);assert m.reg_read(X.UC_X86_REG_ESP)==sp+8
        assert struct.unpack('<i',m.mem_read(obj+0x25c,4))[0]==angle
        m.mem_write(obj+0x260,bytes([(orientation>>2)&1]));return m.mem_read(obj+0x2c0,1)[0]
    def logical_dimensions(self,w,h,dpi,percent,unit,orientation,legal=0):
        flag=self.rotation(orientation);fields=super().dimensions(w,h,dpi,percent,unit,flag,legal)
        return [fields[self.bindings[ident]] for ident in (1007,1008,1009,1010)]
    def edit(self,source_width,source_height,source_dpi,dpi,rect,unit,orientation,axis,constrain,ratio,width,height):
        self.source_width,self.source_height,self.source_dpi=source_width,source_height,source_dpi;self.rotation(orientation)
        self.reset();self.mode='edit';self.valid={};self.validation_returns={};self.setter=None;self.handler_sp=None;self.stopped=False;m=self.mu;obj=0x20010000;sp=0x20008000
        m.mem_write(0,struct.pack('<I',0xffffffff)) # fresh explicit SEH head after error-UI stops
        m.mem_write(0x200407a4,struct.pack('<4i',*rect));m.mem_write(obj+0x140,struct.pack('<I',unit));m.mem_write(obj+0x148,struct.pack('<I',constrain));m.mem_write(obj+0x150,struct.pack('<d',ratio));m.mem_write(0x1007e004,struct.pack('<I',1));m.mem_write(0x1007a538,struct.pack('<I',dpi));m.mem_write(0x1007a540,struct.pack('<I',dpi));m.mem_write(0x20031000,struct.pack('<2d',width,height));m.mem_write(sp,struct.pack('<I',0x30000000));m.reg_write(X.UC_X86_REG_ESP,sp);m.reg_write(X.UC_X86_REG_ECX,obj)
        m.emu_start(self.events[1007+axis],0x30000000,count=100000,timeout=1000000)
        assert self.handler_sp and set(self.valid)=={0,1},(self.kind,self.valid,list(self.trace));physical=struct.unpack('<2d',m.mem_read(self.handler_sp+4,16));out=struct.unpack('<4i',m.mem_read(0x200407a4,16));accepted=self.setter is not None
        if accepted:assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==sp+4
        else:assert out==tuple(rect)
        primary=0 if self.kind=='width' else 1
        decision=0 if accepted else 1 if not self.valid[primary] else 3 if constrain else 2
        return dict(accepted=accepted,decision=decision,valid=[int(bool(self.valid[i])) for i in (0,1)],physical=physical,rect=out,factors=self.setter or (0.0,0.0),handler=self.kind)
if __name__=='__main__':
    o=Original();print('bindings',o.bindings,'events',o.events)
    for orientation in (0,1,4,5):
        print('display',orientation,[(kind,o.format(kind,raw)) for kind,raw in o.logical_dimensions(8500,11690,150,50,2,orientation)])
        print('edit',orientation,o.edit(1275,1754,150,150,(1000,2000,5000,8000),0,orientation,0,0,2/3,2.0,3.0))
