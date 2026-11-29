"""Execute complete original GC standard defaults, descriptor readers and actual SD defaults."""
import argparse,hashlib,importlib.util,json,random,struct
from pathlib import Path
import pefile
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
spec=importlib.util.spec_from_file_location('context_reference',HERE.parent/'print-context/reference.py');prior=importlib.util.module_from_spec(spec);spec.loader.exec_module(prior)
old=prior.old
GC=pefile.PE(str(ROOT/'extracted/drv32/HPM1210GC.dll'))
TABLE=[struct.unpack('<5I',GC.get_data(0xb1060+i*20,20)) for i in range(70)]
KEYS={prior.STRINGS[row[2]&0x3fff]:i for i,row in enumerate(TABLE) if row[2]&0x3fff}
PAPER_KEY=prior.STRINGS[0xa2b]
class ChainReference(prior.Reference):
    def __init__(self,*args):
        super().__init__(*args);self.papers=dict(self.papers)
        for id in (2,255,1234,-1,0xffffffff):self.papers[id]=[-1 if id==0xffffffff else id,2100,2970,2,-1 if id==0xffffffff else id,0,41,59,2053,2909]

class Reference(prior.Reference):
    def __init__(self,profile,env,integers,strings):
        super().__init__(profile,dict(child=1),[0]*20,[1,10,0,19041,2,1136,0,0]+[0]*6)
        self.env=env;self.integers=integers;self.values=strings;self.reads=[];self.defaults_calls=0
        self.put(0x201a006c,self.get(0x110b0050));self.put(0x201a0068,self.get(0x110afe70))
        self.papers=dict(prior.PAPERS);self.papers.update({5:[5,6000,8000,1],8:[8,1000,1100,3]})
    def text(self,p):
        if not p:return ''
        return bytes(self.mu.mem_read(p,1024)).split(b'\0')[0].decode('ascii')
    def string_result(self,out,size,value):
        if not out:return 0
        raw=value.encode('ascii');assert size>0;raw=raw[:size-1];self.mu.mem_write(out,raw+b'\0');return len(raw)
    def read(self,section,key,default,file,string=False):
        profile=0 if section==prior.STRINGS[0x9cd] else 1
        if key in KEYS:index=KEYS[key]
        elif key.startswith(PAPER_KEY) and key[len(PAPER_KEY):].isdigit():index=70+int(key[len(PAPER_KEY):])
        else:raise AssertionError((section,key,file))
        assert 0<=index<87
        self.reads.append(dict(profile=profile,section=section,key=key,index=index,string=string))
        return self.values[profile*87+index] if string else self.integers[profile*87+index] if self.integers[profile*87+index]!=0x80000000 else default
    def hook(self,m,address,size,data):
        esp=m.reg_read(X.UC_X86_REG_ESP);name=self.imports.get(address);e=self.env
        if name=='GetLastError':self.steps+=1;self.ret(0,0);return
        if name=='SetLastError':self.steps+=1;self.ret(0,1);return
        if name=='TlsGetValue':self.steps+=1;self.ret(0x3000f200,1);return
        if address==0x3000f200:self.steps+=1;self.ret(0x201a0000,1);return
        if address==0x11061370:
            self.steps+=1;out=self.get(esp+8)
            if out:m.mem_write(out,struct.pack('<H',e[5]))
            self.ret(1,3);return
        if address==0x110628d0:self.steps+=1;self.creturn(0x20180000 if e[9] else 0,3);return
        if address==0x11062770:
            self.steps+=1;args=[self.get(esp+4+4*i) for i in range(4)];assert args[1] in prior.STRINGS,args[1];n=self.string_result(args[2],args[3],prior.STRINGS[args[1]]);self.ret(n,4);return
        if address==0x110627e0:self.steps+=1;self.creturn(0 if e[10] else 0x20190000,1);return
        if address==0x10001660:self.defaults_calls+=1
        if name=='GetVersionExA':
            self.steps+=1;p=self.get(esp+4);assert self.get(p)==0x94
            if e[0]:m.mem_write(p+4,struct.pack('<4I',e[1],0,0,e[2]))
            self.ret(e[0],1);return
        if name=='GetProcAddress':
            self.steps+=1;proc=self.text(self.get(esp+8));assert proc in ('GetDefaults','GetDefaultsEx');self.procedures.append(proc);self.ret(0x10001660 if proc=='GetDefaults' and e[8] else 0,2);return
        if name in ('GetProfileIntA','GetPrivateProfileIntA'):
            self.steps+=1;args=[self.get(esp+4+4*i) for i in range(4)];section,key=self.text(args[0]),self.text(args[1]);default=args[2];file=self.text(args[3]) if name=='GetPrivateProfileIntA' else ''
            if section=='intl':value=e[6] if key=='iCountry' else e[7];assert key in ('iCountry','iMeasure')
            elif section=='windows':value=e[11] if key=='DeviceNotSelectedTimeout' else e[12];assert key in ('DeviceNotSelectedTimeout','TransmissionRetryTimeout')
            else:value=self.read(section,key,default,file)
            self.ret(value,4 if file else 3);return
        if name in ('GetProfileStringA','GetPrivateProfileStringA'):
            self.steps+=1;args=[self.get(esp+4+4*i) for i in range(6)];section,key,default=map(self.text,args[:3]);file=self.text(args[5]) if name=='GetPrivateProfileStringA' else ''
            value=self.values[-1] if section=='PrinterPorts' else self.read(section,key,default,file,True)
            self.ret(self.string_result(args[3],args[4],value if value is not None else default),6 if file else 5);return
        if name in ('lstrlenA','lstrcpyA'):
            self.steps+=1;a=self.get(esp+4)
            if name=='lstrlenA':self.ret(len(self.text(a)),1)
            else:b=self.get(esp+8);m.mem_write(a,self.text(b).encode()+b'\0');self.ret(a,2)
            return
        if name=='wsprintfA':
            self.steps+=1;out,fmt,a,b=[self.get(esp+4+4*i) for i in range(4)];format_=self.text(fmt);assert format_=='%s%u',format_;raw=(self.text(a)+str(old.signed(b))).encode();m.mem_write(out,raw+b'\0');self.creturn(len(raw),4);return
        if name=='MulDiv':self.steps+=1;self.ret(old.muldiv(*[self.get(esp+4+4*i) for i in range(3)]),3);return
        super().hook(m,address,size,data)
    def observe(self,before):
        e=self.env;m=self.mu;m.mem_write(0x20080000,before)
        m.mem_write(0x201b0000,before[:48]);public_size=self.call(0x01061990,0x201b0000);public_version=int.from_bytes(m.mem_read(0x201b0020,2),'little')
        m.mem_write(0x20170000,b'Fixture printer\0');m.mem_write(0x20171000,b'Fixture device\0');m.mem_write(0x20180000,b'fixture.ini\0')
        printer=struct.pack('<9I',0,0,0x1136,0x10000000,0,0,0x20170000 if e[3] else 0,0,0);m.mem_write(0x200b0000,printer)
        value=self.call(0x01061f30,0x200b0000,0x20080000,0x20171000 if e[4] else 0)
        return value,bytes(m.mem_read(0x20080000,len(before))),public_size,public_version

