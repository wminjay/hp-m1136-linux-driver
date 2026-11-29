"""Original SD parameter leaves and GC dimensions with explicit profile/API fixtures."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import struct
import pefile
import unicorn
from unicorn import x86_const as X

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
SD_SHA='54d1114392f917d0b25fa6e39e23b16b85b104e968a2aba43d84e98ea8db83aa'
GC_SHA='346efc7fba909b0a8f1d723478c2078f6ff8015e138cb617d92a2b84a789c1e6'
def signed(n):return n if n<0x80000000 else n-0x100000000
def muldiv(a,b,c):
    a,b,c=map(signed,(a,b,c))
    if not c:return -1
    p=a*b;negative=(p<0)!=(c<0);q=(abs(p)+abs(c)//2)//abs(c);q=-q if negative else q
    return q if -0x80000000<=q<=0x7fffffff else -1

class Reference:
    def __init__(self,gc=False,profile=None):
        name='HPM1210GC.dll' if gc else 'HPM1210SD.DLL';raw=(ROOT/'extracted/drv32'/name).read_bytes()
        assert hashlib.sha256(raw).hexdigest()==(GC_SHA if gc else SD_SHA)
        pe=pefile.PE(data=raw);self.mu=m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32)
        m.mem_map(0x10000000,(pe.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(0x10000000,pe.get_memory_mapped_image())
        m.mem_map(0x20000000,0x200000);m.mem_map(0x30000000,0x10000)
        self.imports={};self.profile=profile;self.events=[];self.error=None;self.steps=0
        for i,imp in enumerate(imp for mod in pe.DIRECTORY_ENTRY_IMPORT for imp in mod.imports):
            target=0x30000010+i*16;self.imports[target]=imp.name.decode() if imp.name else str(imp.ordinal);m.mem_write(imp.address,struct.pack('<I',target))
        m.hook_add(unicorn.UC_HOOK_CODE,self.hook)
    def get(self,p):return struct.unpack('<I',self.mu.mem_read(p,4))[0]
    def put(self,p,n):self.mu.mem_write(p,struct.pack('<I',n&0xffffffff))
    def ret(self,v,n):
        m=self.mu;s=m.reg_read(X.UC_X86_REG_ESP);m.reg_write(X.UC_X86_REG_EAX,v&0xffffffff);m.reg_write(X.UC_X86_REG_EIP,self.get(s));m.reg_write(X.UC_X86_REG_ESP,s+4+n*4)
    def text(self,p):
        b=bytes(self.mu.mem_read(p,80));return b.split(b'\0')[0].decode('ascii')
    def hook(self,m,address,size,data):
        self.steps+=1
        if address not in self.imports:return
        name=self.imports[address];s=m.reg_read(X.UC_X86_REG_ESP);args=[self.get(s+4+i*4) for i in range(6)];p=self.profile
        if name=='MulDiv':self.events.append(dict(API=name,args=[signed(v) for v in args[:3]]));self.ret(muldiv(*args[:3]),3)
        elif name=='GetLocaleInfoA':
            assert args[0]==0x400 and args[1] in (5,13)
            value=str(p['measure'] if args[1]==13 else p['country']).encode()+b'\0'
            available=p['measure_available'] if args[1]==13 else p['country_available']
            if available:assert len(value)<=args[3];m.mem_write(args[2],value)
            self.events.append(dict(API=name,kind=args[1]));self.ret(len(value) if available else 0,4)
        elif name=='SDDMGetBinList':
            m.mem_write(args[1],struct.pack('<'+'i'*len(p['bins']),*p['bins']));self.ret(len(p['bins']),2)
        elif name=='SDDMGetPaperList':
            assert args[1]==7;m.mem_write(args[2],struct.pack('<'+'i'*len(p['papers']),*p['papers']));self.ret(len(p['papers']),3)
        elif name=='SDDMGetResolutionList':
            rows=sum((list(v) for v in p['resolutions']),[]);m.mem_write(args[1],struct.pack('<'+'i'*len(rows),*rows));self.ret(len(p['resolutions']),2)
        elif name=='SDDMGetProfileInt':
            assert args[1]==2 and self.text(args[2])=='DefaultPaper';self.put(args[4],p['paper']);self.ret(p['has_paper'],5)
        elif name=='SDDMGetPrinterKeyValue':
            key=self.text(args[2]);assert args[1]==2 and args[3]==0 and args[5]==4
            found,value={'DefaultRes':(p['has_x'],p['x']),'PrintQuality':(1,p['fallback_x']),'YResolution':(p['has_y'],p['y'])}[key]
            if found:self.put(args[4],value)
            self.events.append(dict(API=name,key=key,found=found,value=value));self.ret(found,6)
        elif name=='GetPaperSize':
            assert signed(args[1]) in (1,9)
            row=(1,850,1100,4) if args[1]==1 else (9,2100,2970,2)
            m.mem_write(args[2],struct.pack('<4i',*row));self.ret(1,3)
        else:self.error=dict(unexpected_API=name,PC=hex(address));m.emu_stop()
    def call(self,rva,*args):
        m=self.mu;s=0x20030000;m.mem_write(s,struct.pack('<'+'I'*(len(args)+1),0x30000000,*args));m.reg_write(X.UC_X86_REG_ESP,s)
        regs=(X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI)
        for i,r in enumerate(regs):m.reg_write(r,0x51515150+i)
        m.emu_start(0x10000000+rva,0x30000000,count=1000000,timeout=5000000)
        assert not self.error and m.reg_read(X.UC_X86_REG_EIP)==0x30000000,(self.error,hex(m.reg_read(X.UC_X86_REG_EIP)))
        assert m.reg_read(X.UC_X86_REG_ESP)==s+4+len(args)*4
        assert all(m.reg_read(r)==0x51515150+i for i,r in enumerate(regs))
        return m.reg_read(X.UC_X86_REG_EAX)

def profile(index):
    return dict(bins=[1,7] if index%3 else [],papers=[1,9,256] if index%5 else [],resolutions=[(300,300),(600,600),(600,1200)] if index%7 else [],
        measure=0 if index%2 else 1,country=86 if index%2 else 1,measure_available=int(index%4!=0),country_available=int(index%6!=0),paper=9 if index%3 else 1,has_paper=int(index%5!=0),
        x=300 if index%2 else 600,y=1200,has_x=int(index%3!=0),has_y=int(index%4!=0),fallback_x=600)

def mode(index,rng):
    d=bytearray(rng.randbytes(156+0x400));struct.pack_into('<HH',d,36,156,0x400)
    fields=(0,0x200,0x2000,0x2200)[index%4];struct.pack_into('<I',d,40,fields)
    values={46:(1,9,5,256,-1)[index%5],48:((index%4)+1)*100,50:((index%3)+1)*150,56:((index*137)&0xffff),58:(-4,300,600,1200)[index%4],64:(0,300,600,1200)[index%4]}
    for off,value in values.items():struct.pack_into('<H',d,off,value&65535)
    struct.pack_into('<I',d,156+0x140,index%4)
    return bytes(d)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output.resolve();out.mkdir(exist_ok=False)
    generator=Path(__file__).read_bytes();(out/'original-source.py').write_bytes(generator)
    rng=random.Random(1136);wire=bytearray(b'PPREF01\0'+bytes(12));rows=[];counts=[0,0,0]
    for kind,count in ((0,160),(1,1000)):
        for index in range(count):
            prof=profile(index);dm=mode(index,rng)
            if kind==1 and index>=800:
                dm=bytearray(dm);edge=index-800;prof['bins']=[1,2,7];prof['papers']=[1,9];prof['resolutions']=[(300,300),(600,600),(600,1200)]
                struct.pack_into('<I',dm,40,0x2200 if edge%2 else 0)
                struct.pack_into('<H',dm,46,256 if edge%5 else 9)
                struct.pack_into('<HH',dm,48,(0,65535,100,300,1)[edge%5],(0,65535,100,1)[edge%4])
                struct.pack_into('<H',dm,56,(0,1,2,7,8,0x38,0x7fff,0xffff)[edge%8])
                struct.pack_into('<H',dm,58,(300,600,1200,65535)[edge%4])
                struct.pack_into('<H',dm,64,(300,600,1200,0,65535)[edge%5]);dm=bytes(dm)
            ref=Reference(profile=prof);ref.mu.mem_write(0x20080000,dm)
            value=ref.call(0x1660 if kind==0 else 0x1670,0x1136,0x20080000)
            after=bytes(ref.mu.mem_read(0x20080000,len(dm)))
            cfg=[len(prof['bins']),len(prof['papers']),len(prof['resolutions']),prof['measure'],prof['country'],prof['measure_available'],prof['country_available'],prof['paper'],prof['has_paper'],prof['x'],prof['y'],prof['has_x'],prof['has_y'],prof['fallback_x']]
            cfg+=prof['bins']+prof['papers']+sum((list(v) for v in prof['resolutions']),[])
            config=struct.pack('<'+'I'*len(cfg),*(v&0xffffffff for v in cfg))
            wire.extend(struct.pack('<5I',kind,value,len(config),len(dm),len(after))+config+dm+after)
            rows.append(dict(kind=kind,index=index,returned=value,instructions=ref.steps,input_sha256=hashlib.sha256(dm).hexdigest(),output_sha256=hashlib.sha256(after).hexdigest(),events=ref.events,stdcall_stack=True,nonvolatile_GP=True));counts[kind]+=1
    geometries=[]
    for x,y in ((75,75),(150,150),(300,300),(600,600),(1200,1200),(300,600),(600,1200),(1200,600)):
        for unit in (0,1,100,254,1000):
            for paper_unit in (1,2,4):
                for align in (0,1,2,3,8,33):
                    geometries.append((x,y,unit,paper_unit,align))
    geometries.extend([(0,600,0,2,0),(600,0,0,2,0)])
    for index,(x,y,unit,pu,align) in enumerate(geometries):
        paper=(9,2100,2970,pu);left=(31,2,-2)[index%3];top=(47,-2,2)[index%3]
        area=(4,0,left,top,left+2038,top+2876);initial=bytes(rng.randbytes(52));ref=Reference(gc=True)
        ref.mu.mem_write(0x20080000,b'\xa5'*12+initial);ref.mu.mem_write(0x20081000,struct.pack('<4i',*paper));ref.mu.mem_write(0x20082000,struct.pack('<6i',*area))
        value=ref.call(0x65460,0x20080000,x,y,unit,0x20082000,0x20081000,align);after=bytes(ref.mu.mem_read(0x2008000c,52))
        config=struct.pack('<15i',x,y,unit,align,*paper,*area,0)
        wire.extend(struct.pack('<5I',2,value,len(config),52,52)+config+initial+after)
        rows.append(dict(kind=2,index=index,returned=value,instructions=ref.steps,input_sha256=hashlib.sha256(initial).hexdigest(),output_sha256=hashlib.sha256(after).hexdigest(),events=ref.events,stdcall_stack=True,nonvolatile_GP=True));counts[2]+=1
    struct.pack_into('<3I',wire,8,*counts);(out/'cases.bin').write_bytes(wire)
    result=dict(method='original-SD-defaults-validation-and-GC-ReportDimensions-explicit-profile-and-MulDiv-fixtures',generator_sha256=hashlib.sha256(generator).hexdigest(),SD_sha256=SD_SHA,GC_sha256=GC_SHA,counts=counts,fixture_bytes=len(wire),fixture_sha256=hashlib.sha256(wire).hexdigest(),rows=rows,Windows_loader=False,spooler=False,renderer=False)
    (out/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='rows'}))

if __name__=='__main__':main()
