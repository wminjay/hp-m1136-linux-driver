"""Bounded acquired-code LUT/interpolation evidence; no OS PE loading or I/O."""
from pathlib import Path
import ctypes as c
import hashlib
import json
import struct
import subprocess
import time
import pefile
import unicorn
from unicorn import x86_const as x

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]


class Arithmetic:
    def __init__(self, source, allowed):
        raw=(ROOT/source).read_bytes();pe=pefile.PE(data=raw)
        self.mu=mu=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32)
        mu.mem_map(pe.OPTIONAL_HEADER.ImageBase,(pe.OPTIONAL_HEADER.SizeOfImage+4095)&~4095)
        mu.mem_write(pe.OPTIONAL_HEADER.ImageBase,pe.get_memory_mapped_image())
        mu.mem_map(0x20000000,0x40000);mu.mem_map(0x30000000,0x1000)
        self.allowed=allowed;self.outside=[];self.stub_calls=0
        mu.hook_add(unicorn.UC_HOOK_CODE,self.guard)

    def guard(self,mu,address,size,context):
        if address==0x1000edd0 and self.allowed[0][0]==0x1000ee40:
            sp=mu.reg_read(x.UC_X86_REG_ESP)
            ret,bitmap,table,count=struct.unpack('<4I',mu.mem_read(sp,16))
            assert ret==0x1000ee9e and bitmap==0x20010000
            mu.mem_write(table,struct.pack('<I',0x20020000));mu.mem_write(count,struct.pack('<I',256))
            mu.reg_write(x.UC_X86_REG_EAX,1);mu.reg_write(x.UC_X86_REG_ESP,sp+16);mu.reg_write(x.UC_X86_REG_EIP,ret)
            self.stub_calls+=1
        elif address==0x1000ed20 and self.allowed[0][0]==0x1000ee40:
            sp=mu.reg_read(x.UC_X86_REG_ESP);args=struct.unpack('<7I',mu.mem_read(sp,28))
            assert args==(0x1000ef19,0x20010000,0x20020000,256,0,0,100)
            mu.emu_stop()
        elif not any(lo<=address<hi for lo,hi in self.allowed):
            self.outside.append(hex(address));mu.emu_stop()

    def reset(self,cw=0x27f):
        self.outside=[];mu=self.mu
        mu.reg_write(x.UC_X86_REG_ESP,0x20008000)
        mu.reg_write(x.UC_X86_REG_FPCW,cw);mu.reg_write(x.UC_X86_REG_FPSW,0);mu.reg_write(x.UC_X86_REG_FPTAG,0xffff)

    def interpolate(self,value,low,high,cw):
        self.reset(cw);mu=self.mu
        mu.mem_write(0x20008000,struct.pack('<6i',0x30000000,value,-1000,1000,low,high))
        mu.mem_write(0x10082a4c,b'\0\0\0\0')
        mu.emu_start(0x100233e0,0x30000000,timeout=1000000,count=1000)
        assert not self.outside and mu.reg_read(x.UC_X86_REG_EIP)==0x30000000
        return c.c_int32(mu.reg_read(x.UC_X86_REG_EAX)).value

    def lut(self,value):
        self.reset();mu=self.mu
        mu.mem_write(0x20010000,struct.pack('<I',0xa8));mu.mem_write(0x20010014,struct.pack('<I',8))
        mu.mem_write(0x20008000,struct.pack('<3i',0x30000000,0x20010000,value))
        mu.emu_start(0x1000ee40,0x30000000,timeout=1000000,count=10000)
        assert not self.outside and mu.reg_read(x.UC_X86_REG_EIP)==0x1000ed20
        values=struct.unpack('<256I',mu.mem_read(0x20020000,1024));assert max(values)<=255
        return bytes(values)


def main():
    start=time.monotonic();sources=[]
    for name in ('extracted/catalog/English/ScanDriver/M1130.ds','extracted/support/Ltimgutl15u.dll'):
        raw=(ROOT/name).read_bytes();sources.append(dict(path=name,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
    (HERE/'original-sources.json').write_text(json.dumps(sources,indent=2)+'\n')
    path=HERE/'brightness-reference.dylib';args=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-shared','-I'+str(ROOT/'driver_reimplementation/native'),str(ROOT/'driver_reimplementation/native/twain_dib.c'),'-o',str(path)]
    r=subprocess.run(args,capture_output=True,timeout=45)
    for n in ('stdout','stderr'):(HERE/('reference-compile.'+n)).write_bytes(getattr(r,n))
    assert r.returncode==0,r.stderr
    lib=c.CDLL(str(path));lib.tw_brightness_table.argtypes=[c.c_uint16,c.c_uint16,c.c_int16,c.c_void_p]
    sdk=Arithmetic(sources[1]['path'],[(0x1000ee40,0x1000ef19)])
    ds=Arithmetic(sources[0]['path'],[(0x100233e0,0x1002342c),(0x1003a920,0x1003a9cb)])
    table=(c.c_ubyte*256)();payload=bytearray();failures=[];interpolations={};checks=0
    for b in range(-1000,1001):
        expected=sdk.lut(b);payload.extend(expected)
        assert lib.tw_brightness_table(2,0,b,table)==0
        checks+=256
        if bytes(table)!=expected:failures.append(dict(kind='SDK',brightness=b))
    for cw in (0x27f,0x37f):
        rows=[]
        for b in range(-1000,1001):
            offset=ds.interpolate(b,-128,128,cw);threshold=255-ds.interpolate(b,0,255,cw)
            rows.append([b,offset,threshold])
            for pixel,mechanism,expected in [(1,2,bytes(max(0,min(255,i+offset)) for i in range(256))),
                                             (0,0,bytes(255 if i>=threshold else 0 for i in range(256)))]:
                assert lib.tw_brightness_table(pixel,mechanism,b,table)==0;checks+=256
                if bytes(table)!=expected:failures.append(dict(kind='interpolation',cw=hex(cw),pixel=pixel,brightness=b,offset=offset,threshold=threshold))
        interpolations[hex(cw)]=rows
    (HERE/'original-sdk-luts.bin').write_bytes(payload)
    (HERE/'original-interpolations.json').write_text(json.dumps(interpolations)+'\n')
    result=dict(result='PASS' if not failures else 'FAIL',pixel_checks=checks,SDK_tables=2001,interpolation_cases=8004,
                control_words=['0x27f','0x37f'],allocation_stubs=sdk.stub_calls,remap_not_executed=True,
                sdk_lut_sha256=hashlib.sha256(payload).hexdigest(),failures=failures,seconds=time.monotonic()-start,
                unicorn_version=unicorn.__version__,Windows_execution=False,physical_scan=False,full_SDK_execution=False,physical_FPU_claim=False)
    (HERE/'original-reference-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2));assert not failures


if __name__=='__main__':main()
