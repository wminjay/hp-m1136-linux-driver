"""Original UI dimension arithmetic and default C-locale CRT formatting.

The numeric slice executes d1cf..d54b, stopping before its notification and
UpdateData epilogue. Selection/preset and CString assignment are fixtures.
Formatting executes the original CRT separately with a caller-owned buffer.
"""
from pathlib import Path
import collections,hashlib,struct
import pefile,unicorn
from unicorn import x86_const as X
ROOT=Path(__file__).resolve().parents[3]
class Original:
    def __init__(self):
        raw=(ROOT/'extracted/catalog/English/ScanDriver/M1130.ds').read_bytes();self.sha=hashlib.sha256(raw).hexdigest();assert self.sha=='da1d5d74d3bde07df85f4fe6792520712b8414766aed06e982914663d4671253'
        p=pefile.PE(data=raw);self.end=0x10000000+p.OPTIONAL_HEADER.SizeOfImage;self.mu=m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32)
        m.mem_map(0x10000000,(p.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(0x10000000,p.get_memory_mapped_image());m.mem_map(0x20000000,0x80000);m.mem_map(0x30000000,0x10000);m.mem_map(0,4096);m.mem_write(0,struct.pack('<I',0xffffffff))
        self.imports={};self.trace=collections.deque(maxlen=12);self.mode='';self.fields=[]
        for group in p.DIRECTORY_ENTRY_IMPORT:
            for symbol in group.imports:
                target=0x30001000+16*len(self.imports);self.imports[target]=(group.dll.decode(),symbol.name.decode() if symbol.name else str(symbol.ordinal));m.mem_write(symbol.address,struct.pack('<I',target))
        m.mem_write(0x10081480,bytes(4));m.mem_write(0x1007b508,struct.pack('<I',0));m.mem_write(0x1007b504,struct.pack('<I',1));m.hook_add(unicorn.UC_HOOK_CODE,self.hook)
        m.mem_write(0x2003006c,bytes(m.mem_read(0x1007bc38,4)));m.mem_write(0x20030068,bytes(m.mem_read(0x1007ba58,4)))
        m.mem_write(0x20008000,struct.pack('<I',0x30000000));m.reg_write(X.UC_X86_REG_ESP,0x20008000)
        m.emu_start(0x1003a897,0x30000000,count=1000,timeout=1000000)
    def returned(self,value=0,pop=0):
        m=self.mu;sp=m.reg_read(X.UC_X86_REG_ESP);target=struct.unpack('<I',m.mem_read(sp,4))[0];m.reg_write(X.UC_X86_REG_EAX,value&0xffffffff);m.reg_write(X.UC_X86_REG_ESP,sp+4+pop);m.reg_write(X.UC_X86_REG_EIP,target)
    def hook(self,m,a,size,_):
        self.trace.append(hex(a));sp=m.reg_read(X.UC_X86_REG_ESP)
        if self.mode=='dimensions' and a==0x1000c980:self.returned(self.percent)
        elif self.mode=='dimensions' and a==0x10001930:
            target,fmt=struct.unpack('<2I',m.mem_read(sp+4,8));assert target in (0x2001011c,0x20010120,0x20010124,0x20010128)
            assert fmt in (0x1005b7f0,0x1005b7d4);self.fields.append((target-0x20010000,'float' if fmt==0x1005b7f0 else 'uint',bytes(m.mem_read(sp+12,8 if fmt==0x1005b7f0 else 4))));self.returned()
        elif self.mode=='format' and a in (0x10046ae3,0x10046a0b):self.returned()
        elif a==0x30000800:self.returned(0x20030000,4)
        elif a in self.imports:
            name=self.imports[a][1]
            if name=='GetLastError':self.returned(0)
            elif name=='SetLastError':self.returned(0,4)
            elif name=='TlsGetValue':
                index=struct.unpack('<I',m.mem_read(sp+4,4))[0];assert index==0;self.returned(0x30000800,4)
            else:raise AssertionError(('unsubstituted original import',self.imports[a],list(self.trace)))
        else:assert 0x10000000<=a<self.end,(hex(a),list(self.trace))
    def reset(self):
        m=self.mu;self.trace.clear()
        for reg,n in ((X.UC_X86_REG_FPCW,0x27f),(X.UC_X86_REG_FPSW,0),(X.UC_X86_REG_FPTAG,0xffff),(X.UC_X86_REG_MXCSR,0x1f80),(X.UC_X86_REG_EFLAGS,2)):m.reg_write(reg,n)
    def dimensions(self,width,height,dpi,percent,unit,rotated=0,legal=0):
        self.reset();self.mode='dimensions';self.percent=percent;self.fields=[];m=self.mu;sp=0x20008000
        m.mem_write(sp-256,bytes(512));m.mem_write(0x20010000,bytes(0x400));m.mem_write(0x20011000,struct.pack('<4I',0,0,width,height));m.mem_write(0x20010140,struct.pack('<I',unit));m.mem_write(0x200102c0,bytes([rotated]));m.mem_write(0x1007a538,struct.pack('<I',dpi));m.mem_write(0x1007dbce,bytes([legal]))
        for reg,n in ((X.UC_X86_REG_ESP,sp),(X.UC_X86_REG_ESI,0x20010000),(X.UC_X86_REG_EBX,0x20011000)):m.reg_write(reg,n)
        m.emu_start(0x1000d1cf,0x1000d54b,count=20000,timeout=1000000)
        assert m.reg_read(X.UC_X86_REG_EIP)==0x1000d54b and m.reg_read(X.UC_X86_REG_ESP)==sp and len(self.fields)==4,(list(self.trace),hex(m.reg_read(X.UC_X86_REG_ESP)),self.fields)
        return {off:(kind,raw) for off,kind,raw in self.fields}
    def format(self,kind,raw):
        self.reset();self.mode='format';m=self.mu;sp=0x20008000;dst=0x20020000;args=0x20021000
        m.mem_write(dst,b'\xa5'*160);m.mem_write(args,raw);fmt=0x1005b7f0 if kind=='float' else 0x1005b7d4
        m.mem_write(sp,struct.pack('<5I',0x30000000,dst,64,fmt,args));m.reg_write(X.UC_X86_REG_ESP,sp)
        try:m.emu_start(0x1003a065,0x30000000,count=2000000,timeout=1000000)
        except unicorn.UcError as e:raise AssertionError((str(e),list(self.trace))) from e
        n=m.reg_read(X.UC_X86_REG_EAX);assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and n<64,(n,list(self.trace))
        assert bytes(m.mem_read(dst+128,32))==b'\xa5'*32
        return bytes(m.mem_read(dst,2*n)).decode('utf-16-le')
if __name__=='__main__':
    o=Original()
    for unit in range(4):
        fields=o.dimensions(8500,11690,150,50,unit)
        print(unit,{hex(k):(kind,raw.hex()) for k,(kind,raw) in fields.items()})
        print({hex(k):o.format(kind,raw) for k,(kind,raw) in fields.items()})
