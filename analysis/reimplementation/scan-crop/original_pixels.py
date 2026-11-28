"""Actual Trim/CopyBitmapRect and packed row-address/bit-shift instructions.

Resident bitmap allocation/release, CRT memory primitives and TLS are fixtures.
Row getters/setters and all clipping/copy-loop/bit-alignment instructions run
from the pinned original kernel. No Windows, USB or original allocator claim.
"""
from pathlib import Path
import importlib.util,struct
import pefile
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
spec=importlib.util.spec_from_file_location('crop_trim_base',HERE.parent/'twain-layout-roi/original_trim.py');base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)

class Pixels(base.Machine):
    def run(self,address,args,this=None,pop=0):
        m=self.mu;sp=0x20008000;m.mem_write(sp,struct.pack('<'+'I'*(len(args)+1),0x30000000,*[v&0xffffffff for v in args]));saved=(X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI)
        for r in saved:m.reg_write(r,0x51515151)
        for r,v in ((X.UC_X86_REG_ESP,sp),(X.UC_X86_REG_FPCW,0x27f),(X.UC_X86_REG_FPSW,0),(X.UC_X86_REG_FPTAG,0xffff)):m.reg_write(r,v)
        if this is not None:m.reg_write(X.UC_X86_REG_ECX,this)
        m.emu_start(address,0x30000000,count=10000000,timeout=30000000)
        assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==sp+4+pop
        assert all(m.reg_read(r)==0x51515151 for r in saved)
        result=m.reg_read(X.UC_X86_REG_EAX);return result if result<0x80000000 else result-0x100000000
    def __init__(self):
        self.imports={};self.events={};self.clip=None
        super().__init__(ROOT/'extracted/support/ltkrn15u.dll','4eed2333beb66899129f23843c7fd95adc6360b5b9aeabab9730e588c5467c5b')
        m=self.mu;m.mem_map(0x20080000,0x780000)
        m.mem_map(0x22000000,0x1000000);m.mem_map(0x24000000,0x2000000)
        pe=pefile.PE(str(ROOT/'extracted/support/ltkrn15u.dll'))
        for group in pe.DIRECTORY_ENTRY_IMPORT:
            for entry in group.imports:
                target=0x30001000+16*len(self.imports);self.imports[target]=(group.dll.decode(),entry.name.decode() if entry.name else str(entry.ordinal));m.mem_write(entry.address,struct.pack('<I',target))
        m.mem_write(0x20070000,bytes(0x1000))
    def mark(self,name):self.events[name]=self.events.get(name,0)+1
    def alloc(self,n):
        assert 0<n<=16000000
        p=self.cursor;self.cursor+=(n+31)&~15;assert self.cursor<0x25ff0000
        self.allocations[p]=n;self.mu.mem_write(p,b'\xa5'*n+b'\x6d'*16);return p
    def hook(self,m,a,n,context):
        sp=m.reg_read(X.UC_X86_REG_ESP)
        args=lambda count:struct.unpack('<'+'I'*count,m.mem_read(sp+4,count*4))
        if a in self.imports:
            dll,name=self.imports[a]
            if name in ('memcpy','memmove'):
                dst,src,count=args(3);assert count<=16000000;m.mem_write(dst,bytes(m.mem_read(src,count)));self.mark(name);self.returned(dst);return
            if name=='memset':
                dst,value,count=args(3);assert count<=1000000;m.mem_write(dst,bytes([value&255])*count);self.mark(name);self.returned(dst);return
            if name=='malloc':self.returned(self.alloc(args(1)[0]));return
            if name=='free':
                p=args(1)[0];assert p in self.allocations;count=self.allocations.pop(p);assert bytes(m.mem_read(p+count,16))==b'\x6d'*16;self.returned();return
            if name=='TlsGetValue':self.returned(0x20070000,4);return
            raise AssertionError(('unsubstituted import',dll,name,hex(a)))
        assert 0x10000000<=a<self.end,hex(a)
        if a==0x10002240:
            bitmap,flags=args(2);assert flags==1
            count=struct.unpack('<I',m.mem_read(bitmap+56,4))[0]
            if not count:self.mark('actual-empty-allocation-reject');return
            p=self.alloc(count);m.mem_write(bitmap+4,struct.pack('<2I',p,p));bits=struct.unpack('<I',m.mem_read(bitmap+36,4))[0];m.mem_write(bitmap+36,struct.pack('<I',bits|3));self.mark('resident-allocation-fixture');self.returned(1,8);return
        if a==0x10002830:
            bitmap=args(1)[0];p=struct.unpack('<I',m.mem_read(bitmap+8,4))[0]
            assert p==0x22000000 or p in self.allocations
            if p in self.allocations:self.allocations.pop(p)
            m.mem_write(bitmap+36,bytes(4));self.mark('resident-release-fixture');self.returned(0,4);return
        if a==0x1000a270:
            dst,src,size,left,top,width,height=args(7);assert dst==0 and src==0x20010000 and size==0xa8
            self.clip=(left,top,width,height);self.mark('actual-CopyBitmapRect')
        if a in (0x10046440,0x10046a40):self.mark('actual-GetRowCol' if a==0x10046440 else 'actual-PutRowCol')
        if a==0x10009d10:self.mark('actual-packed-bit-shift')
    def setup(self,pixels,width,height,pixel):
        bits=(1,8,24,8)[pixel];stride=(width*bits+31)//32*4;logical=(width*bits+7)//8;assert len(pixels)==logical*height
        raw=b''.join(pixels[y*logical:(y+1)*logical]+b'\xe7'*(stride-logical) for y in range(height))
        fields=[0]*42;fields[0]=168;fields[1]=fields[2]=0x22000000;fields[3:7]=[width,height,bits,stride];fields[9]=3;fields[13]=0 if bits<=8 else 1;fields[14]=len(raw);fields[18]=fields[19]=getattr(self,'dpi',150)
        assert len(raw)<0x1000000-16
        self.mu.mem_write(0x20010000,struct.pack('<42I',*fields));self.mu.mem_write(0x22000000,raw+b'\x6d'*16)
        self.input=raw;self.cursor=0x24000000;self.allocations={};self.events={};self.clip=None
    def trim(self,args,width,height):
        self.setup(self.source,width,height,self.pixel)
        result=self.run(0x1000a440,(0x20010000,*args),pop=20)
        fields=struct.unpack('<42I',self.mu.mem_read(0x20010000,168));self.output_shape=tuple(fields[3:7]);self.output=b''
        if result==1:
            w,h,bits,stride=self.output_shape;logical=(w*bits+7)//8;p=fields[2]
            assert w>=0 and h>=0 and stride*h==fields[14] and p in self.allocations
            self.output=b''.join(bytes(self.mu.mem_read(p+y*stride,logical)) for y in range(h))
            for address,count in self.allocations.items():assert bytes(self.mu.mem_read(address+count,16))==b'\x6d'*16
        assert bytes(self.mu.mem_read(0x22000000,len(self.input)+16))==self.input+b'\x6d'*16
        return result,self.clip

class Wrapper(base.Wrapper):
    run=Pixels.run
class Crop:
    def __init__(self):
        self.wrapper=Wrapper();self.pixels=Pixels();self.wrapper.kernel=self.pixels
    def trim(self,pixels,w,h,pixel,rect):
        self.pixels.source=pixels;self.pixels.pixel=pixel
        result=self.wrapper.trim(rect,w,h)
        if result['kernel_arguments'] is None:return result,b'',(w,h,(1,8,24,8)[pixel],(w*(1,8,24,8)[pixel]+31)//32*4),{}
        return result,self.pixels.output,self.pixels.output_shape,dict(self.pixels.events)

if __name__=='__main__':
    o=Crop()
    for pixel in (0,1,2,3):
        w,h=17,7;logical=(w*(1,8,24,8)[pixel]+7)//8;source=bytes((i*37+11)&255 for i in range(logical*h))
        r,out,shape,events=o.trim(source,w,h,pixel,(3,1,15,6));print(pixel,r,shape,out.hex(),events)
