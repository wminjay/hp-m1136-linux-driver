"""Bounded original preview wrapper and coordinate rounding instructions.
Scanner, MFC strings/logging and mode query are explicit fixtures. No OS/USB.
"""
from pathlib import Path
import hashlib,itertools,json,struct
import pefile,unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
SOURCE='extracted/catalog/English/ScanDriver/M1130.ds';SHA='da1d5d74d3bde07df85f4fe6792520712b8414766aed06e982914663d4671253'
class Preview:
 def __init__(self):
  raw=(ROOT/SOURCE).read_bytes();assert hashlib.sha256(raw).hexdigest()==SHA;p=pefile.PE(data=raw);m=self.mu=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32);m.mem_map(0,4096);m.mem_write(0,b'\xff'*4);m.mem_map(0x10000000,(p.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(0x10000000,p.get_memory_mapped_image());m.mem_map(0x20000000,0x40000);m.mem_map(0x30000000,4096);m.hook_add(unicorn.UC_HOOK_CODE,self.hook)
 def word(self,address):return struct.unpack('<I',self.mu.mem_read(address,4))[0]
 def put(self,address,*values):self.mu.mem_write(address,struct.pack('<'+'I'*len(values),*values))
 def ret(self,value=0,pop=0):
  m=self.mu;sp=m.reg_read(X.UC_X86_REG_ESP);m.reg_write(X.UC_X86_REG_EAX,value);m.reg_write(X.UC_X86_REG_EIP,self.word(sp));m.reg_write(X.UC_X86_REG_ESP,sp+4+pop);m.reg_write(X.UC_X86_REG_ECX,0xc7c7c7c7);m.reg_write(X.UC_X86_REG_EDX,0xd8d8d8d8)
 def hook(self,m,address,size,_):
  if address==0x1003300a:self.ret(0x20011000)
  elif address==0x30000100:assert m.reg_read(X.UC_X86_REG_ECX)==0x20011000;self.ret(0x20013000)
  elif address==0x10032fff:self.ret(0,4)
  elif address==0x10022360:self.ret(self.device_mode)
  elif address==0x1001bd10:self.ret()
  elif address==0x1001fad0:
   assert self.word(m.reg_read(X.UC_X86_REG_ESP)+4)==0x20013010;self.observed=dict(x=self.word(0x1007a538),y=self.word(0x1007a540),selected=list(struct.unpack('<4I',m.mem_read(self.roi,16))),physical=list(struct.unpack('<4I',m.mem_read(0x1007d9ec,16))),backup=list(struct.unpack('<4I',m.mem_read(0x1007d9fc,16))),accepted=m.mem_read(0x1007dde1,1)[0]);self.ret(self.result)
  else:assert 0x100207e0<=address<0x10020a17 or 0x10023350<=address<0x100233a3,hex(address)
 def run(self,source_mode,device_mode,x,y,result,selected):
  m=self.mu;self.device_mode=device_mode;self.result=result;self.observed=None;self.roi=0x200167a4 if selected else 0x1007d9cc
  self.put(0x20011000,0x20012000);self.put(0x2001200c,0x30000100);self.put(0x2001300c,2);self.put(0x20013010,0);self.put(0x1007a55c,0 if selected else 0xffffffff);self.put(0x1007ecec,0x20015000 if selected else 0);self.put(0x1007ecf0,0x20015004 if selected else 0);self.put(0x20015000,0x20016000)
  self.put(0x1007a538,x);self.put(0x1007a540,y);m.mem_write(0x1007dbce,bytes([source_mode]));self.put(self.roi,101,203,307,409);self.put(0x1007d9ec,11,22,33,44);m.mem_write(0x1007dde1,b'\x01');m.mem_write(0x1007dde3,b'\x01\x01')
  self.put(0x20008000,0x30000000);m.reg_write(X.UC_X86_REG_ESP,0x20008000);m.reg_write(X.UC_X86_REG_FPCW,0x27f);m.reg_write(X.UC_X86_REG_FPSW,0);m.reg_write(X.UC_X86_REG_FPTAG,0xffff)
  for r in (X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI):m.reg_write(r,0x51515151)
  m.emu_start(0x100207e0,0x30000000,count=20000,timeout=1000000);assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==0x20008004
  assert all(m.reg_read(r)==0x51515151 for r in (X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI)) and m.reg_read(X.UC_X86_REG_FPCW)==0x27f
  assert self.observed and self.observed['x']==self.observed['y']==(300 if source_mode and device_mode else 150) and self.observed['selected']==self.observed['physical'] and self.observed['backup']==[11,22,33,44] and self.observed['accepted']==0
  assert self.word(0x1007a538)==self.word(0x1007a540)==x and list(struct.unpack('<4I',m.mem_read(self.roi,16)))==[101,203,307,409] and bytes(m.mem_read(0x1007dde3,2))==bytes([result,result]) and m.reg_read(X.UC_X86_REG_EAX)&255==result
  return dict(source_mode=source_mode,device_mode=device_mode,x_before=x,y_before=y,result=result,selected_image=selected,observed=self.observed,x_after=x,y_after=x)
def main():
 model=Preview();rows=[model.run(*args) for args in itertools.product((0,1),(0,1),(75,150,300,19200),(100,600),(0,1),(0,1))];(HERE/'original-preview-cases.json').write_text(json.dumps(rows,indent=2)+'\n');result=dict(result='PASS-bounded-original-preview-DPI-full-bed-selection-and-equal-axis-restore',source=SOURCE,sha256=SHA,cases=len(rows),physical_bounds=sorted({tuple(r['observed']['physical']) for r in rows}),scanner_calls_are_fixtures=True,MFC_strings_and_mode_query_are_fixtures=True,coordinate_rounding_instructions_executed=True,Windows_execution=False,USB_opened=False,driver_complete=False);(HERE/'original-preview-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
