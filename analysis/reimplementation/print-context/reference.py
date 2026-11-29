"""Execute original complete GC context construction with original GC/SD validation and SD DevParams."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import pefile
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
spec=importlib.util.spec_from_file_location('mode_reference',HERE.parent/'print-mode-validation/reference.py');mode=importlib.util.module_from_spec(spec);spec.loader.exec_module(mode)
old=mode.old

def resource_strings():
    p=pefile.PE(str(ROOT/'extracted/drv32/HPM1210GC.dll'));result={}
    for type_ in p.DIRECTORY_ENTRY_RESOURCE.entries:
        if type_.id!=6:continue
        for block in type_.directory.entries:
            entry=block.directory.entries[0].data.struct;b=p.get_data(entry.OffsetToData,entry.Size);offset=0
            for i in range(16):
                n=int.from_bytes(b[offset:offset+2],'little');offset+=2;text=b[offset:offset+n*2].decode('utf-16le');offset+=n*2
                if text:result[(block.id-1)*16+i]=text
    return result
STRINGS=resource_strings()
PAPERS={1:[1,850,1100,4,1,0,13,17,819,1077],9:[9,2100,2970,2,9,0,41,59,2053,2909],257:[257,2100,2970,2,257,0,41,59,2053,2909],256:[256,2100,2980,2,256,0,41,59,2053,2919]}

class Reference(mode.Reference):
    def __init__(self,profile,source,dp,environment):
        super().__init__(profile,source);self.config=dp;self.papers=PAPERS;self.environment=environment;self.calls=[];self.procedures=[];self.context_address=0;self.paths=[]
    def hook(self,m,address,size,data):
        s=m.reg_read(X.UC_X86_REG_ESP);name=self.imports.get(address)
        paths={0x1105eda0:'nup',0x1105f8a0:'alternate',0x1105f3d0:'poster',0x1105f1c0:'scale'}
        if address in paths:self.paths.append(paths[address])
        if address==0x11062850:
            self.steps+=1;id=self.get(s+8);assert id in STRINGS,id
            if id not in self.strings:
                p=0x200f0000+len(self.strings)*128;self.strings[id]=p;raw=STRINGS[id].encode('ascii');assert len(raw)<128;m.mem_write(p,raw+b'\0')
            self.creturn(self.strings[id],2);return
        if address==0x11065c60:
            self.steps+=1;out=self.get(s+12);values=self.profile['papers']
            if out:m.mem_write(out,struct.pack('<'+'I'*len(values),*values))
            self.ret(len(values),3);return
        if address in (0x110646e0,):
            self.steps+=1;id=self.get(s+8);assert id in self.papers,id;m.mem_write(self.get(s+12),struct.pack('<4i',*self.papers[id][:4]));self.ret(1,3);return
        if address==0x11064a80:
            self.steps+=1;args=[self.get(s+4+4*i) for i in range(5)];id=old.signed(args[1]);assert id in self.papers
            paper=list(self.papers[id][:4]);area=list(self.papers[id][4:])
            if not args[2]:
                w,h=paper[1:3];l,t,r,b=area[2:];paper[1:3]=[h,w];area[2:]=[h-b,l,h-t,r]
            if args[3]:m.mem_write(args[3],struct.pack('<6i',*area))
            if args[4]:m.mem_write(args[4],struct.pack('<4i',*paper))
            self.calls.append(dict(API='paper-area-fixture',paper=id,orientation=args[2]));self.ret(1,5);return
        if address==0x11063e60:
            self.steps+=1;args=[self.get(s+4+4*i) for i in range(5)];self.calls.append(dict(API='profile-section-fixture',key=STRINGS.get(args[2],str(args[2]))));value=self.environment[8+(args[2]-0x9dd)+1] if args[2] in (0x9dd,0x9de,0x9df) else 0;self.ret(int(bool(value)),5);return
        if address==0x11064170:
            self.steps+=1;args=[self.get(s+4+4*i) for i in range(7)];key=self.text(args[3]);self.calls.append(dict(API='profile-subkey-fixture',key=key,section=self.text(args[2])));mapping=[0x9c8,0x9dd,0x9de,0x9df,0x9c9,0x9ca];ids=[i for i in mapping if STRINGS[i]==key];assert len(ids)==1;value=self.environment[8+mapping.index(ids[0])]
            if value:self.put(args[5],value)
            self.ret(int(bool(value)),7);return
        if address==0x11065460:
            args=[self.get(s+4+4*i) for i in range(7)];assert args[0]==self.context_address
            self.geometry.append(dict(x=old.signed(args[1]),y=old.signed(args[2]),unit=old.signed(args[3]),area=list(struct.unpack('<6i',m.mem_read(args[4],24))),paper=list(struct.unpack('<4i',m.mem_read(args[5],16))),alignment=args[6]))
            old.Reference.hook(self,m,address,size,data);return
        if name=='GetVersionExA':
            self.steps+=1;p=self.get(s+4);assert self.get(p)==0x94
            if self.environment[0]:m.mem_write(p+4,struct.pack('<4I',*self.environment[1:5]))
            self.ret(self.environment[0],1);return
        if name=='GetCurrentProcessId':self.steps+=1;self.ret(self.environment[5],0);return
        if name=='GetPrivateProfileIntA':
            self.steps+=1;assert self.text(self.get(s+4))=='DDMINFO' and self.text(self.get(s+8))=='ObjectRotation';self.ret(self.environment[6],4);return
        if name=='GetProcAddress':
            self.steps+=1;proc=self.text(self.get(s+8));self.procedures.append(proc)
            assert proc in ('ValidateDevmode','DevParams'),proc;self.ret(0x10001670 if proc=='ValidateDevmode' else 0x10001680 if self.environment[7] else 0,2);return
        super().hook(m,address,size,data)
    def construct(self,dm,context):
        self.context_address=0x20080000+len(dm);self.mu.mem_write(0x20080000,dm+context)
        prn=struct.pack('<9I',0,0,0x1136,0x10000000,0,0,0x200d0000,0,0);self.mu.mem_write(0x200b0000,prn)
        self.mu.mem_write(0x200d0000,struct.pack('<4I',0,0,self.config[1],self.config[2]));self.put(0x200e0018,self.config[14])
        value=self.call(0x0105f980,0x200b0000,0x20080000)
        return value,bytes(self.mu.mem_read(0x20080000,len(dm))),bytes(self.mu.mem_read(self.context_address,len(context)))

def definition(index):
    group=index//5
    profile=old.profile(index);profile.update(bins=[1,7],papers=[1,9,257,256],resolutions=[(300,300),(600,600),(1200,1200)],has_x=1,x=600,has_y=1,y=600,has_paper=1,paper=9)
    src=dict(fields=list(range(1,33)),media=[1,2,3],nup=[0,1,2,3,4,6,8,9,12,16,25],quality_present=1,quality=600,resolution_present=1,resolution=600,feed_present=1,feed=7,child=1)
    dp=[int(not 104<=group<112),(75,150,300,600,1200)[group%5],index%2,index%2,1,index%2,group%2,group//2%2,group//3%2,index%16,group%2,group%2,group//2%2,group%2,group//2%2,(0,100,254,1000)[group%4],13,17,23,29];env=[int(group%7!=0),10+group%2,group%3,19041+group,2,1136+group,index%2,int(group<112)]+[0 if group%3==0 else (i+1)*16+group for i in range(6)]
    dm=bytearray(156+0x334);struct.pack_into('<4H',dm,32,0x401,0,156,0x334);struct.pack_into('<I',dm,40,0xffffffff)
    for off,value in ((44,1),(46,9),(48,2970),(50,2100),(52,100),(54,1),(56,7),(58,600),(60,1),(62,1),(64,600),(68,0)):struct.pack_into('<H',dm,off,value)
    private=156;struct.pack_into('<III',dm,private,0x4d444453,0x600,0x600)
    for i in range(17):struct.pack_into('<I',dm,private+0x50+i*4,9)
    values={0x140:1,0x14c:100,0x144:(0,1,2,4,8,15,0xa0,0xff,0x8000,0x80a0)[group%10],0x15c:((0,20,75,100,255)[group%5]<<24)|0x101,0x174:0x334,0x180:(0,2,0x10,0x100,0x800,0x2000,0x2913)[group%7],0x2a0:group%2,0x150:int(group>=104),0xa0:0x2000 if group%4==3 else 0}
    kind=index%5
    struct.pack_into('<H',dm,44,1+group%2);struct.pack_into('<HH',dm,58,(300,600,1200)[group%3],1+group%2);struct.pack_into('<H',dm,64,(300,600,1200)[group%3])
    if kind!=4:
        struct.pack_into('<H',dm,54,1+group%5);struct.pack_into('<H',dm,62,1+group%3);struct.pack_into('<H',dm,68,group%2)
    if kind==1:values[0x140]=(2,3,4,6,8,9,12,16,25)[group%9]
    elif kind==2:values[0x148]=1
    elif kind==3:
        if group%2:values[0x14c]=(25,50,125,200,400)[group%5]
        else:struct.pack_into('<H',dm,52,(25,50,125,200,400)[group%5])
    elif kind==4:
        x,y=((2,2),(3,1),(1,3),(2,3),(3,2),(4,4))[group%6];values[0x15c]=x|(y<<8)|((0,10,75,255)[group%4]<<16);values[0x180]=0;values[0x2a0]=0
    if kind==0 and group%11 in (0,1):
        struct.pack_into('<HHH',dm,46,256,2970+(10 if group%11 else 0),2100)
    for off,value in values.items():struct.pack_into('<I',dm,private+off,value)
    context=bytearray(0x2e8)
    for off,value in ((0xb8,(0,8,0x100,0x2000)[group%4]),(0xc4,2 if group//4%2 else 0),(0x1ac,dp[11]),(0x1b8,dp[12]),(0x1e8,0x200e0000 if dp[13] else 0),(0x1d8,index%2),(0x1dc,0x100 if group%3 else 0),(0xbc,150 if group%5==1 else 0),(0xc0,300 if group%5==1 else 0)):
        struct.pack_into('<I',context,off,value)
    if kind==1:struct.pack_into('<H',context,0x1c6,(0,1,2)[group%3])
    if group%5==2:
        for off in (0x84,0xec,0xf0,0xf4,0xdc,0xe4):struct.pack_into('<I',context,off,0x1234+off)
    if group>=104:
        struct.pack_into('<13i',context,0xc,210,297,4800,6800,4960,7016,80,100,600,300,200,100,223)
        struct.pack_into('<I',context,0x60,group%2)
    return profile,src,dp,env,bytes(dm),bytes(context)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--count',type=int,default=640);a=p.parse_args();assert 1<=a.count<=640;out=a.output.resolve();out.mkdir(exist_ok=False)
    script=Path(__file__).read_bytes();(out/'reference-source.py').write_bytes(script);rows=[];wire=bytearray(b'PCREF01\0'+struct.pack('<I',a.count))
    for index in range(a.count):
        profile,source,dp,env,dm,context=definition(index);ref=Reference(profile,source,dp,env);value,after,ctx=ref.construct(dm,context)
        (out/f'case-{index:03d}.before').write_bytes(dm+context);(out/f'case-{index:03d}.after').write_bytes(after+ctx)
        cfg=[len(profile['bins']),len(profile['papers']),len(profile['resolutions']),profile['measure'],profile['country'],profile['measure_available'],profile['country_available'],profile['paper'],profile['has_paper'],profile['x'],profile['y'],profile['has_x'],profile['has_y'],profile['fallback_x']]
        cfg+=profile['bins']+profile['papers']+sum((list(v) for v in profile['resolutions']),[])
        cfg+=[len(source['fields']),len(source['media']),len(source['nup']),source['quality_present'],source['quality'],source['resolution_present'],source['resolution'],source['feed_present'],source['feed'],source['child']]+source['fields']+source['media']+source['nup']+dp+env
        config=struct.pack('<'+'I'*len(cfg),*(v&0xffffffff for v in cfg));wire.extend(struct.pack('<4I',index,value,len(config),len(dm)+len(context))+config+dm+context+after+ctx)
        rows.append(dict(index=index,returned=value,mode_sha256=hashlib.sha256(after).hexdigest(),context_sha256=hashlib.sha256(ctx).hexdigest(),geometry=ref.geometry,queries=ref.queries,calls=ref.calls,procedures=ref.procedures,paths=ref.paths,instructions=ref.steps,stdcall_stack=True,nonvolatile_GP=True))
    (out/'cases.bin').write_bytes(wire)
    result=dict(method='complete-original-GC-GetDDMInfo-with-original-GC-SD-validation-and-SD-DevParams-explicit-configuration-fixtures',SD_sha256=old.SD_SHA,GC_sha256=old.GC_SHA,cases=a.count,rows=rows,generator_sha256=hashlib.sha256(script).hexdigest(),fixture_bytes=len(wire),fixture_sha256=hashlib.sha256(wire).hexdigest(),configuration_provider_fixture=True,Windows_native=False,renderer=False,spooler=False)
    (out/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='rows'}))
if __name__=='__main__':main()
