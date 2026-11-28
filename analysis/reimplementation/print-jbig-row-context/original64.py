"""Bounded GC64 codec instructions; fixture allocation/callback, no OS/device."""
import hashlib
from pathlib import Path
import struct
import pefile
import unicorn
from unicorn import x86_const as X

ROOT=Path(__file__).resolve().parents[3]
SHA='1f0cdddc4665e6e47003e1135778cef7054ca2ed5942b07fbe0d69dca419d409'


class Original64:
    def __init__(self,trace=False,heap_fill=0xcd,boundaries=False):
        raw=(ROOT/'extracted/drv64/HPM1210GC.dll').read_bytes();assert hashlib.sha256(raw).hexdigest()==SHA
        pe=pefile.PE(data=raw);self.mu=m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_64)
        m.mem_map(pe.OPTIONAL_HEADER.ImageBase,(pe.OPTIONAL_HEADER.SizeOfImage+4095)&~4095)
        m.mem_write(pe.OPTIONAL_HEADER.ImageBase,pe.get_memory_mapped_image())
        m.mem_map(0x20000000,0x400000);m.mem_map(0x21000000,0x2000000);m.mem_map(0x30000000,0x1000)
        # Synthetic TEB StackLimit for the unchanged __chkstk, not a host TEB.
        m.mem_map(0x40000000,0x1000);m.mem_write(0x40000010,struct.pack('<Q',0x20000000))
        m.reg_write(X.UC_X86_REG_GS_BASE,0x40000000)
        self.heap=0x21000000;self.live={};self.events=[];self.calls=[];self.error=None;self.stage=''
        self.trace=trace;self.symbols=[];self.steps=0;self.heap_fill=heap_fill
        self.boundaries=boundaries;self.written={};self.unwritten_reads=[];self.input_overreads=[];self.arithmetic=[];self.input_end=0
        m.hook_add(unicorn.UC_HOOK_CODE,self.hook)
        if boundaries:
            m.hook_add(unicorn.UC_HOOK_MEM_WRITE,self.memory_write)
            m.hook_add(unicorn.UC_HOOK_MEM_READ,self.memory_read)
    def memory_write(self,m,access,address,size,value,data):
        for base,flags in self.written.items():
            if base<=address<base+len(flags):
                assert address+size<=base+len(flags);flags[address-base:address-base+size]=b'\1'*size;break
    def memory_read(self,m,access,address,size,value,data):
        pc=m.reg_read(X.UC_X86_REG_RIP)
        for base,flags in self.written.items():
            if base<=address<base+len(flags):
                if address+size>base+len(flags) or not all(flags[address-base:address-base+size]):
                    self.unwritten_reads.append(dict(PC=hex(pc),allocation_bytes=len(flags),offset=address-base,bytes=size))
                break
        if self.input_end and 0x20090000<=address<0x20092000 and address+size>self.input_end:
            self.input_overreads.append(dict(PC=hex(pc),offset_after_end=address-self.input_end,bytes=size))
    def word(self,p):return struct.unpack('<Q',self.mu.mem_read(p,8))[0]
    def returned(self,value=0):
        m=self.mu;sp=m.reg_read(X.UC_X86_REG_RSP);m.reg_write(X.UC_X86_REG_RAX,value)
        m.reg_write(X.UC_X86_REG_RIP,self.word(sp));m.reg_write(X.UC_X86_REG_RSP,sp+8)
    def hook(self,m,address,size,data):
        self.steps+=1
        if address==0x180058ec0:
            n=m.reg_read(X.UC_X86_REG_RCX);assert 0<n<=16*1024*1024
            p=self.heap;self.heap+=(n+31)&~31;assert self.heap<0x23000000
            self.live[p]=n;m.mem_write(p,bytes([self.heap_fill])*n)
            if self.boundaries:self.written[p]=bytearray(n)
            self.returned(p);return
        if address==0x180058cf0:
            p=m.reg_read(X.UC_X86_REG_RCX)
            if p:
                assert p in self.live;del self.live[p]
                if self.boundaries:del self.written[p]
            self.returned();return
        if address==0x30000010:
            p,n,context=(m.reg_read(r) for r in (X.UC_X86_REG_RCX,X.UC_X86_REG_RDX,X.UC_X86_REG_R8))
            assert context==0x11361336 and n<=262144 and (p or not n)
            self.events.append(dict(stage=self.stage,data=bytes(m.mem_read(p,n)) if n else b'',null=p==0))
            self.returned(0xa5a5a5a5);return
        if not (0x1800960b0<=address<0x180098ec0 or 0x180058320<=address<0x180058336 or 0x1800ca2e0<=address<0x1800ca32e):
            self.error=dict(outside=hex(address),steps=self.steps);m.emu_stop();return
        if self.trace:
            slots={0x180097ab5:X.UC_X86_REG_RDI,0x180097f20:X.UC_X86_REG_RDI,0x180097f2c:X.UC_X86_REG_RDI,
                   **{a:(X.UC_X86_REG_RDI if i%2==0 else X.UC_X86_REG_RSI) for i,a in enumerate((0x180098520,0x180098531,0x180098541,0x180098551,0x180098561,0x180098571,0x180098581,0x18009858a))}}
            if address in slots:
                index=m.reg_read(slots[address]);assert index<2048
                self.symbols.append(dict(address=hex(address),context=index//2,bit=index%2,stage=self.stage))
                if len(self.arithmetic)<4:
                    entry=int.from_bytes(m.mem_read(m.reg_read(X.UC_X86_REG_RSP)+index*4,4),'little')
                    before=m.reg_read(X.UC_X86_REG_EBP);self.arithmetic.append(dict(PC=hex(address),index=index,interval_before=hex(before),entry=hex(entry),sub_result=hex((before-entry)&0xffffffff)))
    def call(self,address,*args):
        m=self.mu;sp=0x20300008;self.error=None;self.steps=0
        m.mem_write(sp,struct.pack('<5Q',0x30000000,0,0,0,0));m.reg_write(X.UC_X86_REG_RSP,sp)
        for r,v in zip((X.UC_X86_REG_RCX,X.UC_X86_REG_RDX,X.UC_X86_REG_R8,X.UC_X86_REG_R9),args):m.reg_write(r,v&0xffffffffffffffff)
        registers=(X.UC_X86_REG_RBX,X.UC_X86_REG_RBP,X.UC_X86_REG_RSI,X.UC_X86_REG_RDI,X.UC_X86_REG_R12,X.UC_X86_REG_R13,X.UC_X86_REG_R14,X.UC_X86_REG_R15)
        for i,r in enumerate(registers):m.reg_write(r,0x5151515000000000+i)
        for i in range(6,16):m.reg_write(getattr(X,'UC_X86_REG_XMM'+str(i)),0x12340000000000000000000000000000+i)
        m.emu_start(address,0x30000000,timeout=15000000,count=12000000)
        assert not self.error and m.reg_read(X.UC_X86_REG_RIP)==0x30000000,(self.error,hex(m.reg_read(X.UC_X86_REG_RIP)),self.steps)
        assert m.reg_read(X.UC_X86_REG_RSP)==sp+8
        mismatches={m.reg_name(r) if hasattr(m,'reg_name') else str(r):hex(m.reg_read(r)) for i,r in enumerate(registers) if m.reg_read(r)!=0x5151515000000000+i}
        xmm=all(m.reg_read(getattr(X,'UC_X86_REG_XMM'+str(i)))==0x12340000000000000000000000000000+i for i in range(6,16))
        self.calls.append(dict(address=hex(address),steps=self.steps,x64_stack=True,nonvolatile_GP_mismatches=mismatches,nonvolatile_XMM=xmm))
        return m.reg_read(X.UC_X86_REG_RAX)
    def encode(self,bih,raw,stride,batches,tx=0,extended=False):
        assert len(bih)==24 and len(raw)<=1024*1024 and sum(batches)*stride==len(raw)
        m=self.mu;self.input_end=0x20090000+len(raw);m.mem_write(0x20080000,bih);m.mem_write(0x20090000,raw)
        self.stage='start';handle=self.call(0x1800965f0 if extended else 0x180096560,0x20080000,tx,0x30000010,0x11361336)
        assert handle in self.live;offset=0;returns=[]
        for i,rows in enumerate(batches):
            self.stage='write-'+str(i);returns.append(self.call(0x180096b30,handle,0x20090000+offset,stride,rows));offset+=rows*stride
        self.stage='end';returns.append(self.call(0x180097630,handle));assert not self.live
        assert bytes(m.mem_read(0x20080000,len(bih)))==bih and bytes(m.mem_read(0x20090000,len(raw)))==raw
        return dict(returns=returns,events=self.events[:],stream=b''.join(e['data'] for e in self.events))
