"""Execute complete original SD DevParams with actual GC dimensions and explicit configuration fixtures."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import random
import struct
import pefile
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
spec=importlib.util.spec_from_file_location('parameter_reference',HERE.parent/'print-parameters/original.py');old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
OFFSETS=list(range(0xc,0x40,4))+[0x40,0x44,0x4c,0x50,0x54,0x58,0x60,0x68,0x6c,0x70,0x88,0x94,0xb4,0xb8]

class Reference(old.Reference):
    def __init__(self,profile,config,papers):
        super().__init__(profile=profile);self.config=config;self.papers=papers;self.geometry=[]
        raw=(ROOT/'extracted/drv32/HPM1210GC.dll').read_bytes();assert hashlib.sha256(raw).hexdigest()==old.GC_SHA
        gc=pefile.PE(data=raw);imports=[(i.address-0x10000000,i.name.decode() if i.name else str(i.ordinal)) for mod in gc.DIRECTORY_ENTRY_IMPORT for i in mod.imports]
        gc.relocate_image(0x11000000);self.mu.mem_map(0x11000000,(gc.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);self.mu.mem_write(0x11000000,gc.get_memory_mapped_image())
        for i,(rva,name) in enumerate(imports):
            address=0x30008000+16*i;assert address<0x3000f000;self.imports[address]=name;self.put(0x11000000+rva,address)
        sd=pefile.PE(str(ROOT/'extracted/drv32/HPM1210SD.DLL'))
        for module in sd.DIRECTORY_ENTRY_IMPORT:
            for imp in module.imports:
                if imp.name==b'ReportDimensions':self.put(imp.address,0x11065460)
    def hook(self,m,address,size,data):
        name=self.imports.get(address);s=m.reg_read(X.UC_X86_REG_ESP);c=self.config
        if address==0x11065460:
            args=[self.get(s+4+4*i) for i in range(7)];assert args[0]==0x200a0000
            self.geometry.append(dict(x=old.signed(args[1]),y=old.signed(args[2]),unit=old.signed(args[3]),area=list(struct.unpack('<6i',m.mem_read(args[4],24))),paper=list(struct.unpack('<4i',m.mem_read(args[5],16))),alignment=args[6]))
        if name=='SDDMGetPrinter':self.steps+=1;self.ret(0x200d0000 if c[0] else 0,1);return
        if name=='GetPaperSize':
            self.steps+=1;id=old.signed(self.get(s+8));assert id in self.papers
            m.mem_write(self.get(s+12),struct.pack('<4i',*self.papers[id][:4]));self.ret(1,3);return
        if name=='SDDMGetPaperAreaAndSize':
            self.steps+=1;args=[self.get(s+4+4*i) for i in range(5)];assert args[2]==1 and old.signed(args[1]) in self.papers
            row=self.papers[old.signed(args[1])];m.mem_write(args[3],struct.pack('<6i',*row[4:]));m.mem_write(args[4],struct.pack('<4i',*row[:4]));self.ret(1,5);return
        if name=='SDDMGetUnits':self.steps+=1;assert self.text(self.get(s+8))=='Margin' and self.get(s+12)==0;self.ret(c[15],3);return
        if name=='SDDMGetPrinterKeyValue':
            key=self.text(self.get(s+12))
            if key in ('MarginMetric','RotateAble','CopyAble','SSPR'):
                self.steps+=1;args=[self.get(s+4+4*i) for i in range(6)];assert args[1]==2
                if key=='MarginMetric':assert args[3]==3 and args[5]==16;m.mem_write(args[4],struct.pack('<4i',*c[16:20]))
                else:assert args[3]==0 and args[5]==4;self.put(args[4],c[{'RotateAble':3,'CopyAble':4,'SSPR':5}[key]])
                self.events.append(dict(API=name,key=key));self.ret(1,6);return
        if name=='GetPrinterDataA':
            self.steps+=1;args=[self.get(s+4+4*i) for i in range(6)];key=self.text(args[1]);mapping={'DuplexMode':(6,0),'AutoDuplex':(7,1),'ManualDuplex':(8,2),'CourierDark':(10,3)};index,bit=mapping[key]
            present=bool(c[9]&(1<<bit));self.put(args[2],4);self.put(args[5],4)
            if present:self.put(args[3],c[index])
            self.events.append(dict(API=name,key=key,present=present));self.ret(0 if present else 2,6);return
        super().hook(m,address,size,data)
    def observe(self,dm,state):
        m=self.mu;context=bytearray(b'\xa5'*0x300)
        for i,off in enumerate(OFFSETS):struct.pack_into('<I',context,off,state[i])
        for off,value in ((0x170,0x20080000),(0x174,0x20080000+156),(0x150,0x1136),(0x1ac,self.config[11]),(0x1b8,self.config[12]),(0x1e8,0x200e0000 if self.config[13] else 0)):
            struct.pack_into('<I',context,off,value)
        m.mem_write(0x200a0000,bytes(context));m.mem_write(0x20080000,dm);m.mem_write(0x200d0000,struct.pack('<4I',0,0,self.config[1],self.config[2]));self.put(0x200e0018,self.config[14])
        value=self.call(0x1680,0x200a0000);after_context=bytes(m.mem_read(0x200a0000,len(context)));changed={i for i,(a,b) in enumerate(zip(context,after_context)) if a!=b};allowed={o+i for o in OFFSETS for i in range(4)};assert changed<=allowed,sorted(changed-allowed)
        after=bytes(m.mem_read(0x20080000,len(dm)));state_after=[self.get(0x200a0000+off) for off in OFFSETS]
        return value,after,state_after

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--count',type=int,default=656);a=p.parse_args();assert 1<=a.count<=2048;out=a.output.resolve();out.mkdir(exist_ok=False)
    generator=Path(__file__).read_bytes();(out/'reference-source.py').write_bytes(generator);rng=random.Random(11360);wire=bytearray(b'DPREF01\0'+struct.pack('<I',a.count));rows=[]
    papers={1:[1,850,1100,4,1,0,13,17,819,1077],5:[5,850,1400,4,5,0,19,23,823,1369],9:[9,2100,2970,2,9,0,41,59,2053,2909]}
    for index in range(a.count):
        profile=old.profile(index);dm=bytearray(old.mode(index,rng));struct.pack_into('<I',dm,156+0x148,(0,5,9)[index%3]);struct.pack_into('<H',dm,62,index%4)
        struct.pack_into('<I',dm,156+0x180,(0,1,2,0x10,0x100,0x800,0x2000,0x2913)[index%8]);struct.pack_into('<I',dm,156+0x2a0,index%2)
        fields=struct.unpack_from('<I',dm,40)[0]|(0x100 if index%3 else 0)|(0x8000 if index//3%2 else 0);struct.pack_into('<I',dm,40,fields)
        struct.pack_into('<H',dm,54,(-1,0,1,2,3)[index%5]&65535);struct.pack_into('<H',dm,68,index//5%3)
        struct.pack_into('<I',dm,0x78,0 if index%2 else 1)
        if index%3==0:struct.pack_into('<H',dm,56,index%8)
        if index%4==3:struct.pack_into('<HHH',dm,46,256,2970,2100)
        config=[int(index%17!=0),(75,150,300,600,1200)[index%5],index%2,(0,1,2)[index%3],(0,1,2)[index//3%3],index%2,index//2%3,index//3%2,index//5%2,index%16,index%3,index//7%2,index//11%2,index//13%2,index//17%2,(0,100,254,1000)[index//4%4],13,17,23,29]
        if index>=640:profile['resolutions']=[];config[0]=1;config[1]=0;struct.pack_into('<H',dm,58,0)
        state=[rng.getrandbits(32) for _ in OFFSETS];state[18]=(0,1,9)[index//19%3]
        ref=Reference(profile,config,papers);returned,after,state_after=ref.observe(bytes(dm),state)
        cfg=[len(profile['bins']),len(profile['papers']),len(profile['resolutions']),profile['measure'],profile['country'],profile['measure_available'],profile['country_available'],profile['paper'],profile['has_paper'],profile['x'],profile['y'],profile['has_x'],profile['has_y'],profile['fallback_x']]
        cfg+=profile['bins']+profile['papers']+sum((list(v) for v in profile['resolutions']),[])+config+sum(papers.values(),[])
        cfg_bytes=struct.pack('<'+'I'*len(cfg),*(v&0xffffffff for v in cfg));states=[struct.pack('<27I',*v) for v in (state,state_after)]
        wire.extend(struct.pack('<5I',index,returned,len(cfg_bytes),len(dm),len(states[0]))+cfg_bytes+dm+after+b''.join(states))
        rows.append(dict(index=index,returned=returned,instructions=ref.steps,input_sha256=hashlib.sha256(dm).hexdigest(),output_sha256=hashlib.sha256(after).hexdigest(),state_before_sha256=hashlib.sha256(states[0]).hexdigest(),state_after_sha256=hashlib.sha256(states[1]).hexdigest(),geometry=ref.geometry,events=ref.events,stdcall_stack=True,nonvolatile_GP=True,context_changes_bounded=True))
    (out/'cases.bin').write_bytes(wire);result=dict(method='complete-original-SD-DevParams-actual-relocated-GC-ReportDimensions-explicit-configuration-fixtures',SD_sha256=old.SD_SHA,GC_sha256=old.GC_SHA,generator_sha256=hashlib.sha256(generator).hexdigest(),cases=a.count,fixture_bytes=len(wire),fixture_sha256=hashlib.sha256(wire).hexdigest(),rows=rows,configuration_provider_fixture=True,Windows_loader=False,renderer=False,spooler=False)
    (out/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='rows'}))
if __name__=='__main__':main()
