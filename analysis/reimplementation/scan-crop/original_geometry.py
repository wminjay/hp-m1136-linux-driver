"""Same original SDK buffer kernels, with bounded tall/narrow storage fixtures."""
from pathlib import Path
import importlib.util
HERE=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('crop_large_geometry_base',HERE.parent/'twain-orientation/original_pixels.py');base=importlib.util.module_from_spec(s);s.loader.exec_module(base)
class Geometry(base.Original):
    def frame(self,pixels,w,h,pixel,orientation):
        assert 0<=orientation<8 and 0<=pixel<=3 and 0<w<=65535 and 0<h<=65535
        bits=1 if pixel==0 else 24 if pixel==2 else 8;line=(w*bits+7)//8;stride=(w*bits+31)//32*4
        q=orientation&3;ow,oh=(h,w) if q&1 else (w,h);os=(ow*bits+31)//32*4
        assert stride*h<0x70000 and os*oh<0x70000 and len(pixels)==line*h
        raw=b''.join(pixels[y*line:(y+1)*line]+b'\xe7'*(stride-line) for y in range(h));src=0x20010000;dst=0x20090000;self.mu.mem_write(src,raw+bytes(32));self.next=0x20200000;assert not self.allocations
        if orientation&4:
            for y in range(h):self.run(0x10027d10,[src+y*stride,w,bits])
        self.mu.mem_write(dst,b'\xa5'*(os*oh+32))
        if q==0:output=bytes(self.mu.mem_read(src,stride*h))
        else:
            if q==2:self.run(0x10045a40,[src,dst,w,h,bits])
            else:self.run(0x10045760,[src,dst,int(q==1),w,h,bits])
            assert bytes(self.mu.mem_read(dst+os*oh,32))==b'\xa5'*32;output=bytes(self.mu.mem_read(dst,os*oh))
        assert not self.allocations
        n=(ow*bits+7)//8;packed=bytearray(b''.join(output[y*os:y*os+n] for y in range(oh)))
        if bits==1 and ow%8:
            for y in range(oh):packed[y*n+n-1]&=255<<(8-ow%8)&255
        return bytes(packed)
