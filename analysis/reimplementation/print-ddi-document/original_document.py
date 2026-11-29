"""Observe SD32 document records using the acquired GC32 tag instructions.

No Windows loader or printer is used. SD is normally PE-relocated to coexist
with GC. Allocation and output callbacks are explicit bounded fixtures.
"""
import hashlib
import json
from pathlib import Path
import struct
import sys
import importlib.util
import pefile
import unicorn
from unicorn import x86_const as X

ROOT=Path(__file__).resolve().parents[3]
REFERENCE=Path(__file__).resolve().parent.parent/'print-ddi-device'
sys.path.insert(0,str(REFERENCE))
spec=importlib.util.spec_from_file_location('device_reference_generator',REFERENCE/'generate.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);devmode=module.devmode


class OriginalDocument:
    def __init__(self):
        self.mu=m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32)
        self.imports={};self.live={};self.heap=0x21000000;self.calls=[];self.events=[];self.writes=[];self.steps=0;self.error=None
        self.images={};index=1
        for name,base,wanted in [('GC',0x10000000,'346efc7fba909b0a8f1d723478c2078f6ff8015e138cb617d92a2b84a789c1e6'),('SD',0x12000000,'54d1114392f917d0b25fa6e39e23b16b85b104e968a2aba43d84e98ea8db83aa')]:
            path=ROOT/('extracted/drv32/HPM1210'+name+('.dll' if name=='GC' else '.DLL'));raw=path.read_bytes();sha=hashlib.sha256(raw).hexdigest()
            assert sha==wanted
            self.images[name]=dict(path=str(path.relative_to(ROOT)),bytes=len(raw),sha256=sha,loaded_base=hex(base))
            pe=pefile.PE(data=raw)
            if pe.OPTIONAL_HEADER.ImageBase!=base:pe.relocate_image(base)
            m.mem_map(base,(pe.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(base,bytes(pe.get_memory_mapped_image()))
            if name=='GC':self.tags={e.name.decode():base+e.address for e in pe.DIRECTORY_ENTRY_EXPORT.symbols if e.name and e.name.startswith(b'ZTag')}
            for module in pe.DIRECTORY_ENTRY_IMPORT:
                for imp in module.imports:
                    symbol=imp.name.decode() if imp.name else str(imp.ordinal)
                    if name=='SD' and symbol in self.tags:target=self.tags[symbol]
                    else:
                        target=0x30000000+16*index;index+=1;assert target<0x30010000
                        self.imports[target]=(module.dll.decode(),symbol)
                    m.mem_write(imp.address,struct.pack('<I',target))
        m.mem_map(0x20000000,0x200000);m.mem_map(0x21000000,0x1000000);m.mem_map(0x30000000,0x10000)
        m.hook_add(unicorn.UC_HOOK_CODE,self.hook)
    def word(self,p):return struct.unpack('<I',self.mu.mem_read(p,4))[0]
    def put(self,p,value):self.mu.mem_write(p,struct.pack('<I',value))
    def returned(self,value,args,stdcall=True):
        m=self.mu;sp=m.reg_read(X.UC_X86_REG_ESP);m.reg_write(X.UC_X86_REG_EAX,value&0xffffffff)
        m.reg_write(X.UC_X86_REG_EIP,self.word(sp));m.reg_write(X.UC_X86_REG_ESP,sp+4+(4*args if stdcall else 0))
    def allocate(self,n,zero=False):
        assert 0<n<=4*1024*1024;p=self.heap;self.heap+=(n+31)&~31;assert self.heap<0x22000000
        self.live[p]=n;self.mu.mem_write(p,(b'\0' if zero else b'\xcd')*n);return p
    def free(self,p):
        if p:assert p in self.live;del self.live[p]
    def hook(self,m,address,size,data):
        self.steps+=1;sp=m.reg_read(X.UC_X86_REG_ESP)
        if address==0x10044ee3:self.returned(self.allocate(self.word(sp+4)),1,False);return
        if address==0x10044cd4:self.free(self.word(sp+4));self.returned(0,1,False);return
        if address in self.imports:
            module,name=self.imports[address];args=[self.word(sp+4+4*i) for i in range(6)]
            if name=='GlobalAlloc':self.returned(self.allocate(args[1],bool(args[0]&64)),2)
            elif name=='GlobalFree':self.free(args[0]);self.returned(0,1)
            elif name=='GetPrinterDataA':
                key=bytes(m.mem_read(args[1],16)).split(b'\0')[0].decode();assert key in ('OrSdFlags','RawMode')
                assert args[4]==4;self.put(args[2],4);self.put(args[3],0);self.put(args[5],4);self.returned(0,6)
                self.events.append(dict(API=name,key=key));return
            elif name=='EngCreatePalette':self.returned(0x44556677,6)
            elif name=='EngDeletePalette':self.returned(1,1)
            elif name=='WritePrinter':
                assert args[0]==0x1136 and 0<args[2]<4*1024*1024
                self.writes.append(bytes(m.mem_read(args[1],args[2])));self.put(args[3],args[2]);self.returned(1,4)
                self.events.append(dict(API=name,bytes=args[2]));return
            else:self.error=dict(unexpected_API=module+'!'+name,PC=hex(address));m.emu_stop();return
            self.events.append(dict(API=name));return
        if not (0x10001000<=address<0x100b0000 or 0x12001000<=address<0x1202a000):
            self.error=dict(outside=hex(address));m.emu_stop()
    def call(self,rva,*args):
        m=self.mu;sp=0x20030000;self.steps=0;self.error=None
        m.mem_write(sp,struct.pack('<'+'I'*(len(args)+1),0x30000000,*args));m.reg_write(X.UC_X86_REG_ESP,sp)
        regs=(X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI)
        for i,r in enumerate(regs):m.reg_write(r,0x51515150+i)
        m.emu_start(0x12000000+rva,0x30000000,count=4000000,timeout=10000000)
        assert not self.error and m.reg_read(X.UC_X86_REG_EIP)==0x30000000,(self.error,hex(m.reg_read(X.UC_X86_REG_EIP)))
        assert m.reg_read(X.UC_X86_REG_ESP)==sp+4+4*len(args)
        assert all(m.reg_read(r)==0x51515150+i for i,r in enumerate(regs))
        value=m.reg_read(X.UC_X86_REG_EAX);self.calls.append(dict(RVA=hex(rva),instructions=self.steps,stdcall_stack=True,nonvolatile_registers=True,returned=value))
        return value
    def enable(self,index=0,dm=None):
        if dm is None:dm=devmode(index,600,0,(1,0,0))
        self.mu.mem_write(0x20080000,dm)
        self.mu.mem_write(0x20090000,'synthetic-port\0'.encode('utf-16le'))
        handle=self.call(0x15220,0x20080000,0x20090000,0,0,304,0x200a0000,300,0x200b0000,0,0,0x1136)
        assert handle in self.live
        surface=0x200c0000+index*128;self.mu.mem_write(surface,bytes(64));self.put(surface+8,handle);self.mu.mem_write(surface+48,b'\x01\0')
        return handle,surface


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir(exist_ok=False)
    model=OriginalDocument();device,surface=model.enable();model.mu.mem_write(0x200d0000,'synthetic-document\0'.encode('utf-16le'))
    assert model.call(0x14c40,surface,0x200d0000,37)
    for i in range(2):assert model.call(0x14b90,surface);assert model.call(0x14bd0,surface)
    assert model.call(0x14d50,surface,0);model.call(0x154e0,device);assert not model.live
    wire=b''.join(model.writes);(a.output/'document.zimf').write_bytes(wire)
    result=dict(images=model.images,method='bounded-SD32-plus-original-GC32-ZTag-with-explicit-heap-output-fixtures',calls=model.calls,events=model.events,write_lengths=list(map(len,model.writes)),bytes=len(wire),sha256=hashlib.sha256(wire).hexdigest())
    (a.output/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
