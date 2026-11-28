"""Bounded SD32 PDEV/capability observations with explicit imported API fixtures."""
import hashlib
from pathlib import Path
import struct
import pefile
import unicorn
from unicorn import x86_const as X

ROOT=Path(__file__).resolve().parents[3]
SHA='54d1114392f917d0b25fa6e39e23b16b85b104e968a2aba43d84e98ea8db83aa'


class OriginalDevice:
    def __init__(self,flags=0):
        raw=(ROOT/'extracted/drv32/HPM1210SD.DLL').read_bytes();assert hashlib.sha256(raw).hexdigest()==SHA
        pe=pefile.PE(data=raw);self.mu=m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32)
        m.mem_map(0x10000000,(pe.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(0x10000000,pe.get_memory_mapped_image())
        m.mem_map(0x20000000,0x200000);m.mem_map(0x21000000,0x200000);m.mem_map(0x30000000,0x10000)
        self.imports={};index=1
        for module in pe.DIRECTORY_ENTRY_IMPORT:
            for imp in module.imports:
                target=0x30000000+16*index;index+=1;assert target<0x30010000
                self.imports[target]=(module.dll.decode(),imp.name.decode() if imp.name else str(imp.ordinal))
                m.mem_write(imp.address,struct.pack('<I',target))
        self.heap=0x21000000;self.live={};self.flags=flags;self.events=[];self.calls=[];self.steps=0;self.error=None
        m.hook_add(unicorn.UC_HOOK_CODE,self.hook)
    def word(self,p):return struct.unpack('<I',self.mu.mem_read(p,4))[0]
    def returned(self,value,arguments):
        m=self.mu;sp=m.reg_read(X.UC_X86_REG_ESP);m.reg_write(X.UC_X86_REG_EAX,value&0xffffffff)
        m.reg_write(X.UC_X86_REG_EIP,self.word(sp));m.reg_write(X.UC_X86_REG_ESP,sp+4+arguments*4)
    def hook(self,m,address,size,data):
        self.steps+=1
        if address in self.imports:
            module,name=self.imports[address];sp=m.reg_read(X.UC_X86_REG_ESP)
            if name=='GlobalAlloc':
                flags,n=self.word(sp+4),self.word(sp+8);assert 0<n<=131070
                p=self.heap;self.heap+=(n+31)&~31;assert self.heap<0x21200000
                self.live[p]=n;m.mem_write(p,(b'\0' if flags&64 else b'\xcd')*n);self.returned(p,2)
            elif name=='GlobalFree':
                p=self.word(sp+4);assert p in self.live;del self.live[p];self.returned(0,1)
            elif name=='GetPrinterDataA':
                args=[self.word(sp+4+4*i) for i in range(6)];assert bytes(m.mem_read(args[1],10))==b'OrSdFlags\0'
                m.mem_write(args[2],struct.pack('<I',4));m.mem_write(args[3],struct.pack('<I',self.flags));m.mem_write(args[5],struct.pack('<I',4));self.returned(0,6)
            elif name=='EngCreatePalette':self.returned(0x44556677,6)
            elif name=='EngDeletePalette':self.returned(1,1)
            else:
                self.error=dict(unexpected_API=module+'!'+name,PC=hex(address));m.emu_stop();return
            self.events.append(dict(module=module,name=name));return
        if not 0x10001000<=address<0x1002a000:
            self.error=dict(outside=hex(address));m.emu_stop()
    def call(self,rva,*args):
        m=self.mu;sp=0x20030000;self.steps=0;self.error=None
        m.mem_write(sp,struct.pack('<'+'I'*(1+len(args)),0x30000000,*args));m.reg_write(X.UC_X86_REG_ESP,sp)
        regs=(X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI)
        for i,r in enumerate(regs):m.reg_write(r,0x51515150+i)
        m.emu_start(0x10000000+rva,0x30000000,count=2000000,timeout=10000000)
        assert not self.error and m.reg_read(X.UC_X86_REG_EIP)==0x30000000,(self.error,hex(m.reg_read(X.UC_X86_REG_EIP)))
        assert m.reg_read(X.UC_X86_REG_ESP)==sp+4+len(args)*4
        assert all(m.reg_read(r)==0x51515150+i for i,r in enumerate(regs))
        self.calls.append(dict(RVA=hex(rva),instructions=self.steps,stdcall_stack=True,nonvolatile_registers=True))
        return m.reg_read(X.UC_X86_REG_EAX)
    def observe(self,dm):
        m=self.mu;m.mem_write(0x20080000,dm);m.mem_write(0x20090000,'synthetic-port\0'.encode('utf-16le'))
        m.mem_write(0x200a0000,b'\xa5'*320);m.mem_write(0x200b0000,b'\xa5'*320);m.mem_write(0x200c0000,b'\xa5'*24)
        handle=self.call(0x15220,0x20080000,0x20090000,6,0x200c0000,304,0x200a0000,300,0x200b0000,0,0,0x1136)
        assert handle in self.live
        result=dict(caps=bytes(m.mem_read(0x200a0000,304)),info=bytes(m.mem_read(0x200b0000,300)),patterns=bytes(m.mem_read(0x200c0000,24)),copies=struct.unpack('<i',m.mem_read(handle+0x188,4))[0],calls=self.calls[:])
        self.call(0x154e0,handle);assert not self.live
        assert bytes(m.mem_read(0x20080000,len(dm)))==dm
        result['calls']=self.calls[:];result['API_events']=self.events[:];return result