def definition(index):
    p=old.profile(index);p.update(papers=[1,9,256],bins=[1,7],resolutions=[(300,300),(600,600)])
    os=((0,10,2),(1,3,2),(1,4,2),(1,4,1),(1,5,1),(1,3,0),(1,10,3))[index//4%7]
    e=[*os,int(index%31!=0),int(index%3!=0),(0x300,0x600,0xffff)[index%3],(0,1,2,86)[index%4],index//3%3,int(index%9!=0),int(index%7!=0),int(index%23==0),15+index,45+index]
    numbers=[0x80000000]*174;strings=[None]*174+['driver,port,15,45']
    for profile in range(2):
        for i,row in enumerate(TABLE):
            pos=profile*87+i;key=row[2]&0x3fff
            if not key or (index+i+profile)%4:continue
            if row[3] in (1,4):
                choices=('0','0x1234','077','-1','+42','0xffffffff','2147483648','junk','  -0x80','0x','0XABCdef','999999999999999') if row[3]==1 else ('1,2,3,4,9,10,11,14','1,,9',',1,2','0,33,-1,32','1, 2, 5,32','1,'*40,'','junk,4')
                strings[pos]=choices[(index//4+i+profile)%len(choices)]
            else:numbers[pos]=(0,1,2,255,256,0xffffffff,1234)[(index//4+i+profile)%7]
            if i==5:numbers[pos]=(1,7)[index//8%2]
            if i==6:numbers[pos]=(0,300,600,0xfffffffc)[index//8%4]
            if i==9:numbers[pos]=(0,300,1200)[index//8%3]
        for i in range(17):
            if (index+i+profile)%3==0:numbers[profile*87+70+i]=(1,9,5,8)[(index//3+i+profile)%4]
    strings[-1]=(None,'','driver,port','driver,port,1','driver,port,12,34','d,p, -8tail, +9rest','d,p,2147483648,-2147483649','d,p,x,4','d,p,','d,p,,45')[index%10]
    b=bytearray(random.Random(11362+index).randbytes(2048) if index%2 else bytes(2048));struct.pack_into('<HH',b,36,156,0x334)
    b[:32]=b'Input fixture\0'+bytes(18)
    return p,e,numbers,strings,bytes(b)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--count',type=int,default=512);a=p.parse_args();assert 1<=a.count<=512;out=a.output.resolve();out.mkdir(exist_ok=False);script=Path(__file__).read_bytes();(out/'reference-source.py').write_bytes(script);rows=[];wire=bytearray(b'GSREF01\0'+struct.pack('<I',a.count))
    for index in range(a.count):
        profile,env,numbers,strings,b=definition(index);r=Reference(profile,env,numbers,strings);v,after,ps,pv=r.observe(b);(out/f'case-{index:03d}.before').write_bytes(b);(out/f'case-{index:03d}.after').write_bytes(after)
        chain=b'';chain_row=None
        if index%2==0 and env[3] and env[8] and ps>=136:
            source=dict(fields=list(range(1,33)),media=[1,2,3],nup=[0,1,2,4,6,9,16],quality_present=1,quality=600,resolution_present=1,resolution=600,feed_present=1,feed=7,child=1)
            dp=[1,600,0,1,1,0,0,1,1,15,0,0,0,0,0,100,13,17,23,29];ce=[env[0],env[1],0,19041,env[2],1136,0,1]+[0]*6
            context=ChainReference(dict(profile),source,dp,ce);cv,cm,cc=context.construct(after[:ps+0x334],bytes(0x2e8));assert cv==1;chain=cm+cc
            chain_row=dict(returned=cv,sha256=hashlib.sha256(chain).hexdigest(),instructions=context.steps,paths=context.paths,stdcall_stack=True,nonvolatile_GP=True)
            (out/f'case-{index:03d}.chain').write_bytes(chain)
        cfg=[len(profile[k]) for k in ('bins','papers','resolutions')]+[profile[k] for k in ('measure','country','measure_available','country_available','paper','has_paper','x','y','has_x','has_y','fallback_x')]+profile['bins']+profile['papers']+sum((list(v) for v in profile['resolutions']),[])+env+numbers+[row[2]&0x3fff for row in TABLE]
        config=bytearray(struct.pack('<'+'I'*len(cfg),*(v&0xffffffff for v in cfg)))
        for text_ in strings:
            raw=text_.encode('ascii') if text_ is not None else b'';config.extend(struct.pack('<I',len(raw) if text_ is not None else 0xffffffff)+raw)
        wire.extend(struct.pack('<7I',index,v,ps,pv,len(config),len(b),len(chain))+config+b+after+chain)
        rows.append(dict(index=index,returned=v,public_size=ps,public_version=pv,reads=r.reads,procedures=r.procedures,defaults_calls=r.defaults_calls,instructions=r.steps,input_sha256=hashlib.sha256(b).hexdigest(),output_sha256=hashlib.sha256(after).hexdigest(),chain=chain_row,stdcall_stack=True,nonvolatile_GP=True))
    (out/'cases.bin').write_bytes(wire)
    result=dict(method='complete-original-GC-standard-defaults-with-original-descriptor-readers-and-SD-defaults-explicit-configuration-fixtures',GC_sha256=old.GC_SHA,SD_sha256=old.SD_SHA,generator_sha256=hashlib.sha256(script).hexdigest(),cases=a.count,rows=rows,fixture_bytes=len(wire),fixture_sha256=hashlib.sha256(wire).hexdigest(),configuration_provider_fixture=True,CRT_TLS_fixture=True,Windows_native=False,renderer=False,spooler=False)
    (out/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='rows'}))
if __name__=='__main__':main()
