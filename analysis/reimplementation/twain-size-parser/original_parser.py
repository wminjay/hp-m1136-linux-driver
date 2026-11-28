"""Execute original default-C _wtof; explicit CRT/OS fixture inherited."""
from pathlib import Path
import importlib.util,struct
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent
path=HERE.parent/'twain-size-edit/original_size.py';spec=importlib.util.spec_from_file_location('size_reference',path);size=importlib.util.module_from_spec(spec);spec.loader.exec_module(size)
class Original(size.Original):
    def __init__(self):
        self.integer=None;self.intermediate=None;self.classifications=[];super().__init__()
    def hook(self,m,a,n,context):
        if self.mode=='parse':
            sp=m.reg_read(X.UC_X86_REG_ESP)
            if a==0x300008a0:return # caller-owned fstp output
            if a in (0x10046ae3,0x10046a0b):self.returned();return
            if a==0x1004c4c6:
                digits,count,_=struct.unpack('<3I',m.mem_read(sp+4,12));self.integer=bytes(m.mem_read(digits,count))
            if a==0x1004ba42:
                target=struct.unpack('<I',m.mem_read(sp+4,4))[0];self.intermediate=bytes(m.mem_read(target,12))
            if a in self.imports and self.imports[a][1]=='GetStringTypeW':
                kind,text,count,out=struct.unpack('<4I',m.mem_read(sp+4,16));assert kind==1 and count==1
                char=struct.unpack('<H',m.mem_read(text,2))[0]
                if not char:
                    m.mem_write(out,bytes(2));self.returned(1,16);return # CRT NT Unicode API support probe
                assert char in self.spaces,('explicit Unicode classification fixture missing',hex(char))
                value=self.spaces[char];self.classifications.append((char,value));m.mem_write(out,struct.pack('<H',value));self.returned(1,16);return
        super().hook(m,a,n,context)
    def parse(self,text,spaces=None):
        self.reset();self.mode='parse';self.integer=None;self.intermediate=None;self.spaces=spaces or {};self.classifications=[];m=self.mu
        raw=text.encode('utf-16-le',errors='surrogatepass')+bytes(2);assert len(raw)<=131072
        # A separate region accommodates long exponent/prefix boundary tests.
        if not getattr(self,'parser_mapped',False):m.mem_map(0x21000000,0x40000);self.parser_mapped=True
        m.mem_write(0,struct.pack('<I',0xffffffff));m.mem_write(0x21000000,raw);m.mem_write(0x300008a0,b'\xdd\x1d'+struct.pack('<I',0x20031010))
        sp=0x20008000;m.mem_write(sp,struct.pack('<2I',0x300008a0,0x21000000));m.reg_write(X.UC_X86_REG_ESP,sp)
        m.emu_start(0x1003aeca,0x300008a6,count=20000000,timeout=5000000)
        assert m.reg_read(X.UC_X86_REG_EIP)==0x300008a6 and m.reg_read(X.UC_X86_REG_ESP)==sp+4,(text[:100],list(self.trace))
        return bytes(m.mem_read(0x20031010,8))
if __name__=='__main__':
    o=Original()
    for text in ('1d2','1234567890123456789012344','1234567890123456789012345','1234567890123456789012399','-abc','-0'):
        raw=o.parse(text);print(text,raw.hex(),o.integer.hex() if o.integer else None,o.intermediate.hex() if o.intermediate else None)
