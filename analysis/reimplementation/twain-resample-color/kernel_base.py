from pathlib import Path
import json,struct,pefile,unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
class Kernel:
 def __init__(self):
  record=json.loads((HERE/'original-source.json').read_text());p=pefile.PE(str(ROOT/record['path']));self.mu=m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32);m.mem_map(0x10000000,(p.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(0x10000000,p.get_memory_mapped_image());m.mem_map(0x20000000,0x400000);m.mem_map(0x30000000,0x1000);m.mem_write(0x10071754,bytes(4));self.ranges=record['ranges'];self.outside=[];m.hook_add(unicorn.UC_HOOK_CODE,self.guard)
 def guard(self,m,a,size,_):
  if not any(lo<=a<hi for lo,hi in self.ranges):self.outside.append(hex(a));m.emu_stop()
 def run(self,a,args,registers):
  m=self.mu;self.outside=[];m.reg_write(X.UC_X86_REG_ESP,0x20008000);m.reg_write(X.UC_X86_REG_FPCW,0x27f);m.reg_write(X.UC_X86_REG_FPSW,0);m.reg_write(X.UC_X86_REG_FPTAG,0xffff);m.mem_write(0x20008000,struct.pack('<'+'I'*(len(args)+1),0x30000000,*args))
  for r,v in registers:m.reg_write(r,v)
  m.emu_start(a,0x30000000,timeout=10000000,count=10000000);assert not self.outside and m.reg_read(X.UC_X86_REG_EIP)==0x30000000,(self.outside,hex(m.reg_read(X.UC_X86_REG_EIP)))
 def row(self,pixels,width,new_width,channels=1):
  m=self.mu;m.mem_write(0x20010000,pixels+bytes(32));m.mem_write(0x20020000,bytes([0xa5])*(new_width*channels+32));m.mem_write(0x20030000,bytes([0xa5])*(width*channels*4+32));m.mem_write(0x20040000,bytes([0xa5])*(width*channels*4+32))
  self.run(0x10032e50,[0,new_width//width,0,new_width%width,0,new_width,width,new_width,1,0x20020000,0x20030000,0x20040000,channels],[(X.UC_X86_REG_EAX,0x20010000),(X.UC_X86_REG_ECX,width)])
  return bytes(m.mem_read(0x20020000,new_width*channels)),struct.unpack('<'+'f'*(width*channels),m.mem_read(0x20030000,width*channels*4))
if __name__=='__main__':
 k=Kernel()
 for values in ([0],[0,255],[0,255,0],[0,255,0,255],[0,255,0,255,0],[5,25,75,155,235,255]):
  for ratio in (1,2,3,4):
   out,coeff=k.row(bytes(values),len(values),len(values)*ratio);print(values,ratio,list(out),coeff)
