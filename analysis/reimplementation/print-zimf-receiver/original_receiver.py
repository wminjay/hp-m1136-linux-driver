"""Observe original GC32 framing and tag readers with an explicit dispatch sink.

The rendering dispatcher is a fixture: these observations prove framing and tag
access only. They do not execute the Windows renderer, spooler or printer.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import pefile
import unicorn
from unicorn import x86_const as X

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
SHA='346efc7fba909b0a8f1d723478c2078f6ff8015e138cb617d92a2b84a789c1e6'


class Reference:
    def __init__(self):
        raw=(ROOT/'extracted/drv32/HPM1210GC.dll').read_bytes();assert hashlib.sha256(raw).hexdigest()==SHA
        pe=pefile.PE(data=raw);self.mu=m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32)
        m.mem_map(0x10000000,(pe.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(0x10000000,pe.get_memory_mapped_image())
        m.mem_map(0x20000000,0x200000);m.mem_map(0x21000000,0x2000000);m.mem_map(0x30000000,0x10000)
        self.imports={};self.live={};self.heap=0x21000000;self.events=[];self.calls=[];self.error=None;self.steps=0
        self.exports={e.name.decode():0x10000000+e.address for e in pe.DIRECTORY_ENTRY_EXPORT.symbols if e.name}
        for index,(module,imp) in enumerate((module,imp) for module in pe.DIRECTORY_ENTRY_IMPORT for imp in module.imports):
            address=0x30000010+index*16;assert address<0x3000f000
            self.imports[address]=imp.name.decode() if imp.name else str(imp.ordinal);m.mem_write(imp.address,struct.pack('<I',address))
        m.hook_add(unicorn.UC_HOOK_CODE,self.hook)
    def get(self,p):return struct.unpack('<I',self.mu.mem_read(p,4))[0]
    def put(self,p,n):self.mu.mem_write(p,struct.pack('<I',n))
    def ret(self,value,args=0,stdcall=True):
        sp=self.mu.reg_read(X.UC_X86_REG_ESP);self.mu.reg_write(X.UC_X86_REG_EAX,value&0xffffffff)
        self.mu.reg_write(X.UC_X86_REG_EIP,self.get(sp));self.mu.reg_write(X.UC_X86_REG_ESP,sp+4+(4*args if stdcall else 0))
    def alloc(self,n,zero=False):
        assert 0<n<=4*1024*1024;p=self.heap;self.heap+=(n+31)&~31;assert self.heap<0x23000000
        self.live[p]=n;self.mu.mem_write(p,(b'\0' if zero else b'\xcd')*n);return p
    def free(self,p):
        if p:assert p in self.live;del self.live[p]
    def hook(self,m,address,size,data):
        self.steps+=1;sp=m.reg_read(X.UC_X86_REG_ESP)
        if address in (0x10044ee3,0x3000f000):self.ret(self.alloc(self.get(sp+4)),stdcall=False);return
        if address in (0x10044cd4,0x3000f010):self.free(self.get(sp+4));self.ret(0,stdcall=False);return
        if address==0x10034f20:
            context,record,n=[self.get(sp+4+4*i) for i in range(3)]
            header=bytes(m.mem_read(record,n));external=self.get(record+8);pointer=self.get(context+0x28)
            assert external==0 or pointer
            payload=bytes(m.mem_read(pointer,external)) if external else b''
            self.events.append(dict(metadata=header,payload=payload));self.ret(1,stdcall=False);return
        if address in self.imports:
            name=self.imports[address]
            if name=='GlobalAlloc':self.ret(self.alloc(self.get(sp+8),bool(self.get(sp+4)&64)),2)
            elif name=='GlobalFree':self.free(self.get(sp+4));self.ret(0,1)
            elif name=='GetCurrentProcessId':self.ret(1136)
            elif name=='HeapAlloc':assert self.get(sp+4)==0;self.ret(self.alloc(self.get(sp+12)),3)
            elif name=='HeapFree':assert self.get(sp+4)==0;self.free(self.get(sp+12));self.ret(1,3)
            else:self.error=dict(unexpected_API=name,PC=hex(address));m.emu_stop()
            return
        if not 0x10001000<=address<0x100b0000:self.error=dict(outside=hex(address));m.emu_stop()
    def call(self,name,*args):
        m=self.mu;sp=0x20030000;self.steps=0;self.error=None
        m.mem_write(sp,struct.pack('<'+'I'*(len(args)+1),0x30000000,*args));m.reg_write(X.UC_X86_REG_ESP,sp)
        regs=(X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI)
        for i,r in enumerate(regs):m.reg_write(r,0x51515150+i)
        m.emu_start(self.exports[name],0x30000000,count=8000000,timeout=10000000)
        assert not self.error and m.reg_read(X.UC_X86_REG_EIP)==0x30000000,(name,self.error,hex(m.reg_read(X.UC_X86_REG_EIP)))
        assert m.reg_read(X.UC_X86_REG_ESP)==sp+4+4*len(args)
        assert all(m.reg_read(r)==0x51515150+i for i,r in enumerate(regs)),name
        value=m.reg_read(X.UC_X86_REG_EAX);self.calls.append(dict(export=name,instructions=self.steps,stdcall_stack=True,nonvolatile_registers=True,returned=value));return value
    def receive(self,wire,framed):
        context=self.call('ImfStartDoc',0x1136,37);assert context in self.live
        pieces=[wire]
        if framed:
            pieces=[wire[:4]];position=4
            while position<len(wire):
                total,external=struct.unpack_from('<II',wire,position+4);n=total-external
                pieces.append(wire[position:position+n])
                if external:pieces.append(wire[position+n:position+total])
                position+=total
        for piece in pieces:
            self.mu.mem_write(0x20080000,piece);self.put(0x20070000,0xcccccccc)
            assert self.call('ImfWritePrinter',context,0x20080000,len(piece),0x20070000)==1
            assert self.get(0x20070000)==len(piece)
        self.call('ImfEndDoc',context);assert not self.live
        return self.events
    def tag(self,id,type,unit,payload):
        block=self.call('ZTagCreateBlock',0,0);self.mu.mem_write(0x20080000,payload+bytes(4))
        assert self.call('ZTagAddElement',block,id,type,unit,0x20080000,len(payload))==1
        pointer=self.call('ZTagGetBlock',block,0x20070000);raw=bytes(self.mu.mem_read(pointer,self.get(0x20070000)))
        assert self.call('ZTagGetElement',block,id,0x20071000)==1
        actual_id,actual_type,actual_unit,data,n=struct.unpack('<5I',self.mu.mem_read(0x20071000,20));observed=bytes(self.mu.mem_read(data,n))
        unsigned=self.call('ZTagGetUINT',block,id,0xa1b2c3d4);signed=self.call('ZTagGetINT',block,id,0xf8a432eb)
        self.call('ZTagCloseBlock',block);assert not self.live
        return raw,dict(id=actual_id,type=actual_type,unit=actual_unit,bytes=n,sha256=hashlib.sha256(observed).hexdigest(),unsigned=unsigned,signed=signed)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output.resolve();out.mkdir(exist_ok=False)
    records=[];cases=[];source=HERE.parent/'print-ddi-document/original-01'
    tagdefs=[]
    for unit in (1,2,4):
        for type in (0,1,3):
            for value in (0,127,128,65535,65536,0xffffffff):
                if value<1<<(8*unit):tagdefs.append((1,type,unit,value.to_bytes(unit,'little')))
    tagdefs.extend([(512,0,4,bytes.fromhex('ffffffff')),(0xffffffff,4,2,b'\x12\x34\x56'),(7,1,8,bytes(range(8))),
        *[(3,1,2,bytes((i*37)&255 for i in range(n))) for n in (6,65535,65536,65537)]])
    fixture=bytearray(b'PZREF01\0'+struct.pack('<II',10,len(tagdefs)))
    for index in range(10):
        wire=(source/f'case-{index:02d}.zimf').read_bytes();models=[]
        for framed in (False,True):
            model=Reference();events=model.receive(wire,framed);models.append((model,events))
        assert models[0][1]==models[1][1];events=models[0][1];fixture.extend(struct.pack('<III',index,len(wire),len(events))+wire)
        rows=[]
        for event in events:
            meta,payload=event['metadata'],event['payload'];kind,flags=struct.unpack_from('<II',meta,16)
            hashes=[hashlib.sha256(b).digest() for b in (meta,payload)]
            fixture.extend(struct.pack('<4I',len(meta),len(payload),kind,flags)+b''.join(hashes))
            rows.append(dict(metadata_bytes=len(meta),external_bytes=len(payload),kind=kind,flags=flags,metadata_sha256=hashes[0].hex(),external_sha256=hashes[1].hex()))
        cases.append(dict(index=index,source_sha256=hashlib.sha256(wire).hexdigest(),records=rows,runs=[dict(framed=i==1,calls=m.calls) for i,(m,e) in enumerate(models)]))
    for index,(id,type,unit,payload) in enumerate(tagdefs):
        model=Reference();raw,result=model.tag(id,type,unit,payload);assert result['id']==id and result['type']==type and result['unit']==unit and result['bytes']==len(payload)
        fixture.extend(struct.pack('<7I',id,type,unit,len(raw),result['bytes'],result['unsigned'],result['signed'])+bytes.fromhex(result['sha256'])+raw)
        records.append(dict(index=index,wire_bytes=len(raw),wire_sha256=hashlib.sha256(raw).hexdigest(),calls=model.calls,**result))
    (out/'cases.bin').write_bytes(fixture)
    result=dict(method='original-GC32-framing-with-dispatch-fixture-and-original-tag-accessors',original_sha256=SHA,documents=10,
        record_events=sum(len(c['records']) for c in cases),framing_runs=20,tag_cases=len(records),fixture_bytes=len(fixture),fixture_sha256=hashlib.sha256(fixture).hexdigest(),documents_detail=cases,tags=records,renderer_executed=False,spooler_jobs=False)
    (out/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('documents_detail','tags')}))


if __name__=='__main__':main()
