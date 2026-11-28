"""Original scanned vector add/get/first/pop/flush instructions, resident fixture.

Array capacity is reserved by the fixture; original insertion fast path and
range erase execute. Locks, logging, bitmap allocation/free, object destructor,
CRT free and memmove_s are explicit fixtures. No SDK allocator or OS claim.
"""
from pathlib import Path
import importlib.util,struct
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('image_list_original_base',HERE.parent/'twain-output-dimensions/original_dimensions.py');base=importlib.util.module_from_spec(s);s.loader.exec_module(base)
class Images(base.Original):
    def __init__(self):
        super().__init__();self.mu.mem_map(0x20080000,0x80000);self.mode='images';self.released=[];self.exception=False;self.calls={};self.initialize()
    def hook(self,m,a,n,context):
        if self.mode=='images':
            sp=m.reg_read(X.UC_X86_REG_ESP);args=lambda count:struct.unpack('<'+'I'*count,m.mem_read(sp+4,count*4))
            if a in (0x1001bd10,):self.returned();return
            if a==0x1003be8b:self.exception=True;m.emu_stop();return
            if a in (0x10020ab0,0x1001dfd0):self.calls[hex(a)]=self.calls.get(hex(a),0)+1
            if a==0x10039dc2:
                dst,size,src,count=args(4);assert count<=size<=256;m.mem_write(dst,bytes(m.mem_read(src,count)));self.returned(0);return
            if a==0x1001a880:self.returned();return
            if a==0x1002b371:
                image=args(1)[0];self.released.append(image);self.returned();return
            if a==0x30000910:self.returned();return # Bitmap.Free virtual boundary.
            if a in self.imports:
                name=self.imports[a][1]
                if name in ('EnterCriticalSection','LeaveCriticalSection'):self.returned(0,4);return
                if 'IsAllocated@LBitmapBase' in name:
                    image=m.reg_read(X.UC_X86_REG_ECX);self.returned(int(bool(image&0x1000)));return
        super().hook(m,a,n,context)
    def initialize(self):
        m=self.mu;m.mem_write(0x20020000-16,b'\xa5'*(64*4+48));m.mem_write(0x20020000,bytes(64*4));m.mem_write(0x1007ece8,struct.pack('<4I',0,0x20020000,0x20020000,0x20020100));m.mem_write(0x1007a55c,struct.pack('<i',-1));m.mem_write(0x1007e004,bytes(4));m.mem_write(0x200300a4,struct.pack('<I',0x30000910))
        for i in range(64):
            p=0x20050000+i*0x1000;m.mem_write(p,struct.pack('<I',0x20030000));m.mem_write(p+0x3c8,struct.pack('<I',0x20030000))
    def state(self):
        m=self.mu;begin,end,cap=struct.unpack('<3I',m.mem_read(0x1007ecec,12));assert begin==0x20020000 and cap==0x20020100 and begin<=end<=cap
        count=(end-begin)//4;current=struct.unpack('<i',m.mem_read(0x1007a55c,4))[0];assert struct.unpack('<I',m.mem_read(0x1007e004,4))[0]==count
        assert m.mem_read(begin-16,16)==b'\xa5'*16 and m.mem_read(cap,32)==b'\xa5'*32
        return count,current,list(struct.unpack('<'+'I'*count,m.mem_read(begin,count*4)))
    def run(self,address,args=()):
        self.reset();self.exception=False;m=self.mu;sp=0x20008000;m.mem_write(sp,struct.pack('<'+'I'*(len(args)+1),0x30000000,*[v&0xffffffff for v in args]));m.reg_write(X.UC_X86_REG_ESP,sp)
        saved=(X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI)
        for i,r in enumerate(saved):m.reg_write(r,0x51515150+i)
        m.emu_start(address,0x30000000,count=200000,timeout=2000000)
        if self.exception:return None
        assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==sp+4,(list(self.trace),hex(m.reg_read(X.UC_X86_REG_ESP)))
        assert all(m.reg_read(r)==0x51515150+i for i,r in enumerate(saved))
        return m.reg_read(X.UC_X86_REG_EAX)
    def operation(self,op,arg=0):
        self.released=[];result=0;cc=0
        if op==0:
            self.initialize()
        elif op==1:assert self.run(0x10020b20,(arg,))&255
        elif op==2:
            result=self.run(0x1001cd20,(arg,))
            if result is None:cc=10;result=0xdeadbeef
        elif op==3:result=self.run(0x1001e510)
        elif op==4:result=self.run(0x1001e3b0)
        elif op==5:self.run(0x1001e250)
        elif op==6:
            count,_,_=self.state();index=arg if arg<0x80000000 else arg-0x100000000;assert -1<=index<count;self.mu.mem_write(0x1007a55c,struct.pack('<i',index)) # Selected index assignment boundary.
        elif op==7:
            # Actual New Scan entry: flush completes before testing any child control.
            self.mu.mem_write(0x20040214,bytes(4));sp=0x20008000;self.mu.mem_write(sp,struct.pack('<I',0x30000000));self.mu.reg_write(X.UC_X86_REG_ESP,sp);self.mu.reg_write(X.UC_X86_REG_ECX,0x20040000)
            self.mu.emu_start(0x100164f0,0x100164fd,count=200000,timeout=2000000);assert self.mu.reg_read(X.UC_X86_REG_EIP)==0x100164fd
        else:raise AssertionError(op)
        count,current,items=self.state();return struct.pack('<IIiII',cc,count,current,result,len(self.released))+struct.pack('<'+'I'*(count+len(self.released)),*items,*self.released)
if __name__=='__main__':
    o=Images()
    for op,arg in ((1,0x20051000),(1,0),(1,0x20053000),(6,0),(4,0),(2,0xffffffff),(5,0)):
        print(op,arg,o.operation(op,arg).hex())
