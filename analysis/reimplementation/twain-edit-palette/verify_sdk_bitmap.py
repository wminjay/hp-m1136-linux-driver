"""Run acquired contrast export through its actual LUT-remap dispatch/loops.
CRT math/truncation, allocation, palette/row storage and no-status callbacks
are fixtures. No whole ApplyScanEdits, Windows OS or physical scan execution.
"""
from pathlib import Path
import hashlib,importlib.util,json,struct,sys
import mpmath as mp
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
p=ROOT/'analysis/reimplementation/scan-contrast/verify_original.py';spec=importlib.util.spec_from_file_location('contrast_acquired_reference',p);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);Original=module.Original;X=module.X
class Bitmap(Original):
 def guard(self,m,a,size,ctx):
  sp=m.reg_read(X.UC_X86_REG_ESP)
  def args(n):return struct.unpack('<'+'I'*n,m.mem_read(sp+4,4*n))
  if a==0x1001d750:
   bitmap=0x20010000;fields=list(struct.unpack('<42I',m.mem_read(bitmap,168)));fields[3]=self.width;fields[4]=self.height;fields[5]=(1,8,24)[self.pixel];fields[6]=self.stride;fields[7]=fields[8]=0x20180000;fields[9]=1;fields[10]=len(self.palette)//4;fields[14]=len(self.raster);fields[28]=0x200e0000;fields[29]=fields[10];m.mem_write(bitmap,struct.pack('<42I',*fields));m.mem_write(0x20180000,bytes(self.raster));m.mem_write(0x200e0000,self.palette);return
  if a==0x1002c356:m.reg_write(X.UC_X86_REG_EIP,0x1100ed20);return
  if a==0x11016542:
   count,unit,line,file=args(4);n=count*unit;assert 0<n<=300000;address=self.cursor;self.cursor+=(n+15)&~15;assert self.cursor<0x203f0000;self.alloc[address]=n;m.mem_write(address,bytes([0xa5])*n);self.ret(address,16);self.mark('allocator-storage-fixture');return
  if a==0x1101657e:
   dst,src,n=args(3);assert n==self.n*4;m.mem_write(dst,bytes(m.mem_read(src,n)));self.ret(dst,12);self.mark('LUT-copy-storage-fixture');return
  if a==0x1101653c:
   address,line,file=args(3);assert address in self.alloc;self.alloc.pop(address);self.ret(1,12);self.mark('allocator-free-storage-fixture');return
  if a==0x1101658a:
   target=args(1)[0];m.mem_write(target,bytes(4));self.ret(0,4);self.mark('absent-status-callback-fixture');return
  if a in (0x110165ea,0x110165de):
   bitmap,start,count,buffer=args(4);assert bitmap==0x20010000 and not start and count==len(self.palette)//4
   if a==0x110165ea:m.mem_write(buffer,self.palette);self.ret(count,16);self.mark('palette-get-storage-fixture')
   else:self.palette=bytes(m.mem_read(buffer,count*4));m.mem_write(0x200e0000,self.palette);self.output=b'palette-written';self.ret(1,16);self.mark('palette-put-storage-fixture')
   return
  if a==0x11007220:
   bitmap,out,flags=args(3);assert bitmap==0x20010000 and self.pixel==2 and flags==0x20
   state=[0]*0x108;state[3]=24;state[5]=bitmap;state[0x107]=self.stride;m.mem_write(0x20140000,struct.pack('<'+'I'*len(state),*state));m.mem_write(out,struct.pack('<I',0x20140000));self.ret(1,12);self.mark('row-process-init-storage-fixture');return
  if a==0x1101663e:
   bitmap,out=args(2);assert bitmap==0x20010000;m.mem_write(out,struct.pack('<I',2));self.ret(1,8);self.mark('full-row-segment-count-fixture');return
  if a==0x11007850:
   assert args(3)==(0x20140000,0,100);self.ret(1,12);self.mark('status-init-fixture');return
  if a==0x11007ad0:
   state,out=args(2);assert state==0x20140000;m.mem_write(out,struct.pack('<4I',0,0,self.width,self.height));self.ret(1,8);self.mark('full-image-clip-fixture');return
  if a==0x11007b10:
   state,buffer,y,segments,count=args(5);assert state==0x20140000 and y<self.height;m.mem_write(buffer,bytes(m.mem_read(0x20180000+y*self.stride,self.stride)));m.mem_write(segments,struct.pack('<2I',0,self.width));m.mem_write(count,struct.pack('<I',2));self.ret(1,20);self.mark('row-get-storage-fixture');return
  if a==0x11007cd0:
   state,buffer,y,segments,count,flag=args(6);assert state==0x20140000 and count==2 and flag==1 and y<self.height;self.raster[y*self.stride:(y+1)*self.stride]=m.mem_read(buffer,self.stride);m.mem_write(0x20180000+y*self.stride,bytes(self.raster[y*self.stride:(y+1)*self.stride]));self.output=b'row-written';self.ret(1,24);self.mark('row-put-storage-fixture');return
  if a==0x11008220:assert args(1)==(0x20140000,);self.ret(1,4);self.mark('row-process-term-fixture');return
  if a==0x11016548:assert args(1)==(0x20010000,);self.ret(1,4);self.mark('bitmap-heap-trim-fixture');return
  if any(lo<=a<hi for lo,hi in [(0x1100d580,0x1100d60c),(0x1100d750,0x1100d8c0),(0x1100de20,0x1100e150),(0x1100e150,0x1100e270),(0x1100ebc0,0x1100ed20),(0x1100ed20,0x1100ed90)]):return
  super().guard(m,a,size,ctx)
 def run_bitmap(self,pixel,width,height,base,contrast):
  self.pixel=pixel;self.width=width;self.height=height;self.stride=((width*(1,8,24)[pixel]+31)//32)*4;self.raster=bytearray([0xe7]*(self.stride*height))
  for y in range(height):
   if pixel==2:self.raster[y*self.stride:y*self.stride+width*3]=base[y*width*3:(y+1)*width*3]
   elif pixel==1:self.raster[y*self.stride:y*self.stride+width]=base[y*width*3:(y+1)*width*3:3]
   else:
    for i in range((width+7)//8):self.raster[y*self.stride+i]=0
    for x in range(width):
     assert base[(y*width+x)*3] in (0,255)
     if base[(y*width+x)*3]:self.raster[y*self.stride+x//8]|=128>>(x&7)
  before=bytes(self.raster);self.palette=bytes(v for i in range(2 if pixel==0 else 256 if pixel==1 else 0) for v in ((255*i if pixel==0 else i),)*3+(0,))
  self.table(contrast,256,0)
  self.raster[:]=self.mu.mem_read(0x20180000,len(before))
  self.palette=bytes(self.mu.mem_read(0x200e0000,len(self.palette)))
  if pixel<=1:assert bytes(self.raster)==before
  result=bytearray()
  for y in range(height):
   for x in range(width):
    if pixel==2:result.extend(self.raster[y*self.stride+3*x:y*self.stride+3*x+3])
    else:
     index=(1 if self.raster[y*self.stride+x//8]&(128>>(x&7)) else 0) if pixel==0 else self.raster[y*self.stride+x];result.extend(self.palette[4*index:4*index+3]) # all three components equal
  return bytes(result)
def main():
 mp.mp.dps=100;model=Bitmap();old=ROOT/'analysis/reimplementation/twain-high-dpi';raw=(old/'original-capture-rgb.bin').read_bytes();images={};at=0
 for c in json.loads((old/'capture-cases.json').read_bytes()):images[c['pixel'],c['dpi'],c['xfer'],c['brightness']]=raw[at:at+c['rgb_bytes']];at+=c['rgb_bytes']
 for pixel in range(3):
  for xfer in range(3):
   for b in (0,500,-1000):
    data=bytes([126,127,128,0,255,126]) if pixel==0 else b'abcdef' if pixel==1 else b'abcdefghijklmnopqr'
    if pixel==0:data=bytes(255 if v>=255-((b+1000)*255+1000)//2000 else 0 for v in data)
    elif b:
     off=int(b*128/1000) if pixel==1 and xfer==2 else int((b*255+500)/1000);data=bytes(max(0,min(255,v+off)) for v in data)
    images[pixel,150,xfer,b]=bytes(v for a in data for v in (a,a,a)) if pixel<=1 else data
 lut_dir=ROOT/'analysis/reimplementation/scan-contrast';lc=json.loads((lut_dir/'lut-cases.json').read_bytes());lr=(lut_dir/'original-luts.bin').read_bytes();levels={c:struct.unpack('<256I',lr[lc[c+1000]['offset']:lc[c+1000]['offset']+1024]) for c in (1000,-683)}
 vectors=bytearray();records=[]
 for pixel in range(3):
  for dpi in (150,2400,4800,9600,19200):
   for xfer in range(3):
    for contrast in (1000,-683):
     b=0;ratio=dpi//1200 if dpi>1200 else 1;source=images[pixel,dpi,xfer,b];result=model.run_bitmap(pixel,3*ratio,2*ratio,source,contrast);expected=bytes(levels[contrast][v] for v in source);assert result==expected,(pixel,dpi,xfer,contrast)
     records.append(dict(pixel=pixel,dpi=dpi,xfer=xfer,brightness=b,contrast=contrast,bytes=len(result),offset=len(vectors),sha256=hashlib.sha256(result).hexdigest()));vectors.extend(result)
 for pixel in range(3):
  for xfer in range(3):
   source=images[pixel,4800,xfer,500];result=model.run_bitmap(pixel,12,8,source,-683);assert result==bytes(levels[-683][v] for v in source);records.append(dict(pixel=pixel,dpi=4800,xfer=xfer,brightness=500,contrast=-683,bytes=len(result),offset=len(vectors),sha256=hashlib.sha256(result).hexdigest()));vectors.extend(result)
 (HERE/'original-bitmap-contrast-cases.json').write_text(json.dumps(records,indent=2)+'\n');(HERE/'original-bitmap-contrast-rgb.bin').write_bytes(vectors)
 result=dict(result='PASS-acquired-contrast-export-and-bitmap-remap-loops-with-storage-fixtures',frames=len(records),bytes=len(vectors),sha256=hashlib.sha256(vectors).hexdigest(),palette_index_bytes_unchanged=True,substitutions=model.stats,CRT_fixture=True,original_whole_ApplyScanEdits_executed=False,region_and_callbacks='full-row/no-region/no-status storage fixtures',Windows_execution=False,USB=False,driver_complete=False)
 (HERE/'original-bitmap-reference-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
