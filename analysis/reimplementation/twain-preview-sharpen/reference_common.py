"""Acquired prepass, resize, ordered SDK math and original level branch."""
from pathlib import Path
import hashlib,importlib.util,struct,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
sys.path.insert(0,str(HERE.parent/'twain-edit-pipeline'))
from generate_original import Components,module,pin
from original_compensation import Compensation
color=module('new_preview_color_reference',HERE.parent/'twain-edit-order/verify_colors.py')
resize=module('new_preview_resize_reference',HERE.parent/'scan-shrink-preview/original_model.py')
fit_module=module('new_preview_fit_reference',HERE.parent/'scan-shrink-preview/original_fit.py')
from original_window import Zoom
class Reference:
    def __init__(self):
        self.operations=Components();self.branch=Compensation();self.small=resize.Shrink();self.fit=fit_module.Fit();self.zoom=Zoom();self.rgb=color.old.conversion.Reference();self.inv=color.Invert().table(8)
        self.luts=(HERE.parent/'twain-brightness/original-sdk-luts.bin').read_bytes();assert pin(self.luts)['sha256']=='41c7e5a6e4f228088b59cb63700fd60a6767ec55359b814a93d424d336a86bbe'
        self.ds=color.old.brightness.Arithmetic('extracted/catalog/English/ScanDriver/M1130.ds',[(0x100233e0,0x1002342c),(0x1003a920,0x1003a9cb)]);self.bw=color.old.brightness.Arithmetic('extracted/catalog/English/ScanDriver/M1130.ds',[(0x10026a30,0x10026ad0)]);self.palettes={};self.offsets={};self.effective=[]
    def lut(self,n):return self.luts[(n+1000)*256:(n+1001)*256]
    def prepass(self,raw,w,h,source,target,xfer,b,c,inv=0,channels=(0,0,0)):
        if target>=2:
            rgb=b''.join(bytes((v,v,v)) for v in raw) if source==1 else raw
            out=bytes(self.lut(b)[self.lut(channels[i%3])[self.inv[v] if inv else v]] for i,v in enumerate(rgb));return out,2,b''
        if source==1:gray=raw
        else:
            rgb=bytes(self.inv[v] for v in raw) if inv else raw;gray=bytearray()
            for y in range(h):
                row=rgb[3*w*y:3*w*(y+1)];bgr=self.rgb.convert(row,w,24,24,0,1);gray.extend(self.rgb.convert(bgr,w,24,0))
            gray=bytes(gray)
        if b not in self.offsets:self.offsets[b]=self.ds.interpolate(b,-128,128,0x27f)
        out=bytes(max(0,min(255,v+self.offsets[b])) for v in gray) if target==1 and xfer==2 else gray
        pixel=3 if target==0 or c or (b and xfer!=2) or (source==1 and inv) else 1
        if target==0:
            key=b,inv
            if key not in self.palettes:
                threshold=255-self.ds.interpolate(b,0,255,0x27f);self.bw.reset();m=self.bw.mu;m.mem_write(0x20008000,struct.pack('<5I',0x30000000,0x20020000,256,threshold,inv));m.emu_start(0x10026a30,0x30000000,count=10000,timeout=1000000);assert not self.bw.outside;self.palettes[key]=bytes(m.mem_read(0x20020000,1024))
            palette=self.palettes[key]
        else:
            colors=[]
            for i in range(256):
                base=self.inv[i] if source==1 and inv else i;v=base if xfer==2 else self.lut(b)[base];colors.extend((v,v,v,0))
            palette=bytes(colors)
        return out,pixel,palette
    def apply(self,raw,w,h,pixel,palette,requested,master,records):
        width,height=w,h;adjusted=[]
        for kind,value in records:
            if kind==3:
                effective=self.branch.level(value,height,master,requested);self.effective.append(dict(level=value,height=height,master=master,pixel=requested,effective=effective));value=effective
            if kind==5 and (value//9000)%2:width,height=height,width
            adjusted.append((kind,value))
        return self.operations.apply(raw,w,h,pixel,palette,adjusted)
    def fitted(self,raw,w,h,pixel,cw=32,ch=24):
        dimensions,result,calls=self.fit.fit(w,h,cw,ch);assert result==1 and calls[-2:]==['Copy','Size'];dw,dh,flags=dimensions;assert flags==4
        return self.small.frame(raw,w,h,dw,dh,pixel,None,shrink=dw<=w and dh<=h),dw,dh
def bitmap(data,w,h,pixel,palette,dpi=150):
    bits=24 if pixel==2 else 8;stride=(w*(3 if pixel==2 else 1)+3)&~3;line=w*(3 if pixel==2 else 1)
    if pixel==2:data=b''.join(data[i:i+3][::-1] for i in range(0,len(data),3))
    pixels=b''.join(data[y*line:(y+1)*line]+bytes(stride-line) for y in range(h-1,-1,-1));count=len(palette)//4;ppm=(dpi*10000+127)//254
    return struct.pack('<IiiHHIIiiII',40,w,h,1,bits,0,len(pixels),ppm,ppm,count,0)+palette+pixels
