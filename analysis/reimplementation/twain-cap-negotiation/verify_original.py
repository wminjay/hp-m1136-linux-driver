"""Bounded acquired x86 capability handlers; no PE OS loading or device I/O.

Allocation/descriptor construction, global input-memory APIs and diagnostic
formatting are substituted. State updates, integer/FIX parsers, table lookup,
reset handlers, physical math and cookie checks execute acquired instructions.
"""
from pathlib import Path
import ctypes as C,hashlib,json,random,re,struct,subprocess,time
import pefile,unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
class Original:
    def __init__(self):
        record=json.loads((HERE/'original-source.json').read_text());raw=(ROOT/record['path']).read_bytes();assert hashlib.sha256(raw).hexdigest()==record['sha256']
        pe=pefile.PE(data=raw);self.image=pe.get_memory_mapped_image();self.base=pe.OPTIONAL_HEADER.ImageBase
        self.mu=mu=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32)
        mu.mem_map(self.base,(pe.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);mu.mem_write(self.base,self.image)
        mu.mem_map(0x20000000,0x40000);mu.mem_map(0x30000000,0x1000)
        self.imports={}
        for group in pe.DIRECTORY_ENTRY_IMPORT:
            for item in group.imports:
                if item.name in (b'GlobalLock',b'GlobalUnlock'):
                    target=0x30000100+16*len(self.imports);self.imports[target]=item.name
                    mu.mem_write(item.address,struct.pack('<I',target))
        assert set(self.imports.values())=={b'GlobalLock',b'GlobalUnlock'}
        self.iat=[(item.address,next(k for k,v in self.imports.items() if v==item.name)) for g in pe.DIRECTORY_ENTRY_IMPORT for item in g.imports if item.name in self.imports.values()]
        self.allowed=record['ranges'];self.outside=[];self.descriptor=bytes(64);self.calls=0;self.substitutions={}
        self.formatters={int(a,16) for a in re.findall(r'FUN_(10027[0-9a-f]{3})', (HERE/'original-selected.c').read_text())}
        self.formatters|={0x10023430}
        mu.hook_add(unicorn.UC_HOOK_CODE,self.guard)
    def returned(self,eax=0,pop=0):
        mu=self.mu;sp=mu.reg_read(X.UC_X86_REG_ESP);ret=self.word(sp)
        mu.reg_write(X.UC_X86_REG_EAX,eax);mu.reg_write(X.UC_X86_REG_ESP,sp+4+pop);mu.reg_write(X.UC_X86_REG_EIP,ret)
    def word(self,p):return struct.unpack('<I',self.mu.mem_read(p,4))[0]
    def mark(self,name):self.substitutions[name]=self.substitutions.get(name,0)+1
    def descriptor_out(self,kind,payload):
        assert len(payload)<=60;self.descriptor=struct.pack('<HH',kind,len(payload))+payload+bytes(60-len(payload))
    def guard(self,mu,a,size,_):
        sp=mu.reg_read(X.UC_X86_REG_ESP)
        if a in self.imports:
            self.mark(self.imports[a].decode());arg=self.word(sp+4)
            if self.imports[a]==b'GlobalLock':assert arg==0x20012000;self.returned(arg,4)
            else:assert arg==0x20012000;self.returned(1,4)
        elif a==0x1001bd10 or a in self.formatters:
            self.mark(hex(a));self.returned()
        elif a==0x100230a0:
            _,cap,kind,count,current,default,table=struct.unpack('<7I',mu.mem_read(sp,28));assert cap==0x20011000 and kind in (1,7) and count<=11
            payload=struct.pack('<HIII',kind,count,current,default)+bytes(mu.mem_read(table,count*(4 if kind==7 else 2)))
            self.descriptor_out(4,payload);self.mark('enumeration-constructor');self.returned()
        elif a in (0x10022fe0,0x10023040):
            _,cap,kind,value=struct.unpack('<4I',mu.mem_read(sp,16));assert cap==0x20011000
            if a==0x10023040:value=self.word(value)
            self.descriptor_out(5,struct.pack('<HI',kind,value));self.mark('onevalue-constructor');self.returned()
        else:
            if not any(lo<=a<hi for lo,hi in self.allowed):self.outside.append(hex(a));mu.emu_stop()
    def run(self,address,args=()):
        mu=self.mu;self.outside=[];mu.reg_write(X.UC_X86_REG_ESP,0x20008000);mu.reg_write(X.UC_X86_REG_FPCW,0x27f);mu.reg_write(X.UC_X86_REG_FPSW,0);mu.reg_write(X.UC_X86_REG_FPTAG,0xffff)
        mu.mem_write(0x20008000,struct.pack('<'+'I'*(len(args)+1),0x30000000,*args));self.calls+=1
        mu.emu_start(address,0x30000000,timeout=1000000,count=12000)
        assert not self.outside and mu.reg_read(X.UC_X86_REG_EIP)==0x30000000,(hex(address),self.outside,hex(mu.reg_read(X.UC_X86_REG_EIP)))
        return mu.reg_read(X.UC_X86_REG_EAX)&65535
    def open(self):
        self.mu.mem_write(self.base,self.image)
        for address,target in self.iat:self.mu.mem_write(address,struct.pack('<I',target))
        self.mu.mem_write(0x1007a550,struct.pack('<I',4));self.mu.mem_write(0x1007dbce,b'\0')
        for address in (0x10017250,0x10017280,0x100172a0,0x100172d0,0x10017300,0x10017340,0x10017370,0x10016ee0):self.run(address)
    def state(self):
        def h(p):return struct.unpack('<H',self.mu.mem_read(p,2))[0]
        return [h(0x1007a514),h(0x1007a528),self.word(0x1007a538),self.word(0x1007a540),h(0x1007d9c4),h(0x1007d9c0),struct.unpack('<i',struct.pack('<i',struct.unpack('<h',self.mu.mem_read(0x1007a544,2))[0]))[0]&0xffffffff,self.word(0x1007d920),self.word(0x1007d924)]
    def step(self,cap,msg,preferred,raw):
        self.descriptor=bytes(64);mu=self.mu
        mu.mem_write(0x1007dbcc,b'\0\0');mu.mem_write(0x2001000c,struct.pack('<I',0x20011000))
        mu.mem_write(0x20011000,struct.pack('<HHI',cap,preferred,0x20012000 if raw else 0));mu.mem_write(0x20012000,bytes(128));
        if raw:mu.mem_write(0x20012000,raw)
        address={1:0x10018860,2:0x10018f40,3:0x10019580,6:0x1001a0a0,7:0x10019bb0}[msg]
        rc=self.run(address,(0x20010000,));cc=struct.unpack('<H',mu.mem_read(0x1007dbcc,2))[0]
        return rc|(cc<<16),self.descriptor,self.state()
def project(descriptor):
    kind,size=struct.unpack_from('<HH',descriptor)
    if kind!=4:return descriptor
    item,count,current,default=struct.unpack_from('<HIII',descriptor,4);width=4 if item==7 else 2
    values=list(struct.unpack_from('<'+('I' if width==4 else 'H')*count,descriptor,18))
    if item==7:keep=[i for i,v in enumerate(values) if v in (75,100,150,200,300,600,1200)]
    elif values==[0,1,2,3]:keep=[0,1,2]
    else:return descriptor
    assert current in keep and default in keep
    payload=struct.pack('<HIII',item,len(keep),keep.index(current),keep.index(default))+struct.pack('<'+('I' if width==4 else 'H')*len(keep),*(values[i] for i in keep))
    return struct.pack('<HH',4,len(payload))+payload+bytes(60-len(payload))
def sessions():
    result=[];rng=random.Random(0x1136ca9)
    def one(cap,n,t=65535):return [cap,6,5,struct.pack('<HI',t,n&0xffffffff).hex()]
    result.append([one(0x102,5),one(0x1118,300),[0x1111,1,5,''],one(0x102,9),[0x1118,7,5,''],[0x1111,7,5,''],one(0x102,5),[0x1119,7,5,''],[0x102,7,5,'']])
    result.append([one(0x101,1),one(0x112b,8),one(0x101,2),one(0x112b,24),[0x101,7,5,''],[0x112b,7,5,'']])
    for index in range(7):
        raw=struct.pack('<HIII7I',7,7,index,0,75,100,150,200,300,600,1200).hex()
        result.append([[0x1118,6,4,raw],[0x1118,2,5,''],[0x1119,2,5,'']])
    for type in (0,1,3,4):
        for cap in (0x100,0x101,0x103,0x110c,0x112b,0x111c):
            valid={0x100:0,0x101:1,0x103:2,0x110c:2,0x112b:8,0x111c:1}[cap]
            raw=struct.pack('<HIII',type,2,1,0)+struct.pack('<'+('b' if type in (0,3) else 'h')*2,0,valid)
            result.append([[cap,6,4,raw.hex()],[cap,3,5,'']])
    values={0x100:[0,1,0x12340000],0x101:[0,1,2,9,0x12340001],0x103:[0,1,2,3],0x110c:[2,4,0x12340002],0x112b:[1,8,24,65537,0],0x1118:[75,100,150,200,300,600,1200,0x10096],0x1119:[100,150,300,600],0x102:[0,1,2,3,4,5,9],1:[-1,0,1,2,65535,65536,-2147483648],0x111c:[1,0,0x12340001]}
    read_caps=(1,0x100,0x101,0x102,0x103,0x110c,0x1111,0x1112,0x1118,0x1119,0x111c,0x112b)
    for _ in range(120):
        actions=[]
        for _ in range(35):
            if rng.randrange(2):
                cap=rng.choice(list(values));actions.append(one(cap,rng.choice(values[cap]),rng.choice((0,1,4,7,65535))))
            else:actions.append([rng.choice(read_caps),rng.choice((1,2,3,7)),5,''])
        result.append(actions)
    return result
def main():
    start=time.monotonic();native=ROOT/'driver_reimplementation/native';output=HERE/'cap-reference.dylib'
    args=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-shared','-I'+str(native),*(str(native/(n+'.c')) for n in ('twain_core','twain_scan_settings','twain_dib','twain_file')),str(ROOT/'test_twain_cap_negotiation.c'),'-o',str(output)]
    built=subprocess.run(args,capture_output=True,timeout=45)
    for name in ('stdout','stderr'):(HERE/('reference-compile.'+name)).write_bytes(getattr(built,name))
    assert built.returncode==0,built.stderr
    lib=C.CDLL(str(output));lib.cap_neg_step.argtypes=[C.c_uint16]*3+[C.c_void_p,C.c_void_p];lib.cap_neg_step.restype=C.c_uint32;lib.cap_neg_state.argtypes=[C.c_void_p]
    original=Original();all_sessions=sessions();(HERE/'cases.json').write_text(json.dumps(all_sessions,indent=2)+'\n')
    vectors=bytearray();raw_vectors=bytearray();original_vectors=bytearray();count=projected=0
    out=(C.c_ubyte*64)();state=(C.c_uint32*9)()
    for session_index,actions in enumerate(all_sessions):
        lib.cap_neg_open();original.open();lib.cap_neg_state(state);assert list(state)==original.state()
        for action_index,(cap,msg,preferred,encoded) in enumerate(actions):
            raw=bytes.fromhex(encoded);input=C.create_string_buffer(raw) if raw else None
            expected,descriptor,expected_state=original.step(cap,msg,preferred,raw)
            got=lib.cap_neg_step(cap,msg,preferred,input,out);lib.cap_neg_state(state);wanted=project(descriptor);projected+=wanted!=descriptor
            assert (got,bytes(out),list(state))==(expected,wanted,expected_state),dict(session=session_index,step=action_index,cap=hex(cap),msg=msg,raw=encoded,got=[got,bytes(out).hex(),list(state)],expected=[expected,wanted.hex(),expected_state])
            vectors.extend(struct.pack('<I',got)+bytes(out)+struct.pack('<9I',*state));raw_vectors.extend(struct.pack('<I',expected)+descriptor+struct.pack('<9I',*expected_state));original_vectors.extend(struct.pack('<I',expected)+wanted+struct.pack('<9I',*expected_state));count+=1
    assert vectors==original_vectors
    (HERE/'core-vectors.bin').write_bytes(vectors);(HERE/'original-raw-vectors.bin').write_bytes(raw_vectors);(HERE/'original-projected-vectors.bin').write_bytes(original_vectors)
    result=dict(result='PASS-acquired-capability-state-and-supported-projection',sessions=len(all_sessions),operations=count,original_function_invocations=original.calls,projected_containers=projected,core_sha256=hashlib.sha256(vectors).hexdigest(),original_raw_sha256=hashlib.sha256(raw_vectors).hexdigest(),bytes=len(vectors),unicorn_version=unicorn.__version__,substitutions=original.substitutions,seconds=time.monotonic()-start,compile_argv=args,original_allocators_executed=False,original_SET_and_RESET_executed=True,Windows_execution=False,physical_scan=False,driver_complete=False,projection_limits=['Original palette index 3 omitted: provider lacks palette pipeline','Original 2400..19200 DPI omitted: independent interpolation pipeline remains open'],failure_limits=['Independent safe failure/allocation handling is tested separately; original allocation failures not executed','Malformed/high-bit/truncated enum indices are rejected before access rather than reproducing original unchecked access','Original null reads in PixelFlavor/PlanarChunky SET are not executed or reproduced'])
    (HERE/'original-reference-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
