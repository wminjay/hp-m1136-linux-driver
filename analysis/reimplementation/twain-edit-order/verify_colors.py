"""Original bounded inversion/plane/threshold instructions and preview composition.
Storage, CRT copy and allocated LUT buffers are explicit fixtures. This does
not execute whole Apply, the whole ColorSeparate/Merge, Windows or a device.
"""
from pathlib import Path
import hashlib,importlib.util,itertools,json,random,struct,sys,time
import pefile,unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def module(name,path):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
sys.path.insert(0,str(HERE.parent/'twain-resample-color'))
old=module('color_edit_old',HERE.parent/'twain-live-preview/verify_original.py')
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
class Invert(old.brightness.Arithmetic):
    def __init__(self):super().__init__('extracted/support/Ltimgutl15u.dll',[(0x1000f0f0,0x1000f1a0)])
    def guard(self,m,a,size,ctx):
        sp=m.reg_read(X.UC_X86_REG_ESP)
        if a==0x1000edd0:
            bitmap,table,count=struct.unpack('<3I',m.mem_read(sp+4,12));assert bitmap==0x20010000
            m.mem_write(table,struct.pack('<I',0x20020000));m.mem_write(count,struct.pack('<I',256));ret=struct.unpack('<I',m.mem_read(sp,4))[0];m.reg_write(X.UC_X86_REG_EAX,1);m.reg_write(X.UC_X86_REG_ESP,sp+16);m.reg_write(X.UC_X86_REG_EIP,ret);return
        if a==0x1000ed20:
            bitmap,table,count,region,callback,amount=struct.unpack('<6I',m.mem_read(sp+4,24));assert (bitmap,table,count,region,callback,amount)==(0x20010000,0x20020000,256,0,0,100)
            self.output=struct.unpack('<256I',m.mem_read(table,1024));m.emu_stop();return
        super().guard(m,a,size,ctx)
    def table(self,bits):
        self.reset();m=self.mu;m.mem_write(0x20010000,bytes(168));m.mem_write(0x20010000,struct.pack('<I',168));m.mem_write(0x20010014,struct.pack('<I',bits));m.mem_write(0x20008000,struct.pack('<2I',0x30000000,0x20010000));self.output=None
        m.emu_start(0x1000f0f0,0x30000000,timeout=1000000,count=10000);assert not self.outside and self.output is not None;return bytes(self.output)
