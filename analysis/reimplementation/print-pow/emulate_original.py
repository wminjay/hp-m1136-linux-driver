"""Bounded CPU-only experiment on acquired math code, never a Windows load."""
from pathlib import Path
import hashlib,json,struct
import pefile,unicorn
from unicorn import x86_const as x
ROOT=Path(__file__).resolve().parents[3];HERE=Path(__file__).resolve().parent
class Original:
    def __init__(self,bypass=0):
        self.mu=mu=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32)
        raw=(ROOT/'extracted/drv32/HPM1210GC.dll').read_bytes()
        assert hashlib.sha256(raw).hexdigest()==json.loads((HERE/'original-source.json').read_text())['sha256']
        pe=pefile.PE(data=raw);mu.mem_map(pe.OPTIONAL_HEADER.ImageBase,(pe.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);mu.mem_write(pe.OPTIONAL_HEADER.ImageBase,pe.get_memory_mapped_image())
        mu.mem_map(0x20000000,0x80000);mu.mem_map(0x30000000,0x1000)
        mu.mem_write(0x30000010,b'\xdd\x05'+struct.pack('<I',0x2000800c))
        mu.mem_write(0x30000020,b'\xdd\x1d'+struct.pack('<I',0x20009000))
        mu.mem_write(0x100b4750,struct.pack('<I',bypass));self.bypass=bypass;self.steps=0;self.trace=[]
        self.allowed=((0x10014e30,0x10014ebb),(0x100450f0,0x1004542a),(0x1004aac0,0x1004aded+1),(0x1004fa87,0x1004fb2c),(0x1004fb56,0x1004fbb1),(0x30000000,0x30000100))
        mu.hook_add(unicorn.UC_HOOK_CODE,self.guard)
    def guard(self,mu,address,size,data):
        self.steps+=1
        if not any(a<=address<b for a,b in self.allowed):
            self.trace.append(address);mu.emu_stop()
    def reset(self,cw=0x27f):
        self.steps=0;self.trace=[];mu=self.mu
        mu.reg_write(x.UC_X86_REG_FPCW,cw);mu.reg_write(x.UC_X86_REG_FPSW,0);mu.reg_write(x.UC_X86_REG_FPTAG,0xffff)
        mu.reg_write(x.UC_X86_REG_ESP,0x20008000)
    def run(self,address,count=2000000):
        self.mu.emu_start(address,0x30000000,timeout=5000000,count=count)
        if self.trace or self.mu.reg_read(x.UC_X86_REG_EIP)!=0x30000000:raise RuntimeError(dict(outside=[hex(a) for a in self.trace],eip=hex(self.mu.reg_read(x.UC_X86_REG_EIP)),steps=self.steps))
    def power(self,a,b,cw=0x27f):
        mu=self.mu;self.reset(cw);mu.mem_write(0x20008000,struct.pack('<IQQ',0x30000000,a,b))
        mu.reg_write(x.UC_X86_REG_EAX,b>>32);mu.emu_start(0x30000010,0x30000016,count=1)
        self.run(0x1004523d);top=(mu.reg_read(x.UC_X86_REG_FPSW)>>11)&7;raw80=mu.reg_read(x.UC_X86_REG_FP0+top)
        before=dict(cw=mu.reg_read(x.UC_X86_REG_FPCW),status=mu.reg_read(x.UC_X86_REG_FPSW),raw80=raw80,steps=self.steps)
        mu.emu_start(0x30000020,0x30000026,count=1)
        return struct.unpack('<Q',mu.mem_read(0x20009000,8))[0],before
    def gamma(self,values,gamma,cw=0x27f):
        assert 1<=len(values)<=65536
        mu=self.mu;self.reset(cw);mu.mem_write(0x20008000,struct.pack('<I',0x30000000))
        mu.mem_write(0x20010000,struct.pack('<'+'I'*len(values),*values))
        mu.reg_write(x.UC_X86_REG_EAX,gamma);mu.reg_write(x.UC_X86_REG_EBX,0x20010000);mu.reg_write(x.UC_X86_REG_EDI,len(values))
        self.run(0x10014e30,count=20000000)
        raw=bytes(mu.mem_read(0x20010000,len(values)*4))
        return raw,dict(cw=mu.reg_read(x.UC_X86_REG_FPCW),status=mu.reg_read(x.UC_X86_REG_FPSW),steps=self.steps,sha256=hashlib.sha256(raw).hexdigest())
