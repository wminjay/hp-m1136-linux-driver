"""Execute acquired BGR+flag palette helper with an absent status callback."""
from pathlib import Path
import ctypes as C,hashlib,json,random,struct,subprocess
from verify_original import Original,HERE,ROOT,X
class Palette(Original):
 def guard(self,m,a,size,ctx):
  if a==0x1101658a:
   sp=m.reg_read(X.UC_X86_REG_ESP);target=struct.unpack('<I',m.mem_read(sp+4,4))[0];m.mem_write(target,bytes(4));self.ret(0,4);self.mark('absent-status-callback-fixture')
  elif 0x1100dd10<=a<0x1100de1b:return
  else:super().guard(m,a,size,ctx)
 def palette(self,source,table,channel):
  m=self.mu;self.outside=[];m.mem_write(0x20020000,table);m.mem_write(0x200e0000,source);fields=[0]*42;fields[0]=168;fields[0x1c]=0x200e0000;fields[0x1d]=len(source)//4;m.mem_write(0x20010000,struct.pack('<42I',*fields));m.reg_write(X.UC_X86_REG_ESP,0x20008000);m.reg_write(X.UC_X86_REG_ECX,0);m.reg_write(X.UC_X86_REG_EAX,100);m.mem_write(0x20008000,struct.pack('<4I',0x30000000,0x20010000,0x20020000,channel));m.emu_start(0x1100dd10,0x30000000,timeout=10000000,count=1000000)
  assert not self.outside and m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_EAX)==1,(self.outside,hex(m.reg_read(X.UC_X86_REG_EIP)))
  return bytes(m.mem_read(0x200e0000,len(source)))
def main():
 n=ROOT/'driver_reimplementation/native';library=HERE/'palette-reference.dylib';r=subprocess.run(['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-shared',str(n/'scan_contrast.c'),'-o',str(library)],capture_output=True,timeout=30)
 for name in ('stdout','stderr'):(HERE/('palette-compile.'+name)).write_bytes(getattr(r,name))
 assert not r.returncode,r.stderr
 lib=C.CDLL(str(library));lib.sc_contrast_table.argtypes=[C.c_int32,C.c_uint32,C.c_void_p,C.c_uint32];lib.sc_signed_lut.argtypes=[C.c_void_p,C.c_uint32,C.c_uint32];lib.sc_remap_palette4.argtypes=[C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32]
 original=Palette();all_raw=(HERE/'original-luts.bin').read_bytes();cases=json.loads((HERE/'lut-cases.json').read_bytes());all_new=bytearray()
 # Replay every acquired table using the final source, including signed LUTs.
 for c in cases:
  out=(C.c_uint32*c['entries'])();assert not lib.sc_contrast_table(c['contrast'],c['entries'],out,c['entries'])
  if c['signed']:assert not lib.sc_signed_lut(out,c['entries'],c['entries'])
  raw=bytes(out);assert raw==all_raw[c['offset']:c['offset']+c['bytes']];all_new.extend(raw)
 assert bytes(all_new)==all_raw
 vectors=bytearray();palette_cases=[];rng=random.Random(0x1136c)
 for colors in (1,2,3,16,17,256):
  source=bytes(rng.randrange(256) for _ in range(colors*4))
  if colors==2:source=bytes((0,0,0,7,255,255,255,169))
  for contrast in (-1000,-683,-1,0,1,683,1000):
   table=(C.c_uint32*256)();assert not lib.sc_contrast_table(contrast,256,table,256)
   for channel in range(4):
    expected=original.palette(source,bytes(table),channel);out=(C.c_ubyte*len(source))();src=C.create_string_buffer(source);assert not lib.sc_remap_palette4(src,colors,table,channel,out,len(out)) and bytes(out)==expected
    inplace=C.create_string_buffer(source);assert not lib.sc_remap_palette4(inplace,colors,table,channel,inplace,len(source)) and inplace.raw[:len(source)]==expected
    palette_cases.append(dict(colors=colors,contrast=contrast,channel=channel,input=source.hex(),output=expected.hex()));vectors.extend(expected)
 (HERE/'palette-cases.json').write_text(json.dumps(palette_cases,indent=2)+'\n');(HERE/'original-palettes.bin').write_bytes(vectors)
 result=dict(result='PASS-acquired-palette-remap-and-final-source-LUT-replay',cases=len(palette_cases),bytes=len(vectors),sha256=hashlib.sha256(vectors).hexdigest(),independent_calls=2*len(palette_cases),LUT_replay_tables=len(cases),LUT_replay_sha256=hashlib.sha256(all_new).hexdigest(),substitutions=original.stats,whole_bitmap_processing=False,Windows_execution=False,USB=False,driver_complete=False)
 (HERE/'palette-reference-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
if __name__=='__main__':main()