class Planes:
    def __init__(self):
        self.models=[]
        for name in ('ltimgclr15u.dll','Ltdis15u.dll'):
            raw=(ROOT/'extracted/support'/name).read_bytes();p=pefile.PE(data=raw);m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32);m.mem_map(0x10000000,(p.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(0x10000000,p.get_memory_mapped_image());m.mem_map(0x20000000,0x40000);m.mem_map(0x30000000,4096);self.models.append(m)
        self.models[0].hook_add(unicorn.UC_HOOK_CODE,lambda m,a,n,c: self.guard(m,a,0));self.models[1].hook_add(unicorn.UC_HOOK_CODE,lambda m,a,n,c: self.guard(m,a,1));self.copies=0;self.calls=0
    def guard(self,m,a,model):
        if model==1 and a==0x1003635a:
            sp=m.reg_read(X.UC_X86_REG_ESP);ret,out,source,n=struct.unpack('<4I',m.mem_read(sp,16));assert n==self.width*3;m.mem_write(out,bytes(m.mem_read(source,n)));m.reg_write(X.UC_X86_REG_EAX,out);m.reg_write(X.UC_X86_REG_ESP,sp+16);m.reg_write(X.UC_X86_REG_EIP,ret);self.copies+=1;return
        assert (0x1001fbc0<=a<0x1001fc39) if model==0 else (0x100048b0<=a<0x10004914 or 0x10004440<=a<0x100045c4),hex(a)
    def split(self,bgr):
        assert len(bgr)%3==0;self.width=w=len(bgr)//3;m=self.models[1];sp=0x20008000;m.mem_write(0x20020000,bgr);m.mem_write(sp,struct.pack('<6I',0x30000000,0x20020000,0x20021000,w,0,0));m.reg_write(X.UC_X86_REG_ESP,sp);m.emu_start(0x100048b0,0x30000000,timeout=1000000,count=10000);assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==sp+24 and m.reg_read(X.UC_X86_REG_EAX)==1;data=bytes(m.mem_read(0x20021000,3*w));assert data==bgr
        m=self.models[0];m.reg_write(X.UC_X86_REG_ESP,sp);m.reg_write(X.UC_X86_REG_ESI,0x20010000);m.reg_write(X.UC_X86_REG_EBX,0x20020000);m.mem_write(0x2001000c,struct.pack('<I',w));m.mem_write(0x20020000,data)
        for offset,address in ((0x14,0x20021000),(0x18,0x20022000),(0x1c,0x20023000),(0x20,0x20024000)):m.mem_write(sp+offset,struct.pack('<I',address));m.mem_write(address,b'\xa5'*(w+16))
        m.mem_write(sp+0x514,struct.pack('<I',3));m.emu_start(0x1001fbc0,0x1001fc39,timeout=1000000,count=10000);assert m.reg_read(X.UC_X86_REG_EIP)==0x1001fc39
        rows=[]
        for address in (0x20021000,0x20022000,0x20023000):assert bytes(m.mem_read(address+w,16))==b'\xa5'*16;rows.append(bytes(m.mem_read(address,w)))
        assert rows==[bgr[c::3] for c in range(3)];self.calls+=1;return rows
class BW(old.brightness.Arithmetic):
    def __init__(self):
        super().__init__('extracted/support/Ltimgutl15u.dll',[(0x10008330,0x10008580)]);self.palette=bytes(v for i in range(256) for v in (255-i,)*3+(0,));self.output=None;self.calls=0
    def guard(self,m,a,size,ctx):
        if a in (0x100165a2,0x100165de):
            sp=m.reg_read(X.UC_X86_REG_ESP);ret,bitmap,start,n,target=struct.unpack('<5I',m.mem_read(sp,20));assert bitmap==0x20010000 and not start and n==256
            if a==0x100165a2:m.mem_write(target,self.palette)
            else:self.output=bytes(m.mem_read(target,1024))
            m.reg_write(X.UC_X86_REG_EAX,1);m.reg_write(X.UC_X86_REG_ESP,sp+20);m.reg_write(X.UC_X86_REG_EIP,ret);return
        assert 0x10008330<=a<0x10008580,hex(a)
    def threshold(self,t):
        m=self.mu;self.reset();self.output=None;m.mem_write(0x20010028,struct.pack('<I',256));m.mem_write(0x20021000,struct.pack('<3I',0x20020000,0x20020400,0x20020800));m.mem_write(0x20008000,struct.pack('<7I',0x30000000,0x20010000,t,255,0xffffff,0,0x20021000));m.emu_start(0x10008330,0x30000000,timeout=1000000,count=100000);assert self.output is not None;self.calls+=1;return self.output
def main():
    start=time.monotonic();conversion=old.conversion.Reference();invert=Invert();inverse=invert.table(8);assert inverse==invert.table(24)==bytes(range(255,-1,-1));planes=Planes();rng=random.Random(0x1136c0)
    for w in (1,2,3,7,17,33,256):
        rgb=bytes(rng.randrange(256) for _ in range(w*3));bgr=conversion.convert(rgb,w,24,24,0,1);rows=planes.split(bgr);assert rows==[rgb[c::3] for c in (2,1,0)]
    final_bw=BW()
    for t in range(256):assert final_bw.threshold(t)==bytes(v for i in range(256) for v in ((255 if 255-i>=t else 0),)*3+(0,)),t
    raw=(HERE.parent/'twain-brightness/original-sdk-luts.bin').read_bytes();assert pin(raw)['sha256']=='41c7e5a6e4f228088b59cb63700fd60a6767ec55359b814a93d424d336a86bbe';lut=lambda n:raw[(n+1000)*256:(n+1001)*256]
    ds=old.brightness.Arithmetic('extracted/catalog/English/ScanDriver/M1130.ds',[(0x100233e0,0x1002342c),(0x1003a920,0x1003a9cb)]);bw=old.brightness.Arithmetic('extracted/catalog/English/ScanDriver/M1130.ds',[(0x10026a30,0x10026ad0)]);old.contrast.mp.mp.dps=100;contrast=old.contrast.Original();bs=(-683,0,500);cs=(-683,0,1000);tables={c:struct.unpack('<256I',contrast.table(c,256)) for c in cs};memory={b:ds.interpolate(b,-128,128,0x27f) for b in bs};palettes={}
    for b,inverted in itertools.product(bs,range(2)):
        threshold=255-ds.interpolate(b,0,255,0x27f);bw.reset();m=bw.mu;m.mem_write(0x20008000,struct.pack('<5I',0x30000000,0x20020000,256,threshold,inverted));m.emu_start(0x10026a30,0x30000000,count=10000,timeout=1000000);assert not bw.outside;palettes[b,inverted]=bytes(m.mem_read(0x20020000,1024))
    records=[];vectors=bytearray();conversions=0
    for source,(w,h) in itertools.product((1,2),((3,2),(7,3),(256,1))):
        stride=w*(3 if source==2 else 1)+2;data=bytes((x*17+33)%256 for x in range(stride*h));base=bytes(v for y in range(h) for v in data[y*stride:y*stride+w*(3 if source==2 else 1)])
        for target,xfer,inv,b,c,channels in itertools.product(range(4),range(3),range(2),bs,cs,((0,0,0),(683,-37,-500))):
            colors=bytearray(1024);count=0
            if target>=2:
                rgb=bytes(v for v in base for _ in range(3)) if source==1 else base
                transformed=bytes(lut(channels[i%3])[inverse[v] if inv else v] for i,v in enumerate(rgb));out=bytes(tables[c][lut(b)[v]] for v in transformed);pixel=2;out_stride=3*w
            else:
                if source==1:gray=base
                else:
                    rgb=bytes(inverse[v] for v in base) if inv else base;gray=bytearray()
                    for y in range(h):row=rgb[y*3*w:(y+1)*3*w];bgr=conversion.convert(row,w,24,24,0,1);gray.extend(conversion.convert(bgr,w,24,0));conversions+=2
                out=bytes(max(0,min(255,v+memory[b])) for v in gray) if target==1 and xfer==2 else bytes(gray);count=256;out_stride=w;pixel=3 if target==0 or c or (b and xfer!=2) or (source==1 and inv) else 1
                if target==0:colors[:]=palettes[b,inv]
                else:
                    for i in range(256):
                        v=inverse[i] if source==1 and inv else i;v=v if xfer==2 else lut(b)[v];colors[4*i:4*i+3]=bytes([v])*3
                for i in range(256):
                    for k in range(3):colors[4*i+k]=tables[c][colors[4*i+k]]
            gold=struct.pack('<4I',pixel,out_stride,len(out),count)+colors+out;records.append(dict(w=w,h=h,stride=stride,source=source,target=target,xfer=xfer,invert=inv,brightness=b,contrast=c,channels=channels,input=data.hex(),offset=len(vectors),**pin(gold)));vectors.extend(gold)
    (HERE/'color-cases.json').write_text(json.dumps(records,indent=2)+'\n');(HERE/'original-color-vectors.bin').write_bytes(vectors)
    result=dict(result='PASS-acquired-inversion-plane-order-and-preview-component-reference',cases=len(records),vectors=pin(vectors),original_invert_tables=2,original_channel_plane_rows=planes.calls,colorspace_copy_fixtures=planes.copies,acquired_conversion_rows=conversions,original_threshold_palettes=6,original_inverted_final_thresholds=final_bw.calls,whole_original_Apply_executed=False,whole_original_ColorSeparateMerge_executed=False,Windows_execution=False,USB_opened=False,driver_complete=False,seconds=time.monotonic()-start)
    (HERE/'original-color-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
