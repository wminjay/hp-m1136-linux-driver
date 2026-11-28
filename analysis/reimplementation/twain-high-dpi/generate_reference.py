"""Freeze acquired resize outputs for the bound fake-API image fixture.
Edits are explicit Python fixtures based on the separately validated formulas;
this does not execute original ApplyScanEdits or establish full edit fidelity.
"""
from pathlib import Path
import hashlib,json
from original_model import Reference,HERE,ROOT

def fnv(raw):
 h=14695981039346656037
 for b in raw:h=((h^b)*1099511628211)&((1<<64)-1)
 return h

def main():
 ref=Reference();cases=[];hashes=[];vectors=bytearray()
 for pixel in range(3):
  dpi_hashes=[]
  for dpi in (2400,4800,9600,19200):
   ratio=dpi//1200;w,h=3*ratio,2*ratio;xfer_hashes=[]
   for xfer in range(3):
    bright_hashes=[]
    for brightness in (0,500,-1000):
     raw=bytes([126,127,128,0,255,126]) if pixel==0 else b'abcdef' if pixel==1 else b'abcdefghijklmnopqr'
     if pixel==0:
      threshold=255-((brightness+1000)*255+1000)//2000
      raw=bytes(sum((128>>x) if raw[y*3+x]>=threshold else 0 for x in range(3)) for y in range(2))
     elif brightness:
      offset=int(brightness*128/1000) if pixel==1 and xfer==2 else int((brightness*255+500)/1000)
      raw=bytes(max(0,min(255,b+offset)) for b in raw)
     expected=ref.frame(raw,3,2,w,h,pixel)
     canonical=bytes(v for y in range(h) for x in range(w) for v in ([255 if expected[y*((w+7)//8)+x//8]&(128>>(x&7)) else 0]*3 if pixel==0 else [expected[y*w+x]]*3 if pixel==1 else expected[(y*w+x)*3:(y*w+x+1)*3]))
     digest=fnv(canonical);bright_hashes.append(digest);vectors.extend(canonical)
     cases.append(dict(pixel=pixel,dpi=dpi,physical_dpi=1200,xfer=xfer,brightness=brightness,observed_width=3,observed_height=2,width=w,height=h,input=raw.hex(),rgb_bytes=len(canonical),rgb_sha256=hashlib.sha256(canonical).hexdigest(),rgb_fnv1a64=f'{digest:016x}'))
    xfer_hashes.append(bright_hashes)
   dpi_hashes.append(xfer_hashes)
  hashes.append(dpi_hashes)
 lines=['/* Frozen acquired SDK resize outputs; regenerate only with reviewed original evidence. */','#ifndef M1136_CAPTURE_HIGH_DPI_VECTORS_H','#define M1136_CAPTURE_HIGH_DPI_VECTORS_H','static const uint64_t high_vectors[3][4][3][3]={']
 for p in hashes:
  lines.append(' {')
  for d in p:lines.append('  {'+','.join('{'+','.join('UINT64_C(0x%016x)'%v for v in x)+'}' for x in d)+'},')
  lines.append(' },')
 lines+=['};','#endif',''];(ROOT/'test_capture_high_dpi_vectors.h').write_text('\n'.join(lines))
 (HERE/'capture-cases.json').write_text(json.dumps(cases,indent=2)+'\n');(HERE/'original-capture-rgb.bin').write_bytes(vectors)
 result=dict(result='PASS-frozen-acquired-resize-vectors',cases=len(cases),bytes=len(vectors),sha256=hashlib.sha256(vectors).hexdigest(),actual_acquired_resize_code=True,edits='explicit fixture formulas; original full ApplyScanEdits not executed',Windows_execution=False,USB=False,driver_complete=False)
 (HERE/'original-reference-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
if __name__=='__main__':main()
