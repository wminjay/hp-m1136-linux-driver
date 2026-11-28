"""Compare independent exact/adaptive/identity palette and raw lookup outputs."""
from pathlib import Path
import ctypes as C,hashlib,json,random,struct,subprocess,time
from original_adaptive import Adaptive,HERE,ROOT
class System(C.Structure):_fields_=[('reserved',C.c_uint32),('colors',(C.c_ubyte*4)*256)]
class Result(C.Structure):_fields_=[('count',C.c_uint32),('colors',(C.c_ubyte*4)*256),('match',C.c_uint32),('dither',C.c_uint32),('table',C.c_uint32*32768)]
def profiles():
 rng=random.Random(0x1136ada);out={}
 def add(name,w,h,pixels,pad=0):
  assert len(pixels)==3*w*h;stride=3*w+pad;out[name]=dict(name=name,width=w,height=h,stride=stride,input=b''.join(pixels[y*w*3:(y+1)*w*3]+b'\xe7'*pad for y in range(h)).hex())
 add('black',1,1,bytes(3));add('exact-mix',3,2,bytes([0,0,0,255,255,255,7,0,0,0,7,0,0,0,7,4,5,6]))
 for n in (256,257):add('ramp'+str(n),n,1,bytes(v for i in range(n) for v in (i&255,(i>>8)&255,(i*71)&255)))
 add('fine-cube',64,8,bytes(v for i in range(512) for v in (i&7,(i>>3)&7,(i>>6)&7)))
 add('random',64,16,bytes(rng.randrange(256) for _ in range(64*16*3)))
 add('full-cube',512,64,bytes(v for i in range(32768) for v in ((i&31)<<3,((i>>5)&31)<<3,((i>>10)&31)<<3)))
 add('padded',17,19,bytes(rng.randrange(256) for _ in range(17*19*3)),4)
 add('constant-large',257,129,bytes([37,91,113])*(257*129))
 colors=[bytes([i*17&255,i*43&255,i*79&255]) for i in range(12)];stream=b''.join(colors[i]*(1<<i) for i in range(12));add('dominant',len(stream)//3,1,stream)
 stream=bytes([17,31,47])*32769+b''.join(bytes([i&255,i*3&255,i*7&255]) for i in range(384));add('rescale',len(stream)//3,1,stream)
 add('symmetry',12,1,bytes(v for r,g,b in [(0,0,0),(255,255,255),(255,0,0),(0,255,0),(0,0,255),(128,128,0),(128,0,128),(0,128,128),(248,248,0),(248,0,248),(0,248,248),(7,7,7)] for v in (b,g,r)))
 return out
def cases(data):
 rows=[]
 for name in data:
  for reserve,fast in ((0,0),(20,0),(0,1)):rows.append(dict(profile=name,maximum=256,reserved=reserve,fast=fast))
 for maximum in (1,2,3,7,16,31,63,64,65,127,128,129,255):
  for name in ('random','dominant'):
   for fast in (0,1):rows.append(dict(profile=name,maximum=maximum,reserved=0,fast=fast))
 for reserve in (1,2,3,127,128,171,255,256):
  for name in ('random','exact-mix'):rows.append(dict(profile=name,maximum=256,reserved=reserve,fast=0))
 for maximum,reserve in ((1,20),(16,20),(63,20),(256,1)):
  for fast in (0,1):rows.append(dict(profile='random',maximum=maximum,reserved=reserve,fast=fast))
 return rows

def main():
 begin=time.monotonic();native=ROOT/'driver_reimplementation/native';args=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-shared','-fPIC',str(native/'scan_adaptive.c'),str(native/'scan_indexed.c'),'-o',str(HERE/'adaptive-reference.dylib')];r=subprocess.run(args,capture_output=True,timeout=45)
 for n in ('stdout','stderr'):(HERE/('reference-compile.'+n)).write_bytes(getattr(r,n))
 assert not r.returncode and not r.stderr,r.stderr.decode();lib=C.CDLL(str(HERE/'adaptive-reference.dylib'));lib.qa_palette_workspace.argtypes=[C.c_void_p];lib.qa_palette_build.argtypes=[C.c_void_p,C.c_uint32,C.c_uint32,C.c_uint32,C.c_uint32,C.c_uint16,C.c_uint16,C.c_void_p,C.c_void_p,C.c_void_p,C.c_uint32]
 n=C.c_uint32();assert not lib.qa_palette_workspace(C.byref(n));work=(C.c_uint32*((n.value+3)//4))();got=Result();system=System()
 for i in range(256):
  rgb=[(i*(17+c*26)+c*39+13)&255 for c in range(3)];system.colors[i][:]=[rgb[2],rgb[1],rgb[0],0]
 data=profiles();records=cases(data);model=Adaptive();vectors=bytearray();classes={};max_seconds=0
 for i,c in enumerate(records):
  frame=data[c['profile']];pixels=bytes.fromhex(frame['input']);inp=C.create_string_buffer(pixels);system.reserved=c['reserved'];start=time.monotonic();expected=model.build(pixels,frame['width'],frame['height'],frame['stride'],c['maximum'],c['reserved'],c['fast']);elapsed=time.monotonic()-start;max_seconds=max(max_seconds,elapsed)
  cc=lib.qa_palette_build(inp,len(pixels),frame['width'],frame['height'],frame['stride'],c['maximum'],c['fast'],C.byref(system),C.byref(got),work,n.value);actual=bytes(got);assert not cc and actual==expected,(i,c,cc,next((j for j,(a,b) in enumerate(zip(actual,expected)) if a!=b),None),struct.unpack_from('<III',expected,1024),got.count,got.match,got.dither)
  assert inp.raw[:len(pixels)]==pixels;c.update(offset=len(vectors),bytes=len(expected),sha256=hashlib.sha256(expected).hexdigest(),count=got.count,has_match=got.match,dither_required=got.dither,boxes=model.boxes,original_seconds=elapsed);classes[str((got.match,got.dither))]=classes.get(str((got.match,got.dither)),0)+1;vectors.extend(expected)
  if i%12==0:print(json.dumps({'completed':i+1,'total':len(records)}),flush=True)
 (HERE/'profiles.json').write_text(json.dumps(list(data.values()),indent=2)+'\n');(HERE/'cases.json').write_text(json.dumps(records,indent=2)+'\n');(HERE/'original-adaptive-vectors.bin').write_bytes(vectors)
 result=dict(result='PASS-exact-and-RGB555-adaptive-identity-palette-and-lookup-construction',cases=len(records),profiles=len(data),bytes=len(vectors),sha256=hashlib.sha256(vectors).hexdigest(),branch_counts=classes,original_kernel_fixtures=model.stats,original_color_count_histogram_boxes_sort_mapping_executed=True,source_rows_and_allocator_TLS_GDI_fixtures=True,whole_SDK_ColorRes_not_executed=True,compile_argv=args,seconds=time.monotonic()-begin,max_case_seconds=max_seconds,Windows_execution=False,physical_scan=False,driver_complete=False);(HERE/'original-reference-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('compile_argv',)},indent=2))
if __name__=='__main__':main()
