"""Acquire exact palette constructors/matching and persistent mode1 vectors."""
from pathlib import Path
import ctypes as C,hashlib,json,random,struct,subprocess,time
import pefile
from original_indexed import Indexed,HERE,ROOT
class Pal(C.Structure):_fields_=[('count',C.c_uint32),('colors',(C.c_ubyte*4)*256)]
def raw_palette(p):return bytes(p)[4:4+4*p.count]
def pal(raw):p=Pal();p.count=len(raw)//4;C.memmove(C.addressof(p)+4,raw,len(raw));return p
def main():
 begin=time.monotonic();native=ROOT/'driver_reimplementation/native';libpath=HERE/'indexed-reference.dylib';args=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-shared','-fPIC',str(native/'scan_indexed.c'),'-o',str(libpath)];r=subprocess.run(args,capture_output=True,timeout=30)
 for name in ('stdout','stderr'):(HERE/('reference-compile.'+name)).write_bytes(getattr(r,name))
 assert not r.returncode and not r.stderr,r.stderr.decode();lib=C.CDLL(str(libpath));lib.ix_palette_fixed.argtypes=[C.c_uint16,C.c_void_p];lib.ix_palette_web.argtypes=[C.c_void_p];lib.ix_palette_nearest.argtypes=[C.c_void_p,C.c_uint32,C.c_uint32,C.c_uint32,C.c_void_p];lib.ix_dither_size.argtypes=[C.c_uint32,C.c_void_p];lib.ix_dither_init.argtypes=[C.c_uint32,C.c_void_p,C.c_void_p,C.c_uint32];lib.ix_dither_init_match.argtypes=[C.c_uint32,C.c_void_p,C.c_void_p,C.c_void_p,C.c_uint32];lib.ix_dither_row.argtypes=[C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32]
 pe=pefile.PE(str(ROOT/'extracted/support/ltkrn15u.dll'));fixed=[];constructors=[]
 for bits,offset in enumerate((0x6f958,0x6f960,0x6f970,0x6f990,0x6f9d0,0x6fa50,0x6fb50,0x6fd50),1):
  p=Pal();assert not lib.ix_palette_fixed(bits,C.byref(p));body=raw_palette(p);assert body==pe.get_data(offset,len(body));fixed.append(body);constructors.append(dict(bits=bits,bytes=len(body),sha256=hashlib.sha256(body).hexdigest()))
 p=Pal();assert not lib.ix_palette_web(C.byref(p));web=raw_palette(p);assert web==pe.get_data(0x6f558,1024)
 rng=random.Random(0x1136c01);palettes=[('fixed'+str(i+1),b) for i,b in enumerate(fixed)]+[('web',web)]
 for count in (1,2,3,7,16,31,64,129,255,256):
  body=bytes(rng.randrange(256) if c<3 else (0 if i%5 else (i%4)) for i in range(count) for c in range(4));palettes.append(('custom'+str(count),body))
 palettes += [('flagged-bw',bytes([0,0,0,64,255,255,255,64])),('all-blocked',bytes([7,9,13,1,10,20,30,2,0,0,0,3])),('bucket-seed',bytes([7,0,0,0,0,0,0,0])),('coarse-bucket',bytes([0,0,0,0,0,0,20,0])),('tie',bytes([0,0,2,0,0,1,1,0])),('white-ends',bytes([255,255,255,0,20,30,40,0,255,255,255,0]))]
 model=Indexed();matching=[];match_vectors=bytearray();idx=C.c_uint16()
 for label,body in palettes:
  p=pal(body);queries=[(0,0,0),(255,255,255),(1,0,0),(14,0,0),(127,128,129),(248,248,248)]+[tuple(rng.randrange(256) for _ in range(3)) for _ in range(94)]
  for rgb in queries:
   expected=model.nearest(body,*rgb);assert not lib.ix_palette_nearest(C.byref(p),*rgb,C.byref(idx)) and idx.value==expected,(label,rgb,idx.value,expected);matching.append(dict(palette=label,rgb=rgb,index=expected));match_vectors.extend(struct.pack('<H',expected))
 frames=[]
 for label,body in palettes:
  for w,h in ((1,9),(3,7),(17,5),(65,3)):
   pixels=bytes(rng.randrange(256) for _ in range(w*h*3));frames.append(dict(palette=label,width=w,height=h,input=pixels.hex()))
 for count in (1,3,5,9,17,33,65,129,200,255):
  bits=max(1,(count-1).bit_length());label='prefix-fixed'+str(count);body=fixed[bits-1][:4*count];palettes.append((label,body));frames.append(dict(palette=label,width=31,height=4,input=bytes(rng.randrange(256) for _ in range(31*4*3)).hex()))
 for count in (129,215,216,255):
  label='prefix-web'+str(count);palettes.append((label,web[:4*count]));frames.append(dict(palette=label,width=17,height=4,input=bytes(rng.randrange(256) for _ in range(17*4*3)).hex()))
 # Full exact cache boundaries, repeated low-width rows and a moderately wide row.
 frames += [dict(palette='web',width=4096,height=2,input=bytes((i*73+i//7)&255 for i in range(4096*2*3)).hex()),dict(palette='custom16',width=3,height=513,input=bytes((i*47+i//13)&255 for i in range(3*513*3)).hex())]
 for label,mode in [('fixed1','cold'),('fixed8','forced'),('custom16','empty-slot'),('fixed1','sparse')]:frames.append(dict(palette=label,width=17,height=5,match=mode,input=bytes(rng.randrange(256) for _ in range(17*5*3)).hex()))
 by_name=dict(palettes);vectors=bytearray();row_count=0;state_bytes=0
 for fi,c in enumerate(frames):
  w,h=c['width'],c['height'];body=by_name[c['palette']];p=pal(body);size=C.c_uint32();assert not lib.ix_dither_size(w,C.byref(size));state=(C.c_ubyte*size.value)();match=None
  if c.get('match'):
   table=[2 if c['match']=='forced' else 256 if c['match']=='empty-slot' else 0]*32768
   if c['match']=='sparse':table[0]=2
   match=struct.pack('<32768I',*table)
  cmatch=C.create_string_buffer(match) if match is not None else None
  assert not lib.ix_dither_init_match(w,C.byref(p),cmatch,state,len(state));kind=model.start(w,body,match);assert int.from_bytes(bytes(state)[12:16],'little')==kind,(c,kind,int.from_bytes(bytes(state)[12:16],'little'))
  source=bytes.fromhex(c['input']);output=(C.c_ubyte*w)();c['offset']=len(vectors);c['kind']=kind;c['rows']=[]
  for y in range(h):
   line=source[y*w*3:(y+1)*w*3];inp=C.create_string_buffer(line);expected,errors=model.row(line);assert not lib.ix_dither_row(inp,w,output,w,state,len(state));got=bytes(output);own_errors=bytes(state)[size.value-12*(w+2):];assert (got,own_errors)==(expected,errors),(fi,c['palette'],w,h,y,next((i for i,(a,b) in enumerate(zip(got,expected)) if a!=b),None),hashlib.sha256(own_errors).hexdigest(),hashlib.sha256(errors).hexdigest());c['rows'].append(dict(offset=len(vectors),bytes=w+len(errors),index_bytes=w,error_bytes=len(errors),sha256=hashlib.sha256(expected+errors).hexdigest()));vectors.extend(expected+errors);row_count+=1;state_bytes+=len(errors)
  model.finish();c['bytes']=len(vectors)-c['offset'];c['sha256']=hashlib.sha256(vectors[c['offset']:]).hexdigest()
 (HERE/'palettes.json').write_text(json.dumps([dict(name=n,colors=b.hex(),count=len(b)//4) for n,b in palettes],indent=2)+'\n');(HERE/'nearest-cases.json').write_text(json.dumps(matching,indent=2)+'\n');(HERE/'original-nearest.bin').write_bytes(match_vectors);(HERE/'frame-cases.json').write_text(json.dumps(frames,indent=2)+'\n');(HERE/'original-indexed-vectors.bin').write_bytes(vectors)
 result=dict(result='PASS-acquired-indexed-mode1-classification-cache-matching-and-all-error-arrays',constructors=constructors,matcher_cases=len(matching),matcher_bytes=len(match_vectors),matcher_sha256=hashlib.sha256(match_vectors).hexdigest(),frames=len(frames),rows=row_count,bytes=len(vectors),sha256=hashlib.sha256(vectors).hexdigest(),error_bytes=state_bytes,original_function_calls=model.counts,allocator_and_copy_clear_import_fixtures=True,original_classification_cache_seed_matcher_error_loops_executed=True,original_SDK_pixel_ColorRes_not_executed=True,original_MemoryCompare_executed=True,source_BRG_order='canonical BGR24 source bitmap Order=1',compile_argv=args,seconds=time.monotonic()-begin,Windows_execution=False,physical_scan=False,driver_complete=False)
 (HERE/'original-reference-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('constructors','compile_argv')},indent=2))
if __name__=='__main__':main()
