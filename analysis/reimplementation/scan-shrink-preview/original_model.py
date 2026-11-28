"""Bounded acquired L_ResampleBitmapInt with established row/allocator fixtures."""
from pathlib import Path
import importlib.util,struct
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
base=module('shrink_indexed_frame_base',HERE.parent/'indexed-frame/original_frame.py')
class Shrink(base.Resizer):
 def __init__(self):
  super().__init__();self.extra.extend([(0x10030d40,0x10031860),(0x10034b20,0x100364a0)])
 def run(self,address,args,registers):
  return super().run(0x10034b20 if address==0x10036590 and getattr(self,'shrinking',True) else address,args,registers)
 def frame(self,pixels,sw,sh,dw,dh,pixel,palette=None,shrink=True):
  self.shrinking=shrink
  if pixel==3:return super().frame(pixels,sw,sh,dw,dh,palette)
  self.palette=bytes([0,0,0,0,255,255,255,0]) if pixel==0 else b''.join(bytes([i,i,i,0]) for i in range(256)) if pixel==1 else b''
  return base.indexed.base.Reference.frame(self,pixels,sw,sh,dw,dh,pixel)
 def reduced_row(self,pixels,sw,dw,channels):
  self.mu.mem_write(0x20090000,pixels+bytes(32));self.mu.mem_write(0x20020000,bytes([0xa5])*(dw*channels+32))
  self.run(0x10030d40,[sw//dw,0,sw%dw,dw,sw,dw,int(sw<=dw),channels],[(base.X.UC_X86_REG_ECX,0x20090000),(base.X.UC_X86_REG_EDX,0x20020000),(base.X.UC_X86_REG_EAX,0)])
  assert bytes(self.mu.mem_read(0x20090000,len(pixels)))==pixels and bytes(self.mu.mem_read(0x20020000+dw*channels,32))==b'\xa5'*32
  return bytes(self.mu.mem_read(0x20020000,dw*channels))
if __name__=='__main__':
 model=Shrink()
 for pixel in (2,1,0,3):
  w,h=7,9;source=bytes((x*53+y*79+c*31)&255 for y in range(h) for x in range(w) for c in range(3 if pixel==2 else 1)) if pixel!=0 else bytes([0x96])*h
  palette=b''.join(bytes([i,i,i,0]) for i in range(256)) if pixel==3 else None
  print(pixel,model.frame(source,w,h,3,4,pixel,palette).hex())
