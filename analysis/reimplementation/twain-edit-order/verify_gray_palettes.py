"""Execute acquired Gray8 inversion/intensity through actual palette remap.
The bitmap, allocator and palette get/put are storage fixtures, no row math
is substituted. No whole original Apply, OS loading or scanner execution.
"""
from pathlib import Path
import hashlib,importlib.util,json,struct,time
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
spec=importlib.util.spec_from_file_location('gray_bitmap_base',HERE.parent/'twain-edit-palette/verify_sdk_bitmap.py');base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base);X=base.X
class Gray(base.Bitmap):
    def guard(self,m,a,size,ctx):
        if 0x1100edd0<=a<0x1100ef3d or 0x1100f0f0<=a<0x1100f1a0:return
        super().guard(m,a,size,ctx)
    def call(self,entry,args):
        m=self.mu;sp=0x20008000;m.reg_write(X.UC_X86_REG_ESP,sp);m.reg_write(X.UC_X86_REG_FPCW,0x27f);m.reg_write(X.UC_X86_REG_FPSW,0);m.reg_write(X.UC_X86_REG_FPTAG,0xffff);m.mem_write(sp,struct.pack('<'+'I'*(len(args)+1),0x30000000,*(v&0xffffffff for v in args)));self.outside=[]
        regs=(X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI)
        for r in regs:m.reg_write(r,0x51515151)
        m.emu_start(entry,0x30000000,timeout=1000000,count=200000);assert not self.outside and m.reg_read(X.UC_X86_REG_EIP)==0x30000000,(self.outside,hex(m.reg_read(X.UC_X86_REG_EIP)))
        assert m.reg_read(X.UC_X86_REG_EAX)==1 and m.reg_read(X.UC_X86_REG_ESP)==sp+4*(len(args)+1) and all(m.reg_read(r)==0x51515151 for r in regs) and not self.alloc
    def apply(self,brightness,invert):
        self.pixel=1;self.width=256;self.height=1;self.stride=256;self.raster=bytearray(range(256));self.palette=bytes(v for i in range(256) for v in (i,i,i,0));self.n=256;self.cursor=0x20080000;self.alloc={};self.output=None
        fields=[0]*42;fields[0]=168;fields[3:7]=[256,1,8,256];fields[7]=fields[8]=0x20180000;fields[9]=1;fields[10]=256;fields[14]=256;fields[28]=0x200e0000;fields[29]=256;self.mu.mem_write(0x20010000,struct.pack('<42I',*fields));self.mu.mem_write(0x20180000,bytes(self.raster));self.mu.mem_write(0x200e0000,self.palette)
        if invert:self.call(0x1100f0f0,[0x20010000])
        self.call(0x1100ee40,[0x20010000,brightness]);assert bytes(self.mu.mem_read(0x20180000,256))==bytes(range(256)) and self.raster==bytearray(range(256));return self.palette
def main():
    start=time.monotonic();model=Gray();luts=(HERE.parent/'twain-brightness/original-sdk-luts.bin').read_bytes();assert hashlib.sha256(luts).hexdigest()=='41c7e5a6e4f228088b59cb63700fd60a6767ec55359b814a93d424d336a86bbe';wire=bytearray()
    for inv in range(2):
        for b in range(-1000,1001):
            actual=model.apply(b,inv);table=luts[(b+1000)*256:(b+1001)*256];expected=bytes(v for i in range(256) for v in (table[255-i if inv else i],)*3+(0,));assert actual==expected,(b,inv);wire.extend(actual)
    (HERE/'original-gray-bitmap-palettes.bin').write_bytes(wire);result=dict(result='PASS-acquired-Gray8-invert-intensity-and-palette-dispatch',sources=model.pins,cases=4002,brightness_levels=2001,inversion_modes=2,indices_unchanged=True,palette_entries_per_case=256,bytes=len(wire),sha256=hashlib.sha256(wire).hexdigest(),storage_fixtures=model.stats,whole_original_Apply_executed=False,Windows_execution=False,USB_opened=False,driver_complete=False,seconds=time.monotonic()-start);(HERE/'original-gray-bitmap-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
