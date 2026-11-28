"""Acquired 8-bit saturation export, RGB row kernel and BGRA palette path.
ImageProcess row/clip storage, absent status and palette get/put are fixtures.
No OS loading, full original Apply, 16-bit support or hardware claim.
"""
from pathlib import Path
import ctypes as C,hashlib,json,random,struct,subprocess,time
import pefile,unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
class Original:
    def __init__(self):
        raw=(ROOT/'extracted/support/ltimgclr15u.dll').read_bytes();assert pin(raw)['sha256']=='64d0a6451eb7710f108e85accd90dbd7be42a93939e6749c9a53ee1f1c2d4030';p=pefile.PE(data=raw);self.mu=m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32);m.mem_map(0x10000000,(p.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(0x10000000,p.get_memory_mapped_image());m.mem_map(0x20000000,0x100000);m.mem_map(0x30000000,4096);m.hook_add(unicorn.UC_HOOK_CODE,self.guard);self.calls=0;self.fixtures={}
    def ret(self,value,pop):
        m=self.mu;sp=m.reg_read(X.UC_X86_REG_ESP);ret=struct.unpack('<I',m.mem_read(sp,4))[0];m.reg_write(X.UC_X86_REG_EAX,value);m.reg_write(X.UC_X86_REG_ESP,sp+4+pop);m.reg_write(X.UC_X86_REG_EIP,ret)
    def guard(self,m,a,size,ctx):
        sp=m.reg_read(X.UC_X86_REG_ESP)
        def args(n):return struct.unpack('<'+'I'*n,m.mem_read(sp+4,4*n))
        if a in (0x1002c212,0x1002c218):
            bitmap,start,n,buffer=args(4);assert bitmap==0x20010000 and not start and n==self.count and self.mode=='palette'
            if a==0x1002c212:m.mem_write(buffer,self.raw);self.ret(n,16)
            else:self.output=bytes(m.mem_read(buffer,4*n));self.ret(1,16)
        elif a==0x1002c23c:m.mem_write(args(1)[0],bytes(4));self.ret(0,4)
        elif a==0x1002c30e:
            bitmap,out,flags=args(3);assert bitmap==0x20010000 and flags==2 and self.mode=='rgb';m.mem_write(out,struct.pack('<I',0x20030000));self.ret(1,12)
        elif a in (0x1002c344,0x1002c374):assert args(1)==(0x20030000,);self.ret(0x20040000 if a==0x1002c344 else 0x20060000,4)
        elif a==0x1002c32c:assert args(1)==(0x20030000,);self.ret(1,4)
        elif a==0x1002c37a:
            context,out=args(2);assert context==0x20030000;m.mem_write(out,struct.pack('<4I',0,0,self.count,1));self.ret(1,8)
        elif a in (0x1002c314,0x1002c31a):assert args(1)==(0x20030000,);self.ret(8 if a==0x1002c314 else 3,4)
        elif a==0x1002c332:
            context,buffer,y,segments,n=args(5);assert (context,buffer,y,segments)==(0x20030000,0x20040000,0,0x20060000);m.mem_write(buffer,self.raw);m.mem_write(segments,struct.pack('<2I',0,self.count));m.mem_write(n,struct.pack('<I',2));self.ret(1,20)
        elif a==0x1002c33e:
            assert args(5)==(0x20030000,0x20040000,0,0x20060000,2);self.output=bytes(m.mem_read(0x20040000,3*self.count));self.ret(1,20)
        elif a==0x1002c302:assert args(1)==(0x20030000,);self.ret(1,4)
        elif a==0x1002c1ac:assert args(3)[0] in (0x20040000,0x20060000);self.ret(1,12)
        else:
            assert 0x10013480<=a<0x10013970 or 0x100127d0<=a<0x10012840 or 0x10012fc0<=a<0x10013360,hex(a);return
        self.fixtures[hex(a)]=self.fixtures.get(hex(a),0)+1
    def apply(self,raw,level,mode):
        self.mode=mode;self.count=len(raw)//(4 if mode=='palette' else 3);self.raw=raw if mode=='palette' else bytes(v for i in range(self.count) for v in raw[3*i:3*i+3][::-1]);self.output=None;m=self.mu;fields=[0]*42;fields[0]=168;fields[3:7]=[self.count,1,8 if mode=='palette' else 24,((len(raw)+3)//4)*4];fields[9]=1;fields[10]=self.count if mode=='palette' else 0;fields[13]=1;m.mem_write(0x20010000,struct.pack('<42I',*fields));sp=0x20008000;m.mem_write(sp,struct.pack('<3I',0x30000000,0x20010000,level&0xffffffff));m.reg_write(X.UC_X86_REG_ESP,sp)
        registers=(X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI)
        for r in registers:m.reg_write(r,0x51515151)
        m.emu_start(0x10013480,0x30000000,timeout=10000000,count=5000000);assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==sp+12 and m.reg_read(X.UC_X86_REG_EAX)==1 and all(m.reg_read(r)==0x51515151 for r in registers) and self.output is not None;self.calls+=1
        return self.output if mode=='palette' else bytes(v for i in range(self.count) for v in self.output[3*i:3*i+3][::-1])
def main():
    start=time.monotonic();native=ROOT/'driver_reimplementation/native';path=HERE/'saturation-reference.dylib';r=subprocess.run(['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-shared','-fPIC','-I'+str(native),str(native/'scan_saturation.c'),'-o',str(path)],capture_output=True,timeout=45)
    for name in ('stdout','stderr'):(HERE/('compile.'+name)).write_bytes(getattr(r,name))
    assert not r.returncode and not r.stderr,r.stderr;lib=C.CDLL(str(path))
    for n in ('ss_rgb8','ss_palette4'):getattr(lib,n).argtypes=[C.c_void_p,C.c_uint32,C.c_int32,C.c_void_p,C.c_uint32]
    model=Original();rng=random.Random(0x1136a7);colors=[(0,0,0),(255,255,255),(255,0,0),(0,255,0),(0,0,255),(255,255,0),(255,0,255),(0,255,255),(1,2,3),(127,128,129),(128,127,126),(254,255,253),(1,1,1),(127,127,127),(128,128,128),(254,254,254)];colors+=[tuple(rng.randrange(256) for _ in range(3)) for _ in range(16)];small=bytes(v for c in colors for v in c);large=bytes(rng.randrange(256) for _ in range(768));cases=[];wire=bytearray();neutral_changes=0
    for level,source in [(n,small) for n in range(-1000,1001)]+[(n,large) for n in (-1000,-999,-683,-1,0,1,683,999,1000)]:
        outputs=[]
        for mode in ('rgb','palette'):
            raw=source if mode=='rgb' else bytes(v for i in range(len(source)//3) for v in (*source[3*i:3*i+3][::-1],(i*37)&255));expected=model.apply(raw,level,mode);out=C.create_string_buffer(len(raw));code=getattr(lib,'ss_rgb8' if mode=='rgb' else 'ss_palette4')(C.create_string_buffer(raw),len(raw)//(3 if mode=='rgb' else 4),level,out,len(raw));actual=out.raw;assert code==0 and actual==expected,(level,mode,next((i for i,(a,b) in enumerate(zip(actual,expected)) if a!=b),None),actual.hex(),expected.hex());cases.append(dict(mode=mode,level=level,input=raw.hex(),offset=len(wire),**pin(expected)));wire.extend(expected);outputs.append(expected if mode=='rgb' else bytes(v for i in range(len(source)//3) for v in expected[4*i:4*i+3][::-1]))
            if level==0:neutral_changes+=sum(a!=b for a,b in zip(raw,expected))
        assert outputs[0]==outputs[1],level
    (HERE/'saturation-cases.json').write_text(json.dumps(cases,indent=2)+'\n');(HERE/'original-saturation-vectors.bin').write_bytes(wire);result=dict(result='PASS-acquired-saturation-export-row-and-palette-vs-independent-C',cases=len(cases),calls=model.calls,levels=2001,explicit_zero_changes=neutral_changes,vectors=pin(wire),fixtures=model.fixtures,full_width_pixel_alpha_preserved=True,whole_original_Apply_executed=False,Windows_execution=False,USB_opened=False,driver_complete=False,seconds=time.monotonic()-start);(HERE/'original-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
