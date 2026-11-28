"""Bounded CPU-only GC JBIG ABI observations, no Windows loader or device I/O.

Original integer/MMX encoder and stack probe run unchanged. Only malloc/free,
cookie check and the caller's output callback are explicit host fixtures.
"""
import hashlib
from pathlib import Path
import struct
import pefile
import unicorn
from unicorn import x86_const as X

ROOT=Path(__file__).resolve().parents[3]
SHA='346efc7fba909b0a8f1d723478c2078f6ff8015e138cb617d92a2b84a789c1e6'


class Original:
    def __init__(self,simd=False):
        raw=(ROOT/'extracted/drv32/HPM1210GC.dll').read_bytes();assert hashlib.sha256(raw).hexdigest()==SHA
        pe=pefile.PE(data=raw);self.mu=m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32)
        m.mem_map(pe.OPTIONAL_HEADER.ImageBase,(pe.OPTIONAL_HEADER.SizeOfImage+4095)&~4095)
        m.mem_write(pe.OPTIONAL_HEADER.ImageBase,pe.get_memory_mapped_image())
        m.mem_map(0x20000000,0x200000);m.mem_map(0x21000000,0x2000000);m.mem_map(0x30000000,0x1000)
        # Explicit IsProcessorFeaturePresent(PF_MMX_INSTRUCTIONS_AVAILABLE)
        # result normally saved by GC startup, not a code patch.
        m.mem_write(0x100b46cc,struct.pack('<I',int(simd)))
        self.heap=0x21000000;self.live={};self.events=[];self.stage='';self.error=None;self.steps=0;self.calls=[]
        m.hook_add(unicorn.UC_HOOK_CODE,self.hook)
    def word(self,a):return struct.unpack('<I',self.mu.mem_read(a,4))[0]
    def returned(self,value=0,extra=0):
        m=self.mu;sp=m.reg_read(X.UC_X86_REG_ESP);m.reg_write(X.UC_X86_REG_EAX,value&0xffffffff)
        m.reg_write(X.UC_X86_REG_EIP,self.word(sp));m.reg_write(X.UC_X86_REG_ESP,sp+4+extra)
    def hook(self,m,address,size,data):
        self.steps+=1
        sp=m.reg_read(X.UC_X86_REG_ESP)
        if address==0x10044ee3:
            n=self.word(sp+4);assert 0<n<=16*1024*1024
            p=self.heap;self.heap+=(n+31)&~31;assert self.heap<0x23000000
            self.live[p]=n;m.mem_write(p,b'\xcd'*n);self.returned(p);return
        if address==0x10044cd4:
            p=self.word(sp+4)
            if p:assert p in self.live;del self.live[p]
            self.returned();return
        if address==0x1004452e:
            # Cookie check has no codec data effect; preserve its input EAX.
            self.returned(m.reg_read(X.UC_X86_REG_EAX));return
        if address==0x30000010:
            p,n,context=struct.unpack('<3I',m.mem_read(sp+4,12));assert context==0x11361336
            assert n<=16*1024*1024 and (p!=0 or n==0)
            self.events.append(dict(stage=self.stage,data=bytes(m.mem_read(p,n)) if n else b'',null=p==0))
            self.returned(0xa5a5a5a5);return
        if not (0x1008ef96<=address<0x10090eed or 0x10045430<=address<0x1004545b):
            self.error=dict(outside=hex(address),steps=self.steps);m.emu_stop()
    def call(self,address,*args):
        m=self.mu;sp=0x20030000;self.error=None;self.steps=0
        m.mem_write(sp,struct.pack('<'+'I'*(1+len(args)),0x30000000,*[a&0xffffffff for a in args]))
        m.reg_write(X.UC_X86_REG_ESP,sp)
        registers=(X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI)
        for i,r in enumerate(registers):m.reg_write(r,0x51515150+i)
        m.emu_start(address,0x30000000,timeout=15000000,count=6000000)
        assert not self.error and m.reg_read(X.UC_X86_REG_EIP)==0x30000000,(self.error,hex(m.reg_read(X.UC_X86_REG_EIP)),self.steps)
        assert m.reg_read(X.UC_X86_REG_ESP)==sp+4+4*len(args)
        assert all(m.reg_read(r)==0x51515150+i for i,r in enumerate(registers))
        self.calls.append(dict(address=hex(address),steps=self.steps,stdcall_stack=True,nonvolatile_registers=True))
        return m.reg_read(X.UC_X86_REG_EAX)
    def encode(self,bih,raw,stride,batches,tx=0,extended=False,finish=True):
        assert len(bih) in (20,24) and len(raw)<=1024*1024 and sum(n for n in batches if n<0x80000000)*stride==len(raw)
        self.events=[];m=self.mu;m.mem_write(0x20080000,bih);m.mem_write(0x20090000,raw)
        self.stage='start';handle=self.call(0x1008f4da if extended else 0x1008f8cd,0x20080000,tx,0x30000010,0x11361336)
        assert handle in self.live
        offset=0;returns=[]
        for index,rows in enumerate(batches):
            self.stage='write-'+str(index);returns.append(self.call(0x1008f738,handle,0x20090000+offset,stride,rows))
            if rows<0x80000000:offset+=rows*stride
        self.stage='end'
        if finish:returns.append(self.call(0x1008f888,handle));assert not self.live
        assert bytes(m.mem_read(0x20080000,len(bih)))==bih
        assert bytes(m.mem_read(0x20090000,len(raw)))==raw
        return dict(handle=handle,returns=returns,events=self.events[:],stream=b''.join(e['data'] for e in self.events))
