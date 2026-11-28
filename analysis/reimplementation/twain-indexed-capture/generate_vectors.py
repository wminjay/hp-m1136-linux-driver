"""Freeze original-component indexed capture/edit order, no device or OS."""
from pathlib import Path
import hashlib,importlib.util,json,struct,time
import pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def load(name,path):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def fnv(raw):
 h=14695981039346656037
 for v in raw:h=((h^v)*1099511628211)&0xffffffffffffffff
 return h
def main():
 start=time.monotonic();model=load('capture_indexed_original',HERE/'original_frame.py');constructor=model.adaptive.Adaptive();quant=model.indexed.Indexed();resizer=model.Resizer();pe=pefile.PE(str(ROOT/'extracted/support/ltkrn15u.dll'));fixed=pe.get_data(0x6fd50,1024);web=pe.get_data(0x6f558,1024);brightness=(HERE.parent/'twain-brightness/original-sdk-luts.bin').read_bytes();lc=json.loads((HERE.parent/'scan-contrast/lut-cases.json').read_bytes());luts=(HERE.parent/'scan-contrast/original-luts.bin').read_bytes();contrast={v:struct.unpack('<256I',luts[lc[v+1000]['offset']:lc[v+1000]['offset']+1024]) for v in (1000,-683)};selectors=[(1002,0),(0,0),(1005,0),*[(1004,n) for n in (0,1,2,20,256)]];cases=[];vectors=bytearray();header=[]
 configs=[]
 for i,(selector,reserve) in enumerate(selectors):
  for j,dpi in enumerate((150,2400,4800,9600,19200)):configs.append((0,selector,reserve,dpi,(0,500,-1000)[(i+j)%3],(0,1000,-683)[(i+2*j)%3]))
 for i,(selector,reserve) in enumerate(selectors):configs.append((1,selector,reserve,2400,(0,500,-1000)[i%3],(0,1000,-683)[(i//3)%3]))
 configs.extend([(1,1002,0,19200,0,0),(1,0,0,19200,500,-683)])
 converted={}
 for i,(profile,selector,reserve,dpi,b,c) in enumerate(configs):
  w,h=(17,19) if profile else (3,2);rgb=bytes((x*31+y*79+k*53)&255 for y in range(h) for x in range(w) for k in range(3)) if profile else b'abcdefghijklmnopqr';bgr=bytes(rgb[i+k] for i in range(0,len(rgb),3) for k in (2,1,0));key=profile,selector,reserve
  if key not in converted:
   if selector==1004:
    raw=constructor.build(bgr,w,h,w*3,256,reserve,0);count=struct.unpack_from('<I',raw)[0];palette=raw[4:4+count*4];has_match,dither=struct.unpack_from('<II',raw,1028);match=raw[1036:] if has_match else None
   else:count=256;palette=fixed if selector==1002 else web;dither=1;match=None
   indices=bytearray()
   if dither:
    quant.start(w,palette,match)
    for y in range(h):line,_=quant.row(bgr[y*3*w:(y+1)*3*w]);indices.extend(line)
    quant.finish()
   else:
    for k in range(w*h):blue,green,red=bgr[3*k:3*k+3];indices.append(quant.nearest(palette,red,green,blue))
   converted[key]=count,palette,bytes(indices)
  count,palette,indices=converted[key];cache=struct.pack('<HH',256,0)+b''.join(bytes([0,palette[4*k+2],palette[4*k+1],palette[4*k]]) if k<count else bytes(4) for k in range(256));before=struct.pack('<I',count)+palette+bytes(1024-len(palette))
  if b:
   table=brightness[(b+1000)*256:(b+1001)*256];assert len(table)==256;palette=bytes(table[v] if k%4!=3 else v for k,v in enumerate(palette))
  factor=dpi//1200 if dpi>1200 else 1;dw,dh=w*factor,h*factor
  if factor>1:indices=resizer.frame(indices,w,h,dw,dh,palette)
  if c:palette=bytes(contrast[c][v] if k%4!=3 else v for k,v in enumerate(palette))
  full=palette+bytes(1024-len(palette));pixels=bytes(full[4*v+k] for v in indices for k in (2,1,0));body=struct.pack('<I',count)+full+before+cache+indices+pixels;record=dict(profile=profile,selector=selector,reserved=reserve,dpi=dpi,brightness=b,contrast=c,width=dw,height=dh,count=count,input_RGB=rgb.hex(),offset=len(vectors),bytes=len(body),sha256=hashlib.sha256(body).hexdigest(),index_hash=fnv(indices),palette_hash=fnv(palette),cache_hash=fnv(cache),RGB_hash=fnv(pixels));cases.append(record);vectors.extend(body);(HERE/'capture-cases.checkpoint.json').write_text(json.dumps(cases,indent=2)+'\n');(HERE/'capture-vectors.checkpoint.bin').write_bytes(vectors)
  header.append('    {'+','.join(str(v) for v in (profile,selector,reserve,dpi,b,c,dw,dh,count))+','+','.join('UINT64_C('+str(record[k])+')' for k in ('index_hash','palette_hash','cache_hash','RGB_hash'))+'},');(HERE/'generator-progress.json').write_text(json.dumps(dict(completed=i+1,total=len(configs),case=record))+'\n');print(json.dumps(dict(completed=i+1,total=len(configs))),flush=True)
 (ROOT/'test_capture_indexed_vectors.h').write_text('/* Frozen original-component vectors; synthetic capture only. */\nstruct indexed_vector {uint32_t profile,selector,reserved,dpi;int32_t brightness,contrast;uint32_t width,height,count;uint64_t indices,palette,cache,rgb;};\nstatic const struct indexed_vector indexed_vectors[]={\n'+'\n'.join(header)+'\n};\n')
 (HERE/'capture-cases.json').write_text(json.dumps(cases,indent=2)+'\n');(HERE/'original-capture-vectors.bin').write_bytes(vectors);result=dict(result='PASS-original-component-indexed-capture-conversion-brightness-resize-contrast-vectors',configs=len(cases),transfers_per_config=3,unique_conversions=len(converted),profiles=2,bytes=len(vectors),sha256=hashlib.sha256(vectors).hexdigest(),original_constructor_and_quantizer=True,original_resizer_executed=True,acquired_brightness_and_contrast_tables=True,whole_Apply_and_ColorRes_executed=False,OS_storage_GDI_CRT_fixtures=True,cache_unused_tail_defined_zero=True,seconds=time.monotonic()-start,Windows_execution=False,physical_scan=False,driver_complete=False);(HERE/'original-reference-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
