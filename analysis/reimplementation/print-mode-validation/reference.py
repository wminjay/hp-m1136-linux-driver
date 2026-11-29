"""Original GC mode validation/sign/confirmation, optionally calling real SD validation."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import random
import struct
import sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
spec=importlib.util.spec_from_file_location('devparams_reference',HERE.parent/'print-devparams/reference.py');prior=importlib.util.module_from_spec(spec);spec.loader.exec_module(prior)
old=prior.old

def wide(a):
    size,extra=struct.unpack_from('<HH',a,36);w=bytearray(size+64+extra)
    for i in range(32):w[i*2]=a[i]
    w[64:102]=a[32:70]
    for i in range(32):w[102+2*i]=a[70+i]
    w[166:220]=a[102:156];w[220:size+64]=a[156:size];struct.pack_into('<H',w,68,size+64);w[size+64:]=a[size:]
    return bytes(w)

class Reference(prior.Reference):
    def __init__(self,profile,source):
        super().__init__(profile,[1,600,0]+[0]*17,{1:[1,850,1100,4,1,0,0,0,850,1100],9:[9,2100,2970,2,9,0,0,0,2100,2970]})
        self.source=source;self.child_calls=0;self.queries=[];self.strings={}
    def creturn(self,value,args):
        from unicorn import x86_const as X
        s=self.mu.reg_read(X.UC_X86_REG_ESP);self.mu.reg_write(X.UC_X86_REG_EAX,value&0xffffffff);self.mu.reg_write(X.UC_X86_REG_EIP,self.get(s));self.mu.reg_write(X.UC_X86_REG_ESP,s+4)
    def hook(self,m,address,size,data):
        from unicorn import x86_const as X
        s=m.reg_read(X.UC_X86_REG_ESP);src=self.source;profile=self.profile
        if address==0x11062850:
            self.steps+=1;id=self.get(s+8);keys={0x9d9:'Fields',0xa3c:'PrintQuality',0x9ce:'DefaultRes',0x9d3:'Resolution',0x9d0:'DefaultFeed'};assert id in keys,id
            if id not in self.strings:
                p=0x200f0000+len(self.strings)*128;self.strings[id]=p;m.mem_write(p,keys[id].encode()+b'\0')
            self.creturn(self.strings[id],2);return
        if address==0x110637b0:
            self.steps+=1;args=[self.get(s+4+4*i) for i in range(6)];key=self.text(args[2]);assert args[1]==2
            if key=='Fields':values=src['fields'];assert args[3]==3 and len(values)*4<=args[5];present=len(values);payload=struct.pack('<'+'I'*len(values),*values)
            else:
                present,value={'PrintQuality':(src['quality_present'],src['quality']),'DefaultRes':(profile['has_x'],profile['x']),'Resolution':(src['resolution_present'],src['resolution']),'DefaultFeed':(src['feed_present'],src['feed'])}[key]
                assert args[3]==0 and args[5]==4;payload=struct.pack('<I',value&0xffffffff)
            if present:m.mem_write(args[4],payload)
            self.queries.append(dict(key=key,present=present));self.ret(present,6);return
        if address in (0x11065c60,0x11065e00,0x11065e30,0x11065fa0):
            self.steps+=1;args=[self.get(s+4+4*i) for i in range(3)]
            if address==0x11065c60:assert args[1]==7;values=profile['papers'];out=args[2];n=3
            elif address==0x11065e00:values=src['media'];out=args[1];n=2
            elif address==0x11065e30:values=sum((list(v) for v in profile['resolutions']),[]);out=args[1];n=2
            else:values=src['nup'];out=args[1];assert args[2]==128;n=3
            m.mem_write(out,struct.pack('<'+'I'*len(values),*(v&0xffffffff for v in values)));self.ret(len(values)//2 if address==0x11065e30 else len(values),n);return
        if address==0x110646e0:
            self.steps+=1;id=self.get(s+8);assert id in (1,9);m.mem_write(self.get(s+12),struct.pack('<4i',*self.papers[id][:4]));self.ret(1,3);return
        if address==0x11062d30:
            self.steps+=1;assert self.text(self.get(s+12))=='DefaultPaper';self.put(self.get(s+20),profile['paper']);self.ret(profile['has_paper'],5);return
        if self.imports.get(address)=='GetProcAddress':
            self.steps+=1;assert self.text(self.get(s+8))=='ValidateDevmode';mode=src['child'];self.ret(0x10001670 if mode==1 else 0x3000f100 if mode==2 else 0,2);return
        if address==0x10001670:self.child_calls+=1
        if address==0x3000f100:
            self.steps+=1;self.child_calls+=1;dm=self.get(s+8);private=dm+int.from_bytes(m.mem_read(dm+36,2),'little');self.put(private+0x178,self.get(private+0x178)^0x11223344);self.ret(0,2);return
        if self.imports.get(address)=='SDDMGetPrinterKeyValue' and self.text(self.get(s+12))=='PrintQuality':
            assert src['quality_present'];profile['fallback_x']=src['quality']
        super().hook(m,address,size,data)
    def observe(self,dm):
        size=struct.unpack_from('<H',dm,36)[0];ctx=bytearray(0x300)
        for off,v in ((0x170,0x20080000),(0x174,0x20080000+size),(0x154,0x11000000),(0x154+0xc,0x10000000)):
            struct.pack_into('<I',ctx,off,v)
        struct.pack_into('<I',ctx,0x148+0xc,0x10000000)
        self.mu.mem_write(0x200a0000,bytes(ctx));self.mu.mem_write(0x20080000,dm)
        value=self.call(0x01065680,0x200a0000);after=bytes(self.mu.mem_read(0x20080000,len(dm)))
        # Confirmation is observed separately for the real A and W signatures.
        self.mu.mem_write(0x20100000,wide(after));conf_a=self.call(0x010655e0,0x20080000,0);conf_w=self.call(0x010655e0,0,0x20100000)
        assert after==bytes(self.mu.mem_read(0x20080000,len(dm))) and wide(after)==bytes(self.mu.mem_read(0x20100000,len(wide(after))))
        assert self.call(0x01065570,0x20080000,0)==1; signed=bytes(self.mu.mem_read(0x20080000,len(dm)))
        assert self.call(0x01065570,0,0x20100000)==1 and wide(signed)==bytes(self.mu.mem_read(0x20100000,len(wide(signed))))
        # A one-bit checksum corruption must be rejected and preserved on return.
        damaged=bytearray(signed);damaged[size+0x170]^=1;self.mu.mem_write(0x20080000,bytes(damaged));self.mu.mem_write(0x20100000,wide(damaged))
        assert self.call(0x010655e0,0x20080000,0)==0 and self.call(0x010655e0,0,0x20100000)==0
        assert bytes(damaged)==bytes(self.mu.mem_read(0x20080000,len(dm))) and wide(damaged)==bytes(self.mu.mem_read(0x20100000,len(wide(damaged))))
        return value,after,signed,conf_a,conf_w

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--count',type=int,default=960);a=p.parse_args();assert 1<=a.count<=2048;out=a.output.resolve();out.mkdir(exist_ok=False)
    script=Path(__file__).read_bytes();(out/'reference-source.py').write_bytes(script);rng=random.Random(11361);rows=[];wire=bytearray(b'GMREF01\0'+struct.pack('<I',a.count))
    for index in range(a.count):
        profile=old.profile(index);profile['papers']=[1,9,256] if index%4 else [];profile['resolutions']=[(300,300),(600,600),(600,1200)] if index%5 else []
        source=dict(fields=[list(range(1,33)),[1,5,9,10,11,12,13,14,16,24,25,26],[],[0,33,32]][index%4],media=[1,2,3] if index%3 else [],nup=[0,1,2,4,6,9,16] if index%6 else [],
            quality_present=int(index%3!=0),quality=(-4,300,600)[index%3],resolution_present=int(index%4!=0),resolution=1200,feed_present=int(index%3!=0),feed=7 if index%2 else 256,child=index%3)
        if source['child']==1 and not profile['has_x']:source['quality_present']=1
        size=(156,212,220,423,424)[index//7%5];extra=0x334+index%4;dm=bytearray(rng.randbytes(size+extra));struct.pack_into('<HHHH',dm,32,(0x30a,0x320,0x400,0x401,0x600,0x601)[index//5%6],0,size,extra)
        struct.pack_into('<I',dm,40,0xffffffff);struct.pack_into('<H',dm,46,(0,1,9,5,256)[index%5]);struct.pack_into('<HH',dm,48,2970,2100)
        for off,values in ((54,(0,1,999,1000,65535)),(52,(0,24,25,100,400,401,65535)),(62,(0,1,2,3,4,65535)),(44,(0,1,2,3)),(60,(0,1,2,3)),(68,(0,1,2)),(56,(0,15,16,255,256,65535)),(58,(65532,65533,65534,65535,0,300,600,9999)),(64,(0,300,600,1200))):struct.pack_into('<H',dm,off,values[index%len(values)])
        for off in (124,128):struct.pack_into('<I',dm,off,(0,4,5,255,256,0xffffffff)[index%6])
        struct.pack_into('<I',dm,132,(0,1,3,5,256)[index%5]);struct.pack_into('<I',dm,size,0x4d444453 if index%19 else 0)
        for i in range(17):struct.pack_into('<I',dm,size+0x50+4*i,(0,1,9,5,256)[(index+i)%5])
        struct.pack_into('<I',dm,size+0x148,(0,1,5,256)[index%4]);struct.pack_into('<I',dm,size+0x140,(0,1,2,3,4,16,25)[index%7])
        ref=Reference(profile,source);value,after,signed,conf_a,conf_w=ref.observe(bytes(dm))
        cfg=[len(profile[k]) for k in ('bins','papers','resolutions')]+[profile[k] for k in ('measure','country','measure_available','country_available','paper','has_paper','x','y','has_x','has_y','fallback_x')]
        cfg+=profile['bins']+profile['papers']+sum((list(v) for v in profile['resolutions']),[])
        cfg+=[len(source[k]) for k in ('fields','media','nup')]+[source[k] for k in ('quality_present','quality','resolution_present','resolution','feed_present','feed','child')]+source['fields']+source['media']+source['nup']
        rawcfg=struct.pack('<'+'I'*len(cfg),*(v&0xffffffff for v in cfg));wire.extend(struct.pack('<6I',index,value,conf_a,conf_w,len(rawcfg),len(dm))+rawcfg+dm+after+signed)
        rows.append(dict(index=index,returned=value,confirm_A=conf_a,confirm_W=conf_w,sign_A_W=True,corrupt_A_W_rejected_preserved=True,child=source['child'],child_calls=ref.child_calls,queries=ref.queries,instructions=ref.steps,stdcall_stack=True,nonvolatile_GP=True,input_sha256=hashlib.sha256(dm).hexdigest(),output_sha256=hashlib.sha256(after).hexdigest(),signed_sha256=hashlib.sha256(signed).hexdigest()))
    (out/'cases.bin').write_bytes(wire);result=dict(method='original-GC-validation-sign-confirm-with-real-SD-child-or-explicit-failed-child-fixture',SD_sha256=old.SD_SHA,GC_sha256=old.GC_SHA,generator_sha256=hashlib.sha256(script).hexdigest(),cases=a.count,fixture_bytes=len(wire),fixture_sha256=hashlib.sha256(wire).hexdigest(),rows=rows,configuration_provider_fixture=True,failed_child_fixture=True,Windows_native=False,context_builder=False,renderer=False,spooler=False)
    (out/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='rows'}))
if __name__=='__main__':main()
