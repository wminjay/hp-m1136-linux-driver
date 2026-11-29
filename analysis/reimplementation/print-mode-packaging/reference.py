"""Execute original SU DrvDocumentEvent, A/W converters and actual GC/SD computation."""
import argparse,hashlib,importlib.util,json,struct
from pathlib import Path
import pefile
import unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
spec=importlib.util.spec_from_file_location('context_reference',HERE.parent/'print-context/reference.py');prior=importlib.util.module_from_spec(spec);spec.loader.exec_module(prior)
old=prior.old
SU_RAW=(ROOT/'extracted/drv32/HPM1210SU.DLL').read_bytes();SU_SHA=hashlib.sha256(SU_RAW).hexdigest()
spec=importlib.util.spec_from_file_location('original_device',HERE.parent/'print-ddi-device/original_device.py');device=importlib.util.module_from_spec(spec);spec.loader.exec_module(device)

def wide(a):
    b=bytearray(prior.mode.wide(a));b[62:64]=bytes(2);b[164:166]=bytes(2)
    size,extra=struct.unpack_from('<HH',b,68);p=bytearray(b[size:]);struct.pack_into('<I',p,0x174,extra);struct.pack_into('<I',p,0x170,0)
    checksum=sum(v+extra//4-i-1 for i,(v,) in enumerate(struct.iter_unpack('<I',p[:extra//4*4])))&0xffffffff;struct.pack_into('<I',p,0x170,checksum);b[size:]=p;return bytes(b)

class Reference(prior.Reference):
    def __init__(self,profile,source,dp,environment,control,fallback):
        super().__init__(profile,source,dp,environment);self.control=control;self.fallback=fallback;self.api=[];self.live={};self.output_bytes=0;self.codecs=[];self.begins=0;self.ends=0;self.defaults=[];self.fault=None
        p=pefile.PE(data=SU_RAW);imports=[(i.address-0x10000000,i.name.decode() if i.name else str(i.ordinal)) for mod in p.DIRECTORY_ENTRY_IMPORT for i in mod.imports];p.relocate_image(0x12000000);self.mu.mem_map(0x12000000,(p.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);self.mu.mem_write(0x12000000,p.get_memory_mapped_image());self.mu.mem_map(0x30010000,0x10000)
        for i,(rva,name) in enumerate(imports):address=0x30010010+16*i;assert address<0x30020000;self.imports[address]=name;self.put(0x12000000+rva,address)
        for offset,address in ((0x15b3c8,0x1105f980),(0x15b3d0,0x110655e0),(0x15b3cc,0x11065570)):self.put(0x12000000+offset,address)
    def codec(self,to_wide,args):
        m=self.mu
        if to_wide:cp,flags,src,count,dst,capacity=args;unit=1
        else:cp,flags,src,count,dst,capacity,default,used=args;unit=2;assert not default and not used
        assert cp==flags==0 and count==0xffffffff
        raw=bytearray()
        for i in range(1024):
            b=bytes(m.mem_read(src+i*unit,unit));raw.extend(b)
            if not any(b):break
        else:raise AssertionError('unterminated conversion fixture')
        if to_wide:
            result=bytes(raw).decode('cp1252',errors='replace').encode('utf-16le');n=len(result)//2
        else:
            result=bytes(raw).decode('utf-16le').encode('cp1252',errors='replace');n=len(result)
        if n<=capacity:m.mem_write(dst,result);value=n
        else:value=0
        self.codecs.append(dict(to_wide=to_wide,input=bytes(raw).hex(),returned=value,capacity=capacity));return value
    def hook(self,m,address,size,data):
        sp=m.reg_read(X.UC_X86_REG_ESP);name=self.imports.get(address);c=self.control
        if address==0x1200f310:
            self.steps+=1;self.begins+=1;out=self.get(sp+4)
            if c[4]:
                m.mem_write(out,bytes(0x3c));m.mem_write(out+0x18,struct.pack('<9I',0,0,0x1136,0x10000000,0,0,0x200d0000,0,0));m.mem_write(0x200d0000,struct.pack('<4I',0,0,self.config[1],self.config[2]));self.put(0x200e0018,self.config[14])
            self.ret(c[4],5);return
        if address==0x1200f030:self.steps+=1;self.ends+=1;self.ret(0,1);return
        if address==0x1200e1d0:
            self.steps+=1;args=[self.get(sp+4+4*i) for i in range(6)];flags=args[5];self.defaults.append(flags);assert flags in (0,2)
            if not flags:value=c[5] if c[5]!=0xffffffff else len(self.fallback)
            else:
                value=c[6]
                if value==1:m.mem_write(args[3],self.fallback)
            self.ret(value,6);return
        if address==0x1105f980:self.context_address=self.get(sp+8)+int.from_bytes(m.mem_read(self.get(sp+8)+36,2),'little')+int.from_bytes(m.mem_read(self.get(sp+8)+38,2),'little')
        if name in ('WideCharToMultiByte','MultiByteToWideChar'):
            self.steps+=1;n=6 if name=='MultiByteToWideChar' else 8;args=[self.get(sp+4+4*i) for i in range(n)];self.ret(self.codec(n==6,args),n);return
        if name=='LocalAlloc':
            self.steps+=1;flags,n=self.get(sp+4),self.get(sp+8);assert flags==64 and 0<n<=0x4000;p=0 if c[7] else 0x20140000
            if p:m.mem_write(p,bytes(n));self.live[p]=(0,n)
            self.api.append(dict(API=name,bytes=n,success=bool(p)));self.ret(p,2);return
        if name=='LocalFree':
            self.steps+=1;p=self.get(sp+4);assert self.live.pop(p)[0]==0;self.api.append(dict(API=name));self.ret(0,1);return
        if name=='GetProcessHeap':self.steps+=1;self.ret(0x11361136,0);return
        if name=='HeapAlloc':
            self.steps+=1;heap,flags,n=[self.get(sp+4+4*i) for i in range(3)];assert heap==0x11361136 and flags==8 and n<0x8000;p=0 if c[8] else 0x20150000
            if p:m.mem_write(p,bytes(n));self.live[p]=(1,n);self.output_bytes=n
            self.api.append(dict(API=name,bytes=n,success=bool(p)));self.ret(p,3);return
        if name=='HeapFree':
            self.steps+=1;heap,flags,p=[self.get(sp+4+4*i) for i in range(3)];assert heap==0x11361136 and not flags and p in self.live and self.live[p][0]==1
            if not c[9]:del self.live[p]
            self.api.append(dict(API=name,success=not bool(c[9])));self.ret(int(not c[9]),3);return
        super().hook(m,address,size,data)
    def observe(self,w):
        c=self.control;m=self.mu;m.mem_write(0x20100000,w);m.mem_write(0x20120000,struct.pack('<4I',c[2],0x20130010,0x20100000 if c[3]==1 else c[3],0));m.mem_write(0x20130010,'fixture\0'.encode('utf-16le'));self.put(0x20130000,0xa5a5a5a5)
        if c[0]==3:self.put(0x20120000,0x20100000 if c[3]==1 else c[3])
        try:value=self.call(0x020458c0,0x1136,0,c[0],c[1],0x20120000,4,0x20130000)
        except unicorn.UcError as error:
            pc=m.reg_read(X.UC_X86_REG_EIP);divisor=m.reg_read(X.UC_X86_REG_ECX)
            assert error.errno==unicorn.UC_ERR_EXCEPTION and pc in (0x1105f52a,0x1105f5d0) and divisor==0,(str(error),hex(pc),divisor)
            self.fault=dict(error='UC_ERR_EXCEPTION',PC=pc,GC_RVA=pc-0x11000000,divisor=divisor);value=0
        output=self.get(0x20130000);packed=bytes(m.mem_read(output,self.output_bytes)) if value==1 and output==0x20150000 else b'';assert bool(packed)==bool(value==1)
        after=bytes(m.mem_read(0x20100000,len(w)));before_post=dict(self.live);post=[]
        if packed:
            for event,p in ((2,0x20150000),(4,0),(2,2)):
                self.put(0x20120000,p);post.append(self.call(0x020458c0,0x1136,0,event,4,0x20120000,0,0))
        return value,after,packed,post,before_post
    def conversions(self,w):
        m=self.mu;m.mem_write(0x20100000,w);m.mem_write(0x20170000,b'\xa5'*4096);m.mem_write(0x20180000,b'\x5a'*4096)
        assert self.call(0x0200df20,0x20100000,0x20170000)==0x20170000
        n=len(w)-64;ansi=bytes(m.mem_read(0x20170000,n));assert self.call(0x0200dfd0,0x20170000,0x20180000)==0x20180000;roundtrip=bytes(m.mem_read(0x20180000,len(w)))
        saved=self.control[7];self.control[7]=0;address=self.call(0x0200df20,0x20100000,0);assert self.live[address]==(0,len(w));allocated_a=bytes(m.mem_read(address,len(w)));del self.live[address]
        address=self.call(0x0200dfd0,0x20170000,0);assert self.live[address]==(0,len(w));allocated_w=bytes(m.mem_read(address,len(w)));del self.live[address];self.control[7]=saved
        self.api=[];self.codecs=[];return ansi+roundtrip+allocated_a+allocated_w

def definition(index):
    refindex=index if index<320 else index+160
    profile,source,dp,env,a,ctx=prior.definition(refindex);a=bytearray(a);a[:32]=b'Fixture \xe9\x80\0'+bytes(21);a[70:102]=b'Paper\0'+bytes(26)
    w=bytearray(wide(bytes(a)));fallback=wide(bytes(a));control=[1 if index//5%2==0 else 3,16,0,1,1,0xffffffff,1,0,0,0]
    variant=index//5%16
    if variant==1:control[3]=0
    elif variant==2:w[220+0x170]^=1
    elif variant==3:struct.pack_into('<H',w,64,0x601)
    elif variant==4:control[1]=15
    elif variant==5:control[0]=1;control[2]=1
    elif variant==6:control[4]=0
    elif variant==7:control[7]=1
    elif variant==8:control[8]=1
    elif variant==9:control[9]=1
    elif variant==10:control[3]=0;control[5]=0
    elif variant==11:control[3]=0;control[6]=2
    elif variant==12:control[0]=3;control[3]=2
    elif variant==13:control[0]=5
    elif variant==14:control[0]=0
    if index%7==0:w[:64]=('x'*32).encode('utf-16le');w[102:166]=('y'*32).encode('utf-16le')
    return profile,source,dp,env,bytes(w),fallback,control
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--count',type=int,default=480);a=p.parse_args();assert 1<=a.count<=480;out=a.output.resolve();out.mkdir(exist_ok=False);script=Path(__file__).read_bytes();(out/'reference-source.py').write_bytes(script);rows=[];wire=bytearray(b'PMREF01\0'+struct.pack('<I',a.count))
    for i in range(a.count):
        profile,source,dp,env,w,fallback,c=definition(i);r=Reference(profile,source,dp,env,list(c),fallback);helpers=r.conversions(w) if i%8==0 else b'';value,after,packed,post,live=r.observe(w);(out/f'case-{i:03d}.before').write_bytes(w);(out/f'case-{i:03d}.after').write_bytes(after);(out/f'case-{i:03d}.packed').write_bytes(packed)
        caps=b'';consumer=None
        if packed:
            observed=device.OriginalDevice().observe(packed);caps=observed['caps'];consumer=dict(calls=observed['calls'],API_events=observed['API_events'],caps_sha256=hashlib.sha256(caps).hexdigest())
        cfg=[len(profile[k]) for k in ('bins','papers','resolutions')]+[profile[k] for k in ('measure','country','measure_available','country_available','paper','has_paper','x','y','has_x','has_y','fallback_x')]+profile['bins']+profile['papers']+sum((list(v) for v in profile['resolutions']),[])
        cfg+=[len(source[k]) for k in ('fields','media','nup')]+[source[k] for k in ('quality_present','quality','resolution_present','resolution','feed_present','feed','child')]+source['fields']+source['media']+source['nup']+dp+env+c
        counts=[r.begins,r.ends,len(r.defaults),sum(x['API']=='LocalAlloc' for x in r.api),sum(x['API']=='HeapAlloc' for x in r.api),sum(x['API']=='LocalFree' for x in r.api),sum(x['API']=='HeapFree' for x in r.api),len(r.live)]
        if r.fault:counts[1]=1;counts[5]=1;counts[7]=0
        cfg+=counts+[r.fault['PC'] if r.fault else 0]
        config=struct.pack('<'+'I'*len(cfg),*(v&0xffffffff for v in cfg));wire.extend(struct.pack('<8I',i,value,len(config),len(w),len(fallback),len(packed),len(caps),len(helpers))+config+w+after+fallback+packed+caps+helpers)
        rows.append(dict(index=i,returned=value if not r.fault else None,native_expected_return=value,original_fault=r.fault,packed_bytes=len(packed),sha256=hashlib.sha256(packed).hexdigest(),input_sha256=hashlib.sha256(w).hexdigest(),after_sha256=hashlib.sha256(after).hexdigest(),codecs=r.codecs,api=r.api,begins=r.begins,ends=r.ends,defaults=r.defaults,post=post,live_before_post=live,live_after_post=r.live,instructions=r.steps,paths=r.paths,converter_bytes=len(helpers),converter_sha256=hashlib.sha256(helpers).hexdigest(),consumer=consumer,stdcall_stack=not bool(r.fault),nonvolatile_GP=not bool(r.fault)))
    (out/'cases.bin').write_bytes(wire)
    result=dict(method='complete-original-SU-DrvDocumentEvent-with-original-converters-GC-context-and-SD-parameters-explicit-environment-fixtures',SU_sha256=SU_SHA,GC_sha256=old.GC_SHA,SD_sha256=old.SD_SHA,cases=a.count,rows=rows,generator_sha256=hashlib.sha256(script).hexdigest(),fixture_bytes=len(wire),fixture_sha256=hashlib.sha256(wire).hexdigest(),configuration_provider_fixture=True,codepage_service_fixture=True,document_properties_fixture=True,Windows_native=False,spooler=False)
    (out/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='rows'}))
if __name__=='__main__':main()
