"""Compose reviewed resample vectors with acquired-flow contrast LUT fixtures.
No whole original ApplyScanEdits, Windows OS or scanner execution is claimed.
"""
from pathlib import Path
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def fnv(raw):
 h=14695981039346656037
 for v in raw:h=((h^v)*1099511628211)&((1<<64)-1)
 return h
def main():
 old=ROOT/'analysis/reimplementation/twain-high-dpi';cases=json.loads((old/'capture-cases.json').read_bytes());raw=(old/'original-capture-rgb.bin').read_bytes();images={};offset=0
 for c in cases:
  data=raw[offset:offset+c['rgb_bytes']];offset+=len(data);assert hashlib.sha256(data).hexdigest()==c['rgb_sha256'];images[c['pixel'],c['dpi'],c['xfer'],c['brightness']]=data
 assert offset==len(raw)
 lut_dir=ROOT/'analysis/reimplementation/scan-contrast';lut_cases=json.loads((lut_dir/'lut-cases.json').read_bytes());lut_raw=(lut_dir/'original-luts.bin').read_bytes();levels=[]
 for contrast in (1000,-683):
  c=lut_cases[contrast+1000];assert c['contrast']==contrast and c['entries']==256 and not c['signed'];levels.append(struct.unpack('<256I',lut_raw[c['offset']:c['offset']+1024]))
 source_data={}
 for pixel in range(3):
  for xfer in range(3):
   for brightness in (0,500,-1000):
    data=bytes([126,127,128,0,255,126]) if pixel==0 else b'abcdef' if pixel==1 else b'abcdefghijklmnopqr'
    if pixel==0:
     threshold=255-((brightness+1000)*255+1000)//2000;data=bytes(255 if v>=threshold else 0 for v in data)
    elif brightness:
     offset=int(brightness*128/1000) if pixel==1 and xfer==2 else int((brightness*255+500)/1000);data=bytes(max(0,min(255,v+offset)) for v in data)
    source_data[pixel,xfer,brightness]=data
    canonical=bytes(v for a in data for v in (a,a,a)) if pixel<=1 else data
    images[pixel,150,xfer,brightness]=canonical
 values=[];vectors=bytearray();metadata=[]
 for pixel in range(3):
  dpis=[]
  for dpi in (150,2400,4800,9600,19200):
   xf=[]
   for xfer in range(3):
    br=[]
    for brightness in (0,500,-1000):
     cs=[]
     for index,contrast in enumerate((1000,-683)):
      base=images[pixel,dpi,xfer,brightness];data=base if pixel<=1 and xfer==2 else bytes(levels[index][v] for v in base)
      cs.append(fnv(data));metadata.append(dict(pixel=pixel,dpi=dpi,xfer=xfer,brightness=brightness,contrast=contrast,bytes=len(data),offset=len(vectors),sha256=hashlib.sha256(data).hexdigest(),fnv1a64=f'{fnv(data):016x}',memory_indices_unchanged=pixel<=1 and xfer==2));vectors.extend(data)
     br.append(cs)
    xf.append(br)
   dpis.append(xf)
  values.append(dpis)
 lines=['/* Frozen post-scale contrast composition; see twain-edit-palette evidence. */','#ifndef M1136_CAPTURE_CONTRAST_VECTORS_H','#define M1136_CAPTURE_CONTRAST_VECTORS_H','static const unsigned char contrast_levels[2][256]={']
 for row in levels:lines.append(' {'+','.join(map(str,row))+'},')
 lines+=['};','static const uint64_t contrast_vectors[3][5][3][3][2]={']
 for p in values:
  lines.append(' {')
  for d in p:lines.append('  {'+','.join('{'+','.join('{'+','.join('UINT64_C(0x%016x)'%v for v in c)+'}' for c in b)+'}' for b in d)+'},')
  lines.append(' },')
 lines+=['};','#endif',''];(ROOT/'test_capture_contrast_vectors.h').write_text('\n'.join(lines));(HERE/'capture-contrast-cases.json').write_text(json.dumps(metadata,indent=2)+'\n');(HERE/'capture-contrast-vectors.bin').write_bytes(vectors)
 # A counterexample verifies the composition can distinguish the required order.
 sys.path.insert(0,str(ROOT/'analysis/reimplementation/twain-resample-color'));from original_model import Reference
 source=source_data[2,0,0];mapped=bytes(levels[1][v] for v in source);pre=Reference().frame(mapped,3,2,12,8,2);post=bytes(levels[1][v] for v in images[2,4800,0,0]);assert pre!=post
 result=dict(result='PASS-frozen-post-scale-contrast-composition',vector_cases=len(metadata),bytes=len(vectors),sha256=hashlib.sha256(vectors).hexdigest(),pre_scale_counterexample_sha256=hashlib.sha256(pre).hexdigest(),post_scale_counterexample_sha256=hashlib.sha256(post).hexdigest(),different_channel_values=sum(a!=b for a,b in zip(pre,post)),reference_CRT_fixture_inherited=True,whole_ApplyScanEdits_executed=False,Windows_execution=False,USB=False,driver_complete=False)
 (HERE/'capture-reference-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
if __name__=='__main__':main()
