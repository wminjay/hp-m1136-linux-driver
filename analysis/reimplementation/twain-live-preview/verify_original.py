"""Acquired conversion, brightness, threshold palette and contrast components.
This composes components in the inspected preview order; it does not execute
the entire original CImageEdits::Apply, Windows or the scanner.
"""
from pathlib import Path
import hashlib,importlib.util,itertools,json,random,struct,sys,time
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
sys.path.insert(0,str(HERE.parent/'twain-resample-color'))
conversion=module('preview_color_original',HERE.parent/'twain-resample-color/original_model.py')
brightness=module('preview_brightness_original',HERE.parent/'twain-brightness/verify_original.py')
contrast=module('preview_contrast_original',HERE.parent/'scan-contrast/verify_original.py')
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
 start=time.monotonic();rgb=conversion.Reference();sdk=brightness.Arithmetic('extracted/support/Ltimgutl15u.dll',[(0x1000ee40,0x1000ef19)]);ds=brightness.Arithmetic('extracted/catalog/English/ScanDriver/M1130.ds',[(0x100233e0,0x1002342c),(0x1003a920,0x1003a9cb)]);bw=brightness.Arithmetic('extracted/catalog/English/ScanDriver/M1130.ds',[(0x10026a30,0x10026ad0)]);contrast.mp.mp.dps=100;curve=contrast.Original()
 levels=(-1000,-37,0,683,1000);contrasts=(-1000,-683,0,683,1000);luts={b:sdk.lut(b) for b in levels};memory={b:ds.interpolate(b,-128,128,0x27f) for b in levels};tables={c:struct.unpack('<256I',curve.table(c,256)) for c in contrasts};palettes={}
 for b in levels:
  threshold=255-ds.interpolate(b,0,255,0x27f);bw.reset();m=bw.mu;m.mem_write(0x20008000,struct.pack('<6I',0x30000000,0x20020000,256,threshold,0,0));m.emu_start(0x10026a30,0x30000000,count=10000,timeout=1000000);assert not bw.outside and m.reg_read(X.UC_X86_REG_EIP)==0x30000000;palettes[b]=bytes(m.mem_read(0x20020000,1024))
 rng=random.Random(1136150);records=[];vectors=bytearray();conversions=0
 for source_pixel,(w,h) in itertools.product((1,2),((1,1),(3,2),(7,3))):
  stride=w*(3 if source_pixel==2 else 1)+2;raw=bytearray(rng.randrange(256) for _ in range(stride*h));raw[0]=0;raw[stride*(h-1)+w*(3 if source_pixel==2 else 1)-1]=255
  gray=bytearray();color=bytearray()
  for y in range(h):
   row=bytes(raw[y*stride:y*stride+w*(3 if source_pixel==2 else 1)])
   if source_pixel==2:
    color.extend(row);bgr=bytes(v for x in range(w) for v in row[3*x:3*x+3][::-1]);gray.extend(rgb.convert(bgr,w,24,0));conversions+=1
   else:gray.extend(row);color.extend(rgb.convert(row,w,0,24));conversions+=1
  for target,xfer,b,c in itertools.product(range(4),range(3),levels,contrasts):
   palette=bytearray(1024);count=0
   if target>=2:
    pt=2;out=bytes(tables[c][luts[b][v]] for v in color);out_stride=3*w
   else:
    count=256;out_stride=w;pt=3 if target==0 or c or (b and xfer!=2) else 1
    out=bytes(max(0,min(255,v+memory[b])) for v in gray) if target==1 and xfer==2 else bytes(gray)
    if target==0:palette[:]=palettes[b]
    else:
     for i in range(256):
      value=i if xfer==2 else luts[b][i]
      for channel in range(3):palette[4*i+channel]=value
    for i in range(256):
     for channel in range(3):palette[4*i+channel]=tables[c][palette[4*i+channel]]
   gold=struct.pack('<4I',pt,out_stride,len(out),count)+palette+out;records.append(dict(w=w,h=h,stride=stride,source_pixel=source_pixel,target_pixel=target,xfer=xfer,brightness=b,contrast=c,input=bytes(raw).hex(),offset=len(vectors),**pin(gold)));vectors.extend(gold)
 assert len(records)==1800
 (HERE/'cases.json').write_text(json.dumps(records,indent=2)+'\n');(HERE/'original-vectors.bin').write_bytes(vectors)
 sources=[dict(path=n,**pin((ROOT/n).read_bytes())) for n in ('extracted/catalog/English/ScanDriver/M1130.ds','extracted/support/ltkrn15u.dll','extracted/support/Ltimgutl15u.dll','extracted/support/ltimgclr15u.dll')]
 result=dict(result='PASS-acquired-components-composed-in-inspected-preview-order',cases=len(records),**pin(vectors),sources=sources,conversion_rows=conversions,SDK_brightness_tables=5,original_threshold_palettes=5,contrast_tables=5,contrast_CRT_and_storage_are_fixtures=True,zero_contrast_is_semantic_noop=True,whole_original_Apply_executed=False,Windows_execution=False,USB_opened=False,seconds=time.monotonic()-start,driver_complete=False)
 (HERE/'original-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
