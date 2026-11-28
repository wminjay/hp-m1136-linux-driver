"""Compare acquired selector/GET helper and its real default-locale CRT code.

Only two module-name Win32 APIs and logging are substituted. Container
construction is stopped at entry; original allocation is not executed.
"""
from pathlib import Path
import ctypes as c
import hashlib
import json
import random
import string
import struct
import subprocess
import time
import pefile
import unicorn
from unicorn import x86_const as x

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]


class Original:
    def __init__(self):
        source=json.loads((HERE/'original-source.json').read_text());raw=(ROOT/source['path']).read_bytes()
        assert hashlib.sha256(raw).hexdigest()==source['sha256']
        pe=pefile.PE(data=raw);self.mu=mu=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32)
        mu.mem_map(pe.OPTIONAL_HEADER.ImageBase,(pe.OPTIONAL_HEADER.SizeOfImage+4095)&~4095)
        mu.mem_write(pe.OPTIONAL_HEADER.ImageBase,pe.get_memory_mapped_image())
        mu.mem_map(0x20000000,0x40000);mu.mem_map(0x30000000,0x1000)
        imports={i.address:i.name for g in pe.DIRECTORY_ENTRY_IMPORT for i in g.imports}
        assert imports[0x10055250]==b'GetModuleHandleW' and imports[0x10055258]==b'GetModuleFileNameW'
        mu.mem_write(0x10055250,struct.pack('<I',0x30000100));mu.mem_write(0x10055258,struct.pack('<I',0x30000110))
        mu.mem_write(0x10081480,b'\0\0\0\0') # the actual CRT default C locale branch
        mu.mem_write(0x1007d980,struct.pack('<6H',*range(6)));mu.mem_write(0x1007a530,struct.pack('<H',6))
        self.allowed=source['ranges'];self.outside=[];self.path='';self.descriptor=None
        self.module_calls=0;self.filename_calls=0;self.logs=0
        mu.hook_add(unicorn.UC_HOOK_CODE,self.guard)

    def returned(self,eax,pop):
        mu=self.mu;sp=mu.reg_read(x.UC_X86_REG_ESP);ret=struct.unpack('<I',mu.mem_read(sp,4))[0]
        mu.reg_write(x.UC_X86_REG_EAX,eax);mu.reg_write(x.UC_X86_REG_ESP,sp+4+pop);mu.reg_write(x.UC_X86_REG_EIP,ret)

    def guard(self,mu,address,size,context):
        sp=mu.reg_read(x.UC_X86_REG_ESP)
        if address==0x30000100:
            assert struct.unpack('<I',mu.mem_read(sp+4,4))[0]==0
            self.module_calls+=1;self.returned(0x20001000,4)
        elif address==0x30000110:
            module,target,capacity=struct.unpack('<3I',mu.mem_read(sp+4,12))
            raw=self.path.encode('utf-16-le');assert module==0x20001000 and capacity==260 and len(raw)//2<260
            mu.mem_write(target,raw+b'\0\0');self.filename_calls+=1;self.returned(len(raw)//2,12)
        elif address==0x1001bd10:
            ret=struct.unpack('<I',mu.mem_read(sp,4))[0];assert ret in (0x100186c9,0x1001870d)
            self.logs+=1;self.returned(0,0)
        elif address==0x10022fe0:
            ret,cap,kind,value=struct.unpack('<4I',mu.mem_read(sp,16));assert cap==0x20011000 and kind==4
            assert ret in (0x10018720,0x1001874d)
            self.descriptor=(5,struct.pack('<HI',kind,value));mu.emu_stop()
        elif address==0x10018230:
            args=struct.unpack('<9I',mu.mem_read(sp,36))
            ret,ctx,kind,count,current,table,default,formatter,log=args
            assert ret in (0x100186f2,0x10018793) and ctx==0x20010000 and kind==1 and count==6 and not default
            values=struct.unpack('<6H',mu.mem_read(table,12));assert values==tuple(range(6))
            self.descriptor=(4,struct.pack('<HIII6H',kind,count,current,default,*values));mu.emu_stop()
        elif not any(lo<=address<hi for lo,hi in self.allowed):
            self.outside.append(hex(address));mu.emu_stop()

    def reset(self,path):
        self.path=path;self.outside=[];self.descriptor=None;self.module_calls=self.filename_calls=0
        self.mu.reg_write(x.UC_X86_REG_ESP,0x20008000)

    def application(self,path):
        self.reset(path);mu=self.mu;mu.mem_write(0x20008000,struct.pack('<I',0x30000000))
        mu.emu_start(0x10024fd0,0x30000000,timeout=1000000,count=20000)
        assert not self.outside and mu.reg_read(x.UC_X86_REG_EIP)==0x30000000,self.outside
        assert self.module_calls==self.filename_calls==1
        return 4 if mu.reg_read(x.UC_X86_REG_EAX)&255 else 5

    def get(self,path,unit,preferred):
        self.reset(path);mu=self.mu
        mu.mem_write(0x2001000c,struct.pack('<I',0x20011000));mu.mem_write(0x20011000,struct.pack('<HHI',0x102,preferred,0))
        mu.mem_write(0x1007d9c4,struct.pack('<H',unit));mu.mem_write(0x20008000,struct.pack('<3I',0x30000000,0x20010000,0))
        mu.emu_start(0x10018690,0x30000000,timeout=1000000,count=20000)
        assert not self.outside and self.descriptor,self.outside
        assert self.module_calls==self.filename_calls==(0 if preferred in (4,5) else 1)
        return self.descriptor


def paths():
    names=('winword','excel','infopath','MSACCESS','mspub','outlook','powerpnt')
    directories=('C:\\Apps\\','C:/Office/','D:','\\\\server\\share\\dir.ext\\','')
    values=[d+n+s for n in names for d in directories for s in ('.exe','-preview.EXE','2.exe','.other.exe','')]
    values += ['C:\\winword\\ordinary.exe','.excel','notwinword.exe','C:OUTLOOK.','C:\\普通目录\\ExCeL.exe','C:/🧪/POWERPNT-preview.exe']
    rng=random.Random(0x1136)
    while len(values)<1000:
        stem=rng.choice(names) if rng.randrange(2) else ''.join(rng.choices(string.ascii_letters,k=rng.randrange(1,28)))
        stem=''.join(v.upper() if rng.randrange(2) else v.lower() for v in stem)
        values.append(rng.choice(directories)+stem+'-'+''.join(rng.choices(string.ascii_letters,k=5))+'.exe')
    return values


def main():
    start=time.monotonic();native=ROOT/'driver_reimplementation/native';library=HERE/'unit-contract-reference.dylib'
    args=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-shared','-I'+str(native),
          *(str(native/(n+'.c')) for n in ('twain_core','twain_scan_settings','twain_dib','twain_file')),
          str(ROOT/'test_twain_cap_units.c'),'-o',str(library)]
    r=subprocess.run(args,capture_output=True,timeout=45)
    for n in ('stdout','stderr'):(HERE/('reference-compile.'+n)).write_bytes(getattr(r,n))
    assert r.returncode==0,r.stderr
    lib=c.CDLL(str(library));lib.tw_scan_units_application_container.argtypes=[c.c_void_p,c.c_uint32]
    lib.cap_units_get.argtypes=[c.c_uint16,c.c_uint16,c.c_uint16,c.c_uint16,c.c_void_p];lib.cap_units_get.restype=c.c_uint32
    original=Original();cases=paths();descriptors=0;selections=bytearray();vectors=bytearray();out=(c.c_ubyte*26)()
    for index,name in enumerate(cases):
        raw=name.encode('utf-16-le');buf=c.create_string_buffer(raw+b'\0\0')
        expected=original.application(name);got=lib.tw_scan_units_application_container(buf,len(raw)//2)
        assert got==expected,(name,got,expected)
        selections.extend(struct.pack('<H',expected))
        if index<96:
            for unit in range(6):
                for preferred in (0,3,4,5,65535):
                    kind,payload=original.get(name,unit,preferred)
                    for msg in (1,2,3):
                        result=lib.cap_units_get(unit,preferred,got,msg,out)
                        assert result==(kind<<16|len(payload)) and bytes(out[:len(payload)])==payload,(name,unit,preferred,msg)
                        vectors.extend(struct.pack('<HH',kind,len(payload))+payload+bytes(28-len(payload)))
                        descriptors+=1
    result=dict(result='PASS-acquired-unit-selector-and-container-descriptors',executable_paths=len(cases),
                original_getter_calls=96*6*5,core_descriptors=descriptors,real_CRT_code=True,CRT_locale='C/default',
                simulated_API=['GetModuleHandleW','GetModuleFileNameW'],logging_noop_calls=original.logs,
                original_container_allocation_executed=False,unicorn_version=unicorn.__version__,
                selector_bytes=len(selections),selector_sha256=hashlib.sha256(selections).hexdigest(),
                descriptor_bytes=len(vectors),descriptor_sha256=hashlib.sha256(vectors).hexdigest(),
                seconds=time.monotonic()-start,Windows_execution=False,physical_scan=False)
    (HERE/'path-cases.json').write_text(json.dumps(cases,ensure_ascii=False,indent=2)+'\n')
    (HERE/'original-selectors.bin').write_bytes(selections)
    (HERE/'original-descriptors.bin').write_bytes(vectors)
    (HERE/'original-reference-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))


if __name__=='__main__':main()
