"""Acquire actual sharpen, spatial filter, row kernel and border GetLine code.
Canonical packed RGB/Gray ImageProcess storage and heap/status/view are fixtures.
Not a full SDK, palette conversion, Windows or hardware execution claim.
"""
from pathlib import Path
import hashlib,json,random,struct,time
import pefile,unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
class Original:
    def __init__(self):
        effect=(ROOT/'extracted/support/ltimgefx15u.dll').read_bytes();util=(ROOT/'extracted/support/Ltimgutl15u.dll').read_bytes();assert pin(effect)['sha256']=='0a77dd8b0042c214b923527a7190b14d9f9550172ba497c30882010681223c56' and pin(util)['sha256']=='9fef19bfae8f881c5b91919c24dd8eea30e88da8f39034fc2cb845e6108a7584';m=self.mu=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32)
        for raw,base in [(effect,0x10000000),(util,0x11000000)]:
            p=pefile.PE(data=raw)
            if p.OPTIONAL_HEADER.ImageBase!=base:p.relocate_image(base)
            m.mem_map(base,(p.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(base,p.get_memory_mapped_image())
        m.mem_map(0x20000000,0x200000);m.mem_map(0x30000000,4096);m.hook_add(unicorn.UC_HOOK_CODE,self.guard);self.calls=0;self.fixtures={}
    def guard(self,m,a,size,_):
        sp=m.reg_read(X.UC_X86_REG_ESP)
        def args(n):return struct.unpack('<'+'I'*n,m.mem_read(sp+4,4*n))
        def ret(value,pop):
            target=struct.unpack('<I',m.mem_read(sp,4))[0];m.reg_write(X.UC_X86_REG_EAX,value&0xffffffff);m.reg_write(X.UC_X86_REG_ESP,sp+4+pop);m.reg_write(X.UC_X86_REG_EIP,target)
        if a==0x1002d0d0:
            left,right,line,file=args(4);n=left*right;assert 0<n<65536,(left,right,line,file);p=self.heap;self.heap+=(n+4095)&~4095;assert self.heap<0x20100000;self.allocations[p]=n;m.mem_write(p,b'\xa5'*(n+32));ret(p,16)
        elif a==0x1002d0dc:
            p,line,file=args(3);assert p in self.allocations and p not in self.freed,(hex(p),line,file);n=self.allocations[p];assert bytes(m.mem_read(p+n,32))==b'\xa5'*32,(hex(p),n);self.freed.add(p);ret(1,12)
        elif a==0x1002d142:
            one,view,first,second=args(4);assert (one,view)==(1,0);m.mem_write(first,bytes(4));m.mem_write(second,bytes(4));ret(1,16)
        elif a==0x1002d148:assert args(1)==(0x20010000,);ret(1,4)
        elif a==0x1002d28c:
            bitmap,out,flags=args(3);assert (bitmap,flags)==(0x20010000,2);m.mem_write(out,struct.pack('<I',0x20030000));ret(1,12)
        elif a in (0x1002d292,0x1002d298,0x1002d29e,0x1002d2a4,0x1002d2b6):
            assert args(1)==(0x20030000,);ret({0x1002d292:8,0x1002d298:self.components,0x1002d29e:self.w*self.components,0x1002d2a4:1,0x1002d2b6:1}[a],4)
        elif a==0x1002d2aa:
            target=struct.unpack('<I',m.mem_read(sp,4))[0];assert target in (0x100272b6,0x10027302);m.reg_write(X.UC_X86_REG_EIP,0x11001850);return
        elif a==0x11007b10:
            context,out,y,segments,count=args(5);assert (context,segments,count)==(0x20030000,0,0) and y<self.h,(hex(context),y,segments,count);n=self.w*self.components;m.mem_write(out,self.raw[y*n:(y+1)*n]);self.reads.append(y);ret(1,20)
        elif a==0x1002d154:
            dst,src,n=args(3);m.mem_write(dst,bytes(m.mem_read(src,n)));ret(dst,12)
        elif a==0x1002d2b0:
            context,buffer,y,segments,count=args(5);assert (context,segments,count)==(0x20030000,0,0) and y==len(self.output);self.output.append(bytes(m.mem_read(buffer,self.w*self.components)));ret(1,20)
        else:
            assert 0x10026150<=a<0x100262b3 or 0x100268d0<=a<0x10026d20 or 0x10027180<=a<0x10027411 or 0x10027e10<=a<0x10027f70 or 0x11001850<=a<0x11001926,hex(a);return
        self.fixtures[hex(a)]=self.fixtures.get(hex(a),0)+1
    def apply(self,raw,w,h,components,level):
        assert len(raw)==w*h*components and components in (1,3);self.w=w;self.h=h;self.components=components;self.raw=raw if components==1 else bytes(v for i in range(w*h) for v in raw[3*i:3*i+3][::-1]);self.output=[];self.reads=[];self.allocations={};self.freed=set();self.heap=0x20040000;m=self.mu;fields=[0]*42;fields[0]=168;fields[3:7]=[w,h,components*8,(w*components+3)&~3];fields[9]=1;fields[13]=1;m.mem_write(0x20010000,struct.pack('<42I',*fields));sp=0x20008000;m.mem_write(sp,struct.pack('<3I',0x30000000,0x20010000,level&0xffffffff));m.reg_write(X.UC_X86_REG_ESP,sp);regs=(X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI)
        for r in regs:m.reg_write(r,0x51515151)
        m.emu_start(0x10026150,0x30000000,timeout=5000000,count=1000000);assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==sp+12 and m.reg_read(X.UC_X86_REG_EAX)==1 and all(m.reg_read(r)==0x51515151 for r in regs);assert self.freed==set(self.allocations);self.calls+=1
        if level==0:assert not self.output and not self.allocations;return raw
        assert len(self.output)==h;out=b''.join(self.output);return out if components==1 else bytes(v for i in range(w*h) for v in out[3*i:3*i+3][::-1])
def independent(raw,w,h,components,level):
    if not level:return raw
    center=(1+71*(level+1000)//999) if level<0 else (9+71*(1000-level)//999);neighbor=1 if level<0 else -1;divisor=center+8*neighbor;out=bytearray()
    for y in range(h):
        for x in range(w):
            for c in range(components):
                value=0
                for dy in (-1,0,1):
                    for dx in (-1,0,1):value+=raw[(min(h-1,max(0,y+dy))*w+min(w-1,max(0,x+dx)))*components+c]*(center if dx==dy==0 else neighbor)
                value=(value//divisor) if value>=0 else -((-value)//divisor);out.append(min(255,max(0,value)))
    return bytes(out)
def main():
    start=time.monotonic();model=Original();rng=random.Random(0x11363);cases=[];wire=bytearray()
    levels=(-1000,-999,-683,-1,0,1,683,999,1000)
    profiles=[(c,w,h,levels) for c in (1,3) for w,h in ((1,1),(1,4),(4,1),(2,2),(3,3),(5,4),(31,17))]+[(c,3,3,range(-1000,1001)) for c in (1,3)]
    for components,w,h,values in profiles:
        raw=bytes(rng.randrange(256) for _ in range(w*h*components))
        for level in values:
            actual=model.apply(raw,w,h,components,level);expected=independent(raw,w,h,components,level);assert actual==expected,(components,w,h,level,actual.hex(),expected.hex());cases.append(dict(components=components,w=w,h=h,level=level,input=raw.hex(),offset=len(wire),**pin(actual)));wire.extend(actual)
    (HERE/'image-cases.json').write_text(json.dumps(cases,indent=2)+'\n');(HERE/'original-image-vectors.bin').write_bytes(wire);result=dict(result='PASS-acquired-sharpen-packed-RGB-Gray-image-components',cases=len(cases),calls=model.calls,vectors=pin(wire),fixtures=model.fixtures,actual_GetLine_executed=True,actual_3x3_row_kernel_executed=True,palette_conversion_verified=False,whole_SDK_executed=False,Windows_execution=False,USB_opened=False,implementation_complete=False,driver_complete=False,seconds=time.monotonic()-start);(HERE/'image-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
