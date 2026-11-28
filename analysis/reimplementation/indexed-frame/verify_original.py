"""Original full indexed resizer and composed constructor/quantizer frames."""
from pathlib import Path
import ctypes as C,hashlib,json,random,struct,subprocess,time
import pefile
from original_frame import Resizer,indexed,adaptive,HERE,ROOT
class Palette(C.Structure):_fields_=[('count',C.c_uint32),('colors',(C.c_ubyte*4)*256)]
class System(C.Structure):_fields_=[('reserved',C.c_uint32),('colors',(C.c_ubyte*4)*256)]
class Page(C.Structure):_fields_=[('data',C.c_void_p),('lease',C.c_void_p),('bytes',C.c_uint32),('width',C.c_uint32),('height',C.c_uint32),('stride',C.c_uint32),('x_dpi',C.c_uint32),('y_dpi',C.c_uint32),('pixel_type',C.c_uint16)]
def main():
 start=time.monotonic();native=ROOT/'driver_reimplementation/native';sources=('scan_indexed_frame.c','scan_adaptive.c','scan_indexed.c','twain_resample.c','twain_color.c');args=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-shared','-fPIC',*[str(native/n) for n in sources],'-o',str(HERE/'frame-reference.dylib')];r=subprocess.run(args,capture_output=True,timeout=45)
 for n in ('stdout','stderr'):(HERE/('reference-compile.'+n)).write_bytes(getattr(r,n))
 assert not r.returncode and not r.stderr,r.stderr.decode();lib=C.CDLL(str(HERE/'frame-reference.dylib'));lib.si_convert_workspace.argtypes=[C.c_uint32,C.c_void_p];lib.si_convert.argtypes=[C.c_void_p,C.c_uint32,C.c_uint32,C.c_uint32,C.c_uint32,C.c_uint32,C.c_void_p,C.c_void_p,C.c_uint32,C.c_void_p,C.c_void_p,C.c_uint32];lib.si_enlarge_workspace.argtypes=[C.c_uint32,C.c_uint32,C.c_void_p];lib.si_enlarge.argtypes=[C.c_void_p,C.c_void_p,C.c_uint32,C.c_uint32,C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32]
 pe=pefile.PE(str(ROOT/'extracted/support/ltkrn15u.dll'));fixed=pe.get_data(0x6fd50,1024);web=pe.get_data(0x6f558,1024);rng=random.Random(0x1136f8);palettes={'fixed':fixed,'web':web,'gray':bytes(v for i in range(256) for v in (i,i,i,3)),'reverse':bytes(v for i in range(256) for v in (255-i,255-i,255-i,0)),'random17':bytes(v for i in range(17) for v in (rng.randrange(256),rng.randrange(256),rng.randrange(256),0)),'flags':bytes(v for i in range(256) for v in (i*71&255,i*53&255,i*31&255,i%5 if i%5<3 else 0)),'ties':bytes([0,0,0,0,255,255,255,0,0,0,255,0,0,255,0,0,255,0,0,0,0,0,0,0,255,255,255,0]),'short-fixed':pe.get_data(0x6f960,12)}
 (HERE/'palettes.json').write_text(json.dumps([dict(name=n,count=len(p)//4,colors=p.hex()) for n,p in palettes.items()],indent=2)+'\n')
 system=System()
 for i in range(256):system.colors[i][:]=[(i*69+91)&255,(i*43+52)&255,(i*17+13)&255,0]
 quant=indexed.Indexed();constructor=adaptive.Adaptive();resizer=Resizer();cases=[];vectors=bytearray();classes={};size=C.c_uint32()
 def record(c,body):
  c.update(offset=len(vectors),bytes=len(body),sha256=hashlib.sha256(body).hexdigest());cases.append(c);vectors.extend(body);(HERE/'cases.checkpoint.json').write_text(json.dumps(cases,indent=2)+'\n');(HERE/'vectors.checkpoint.bin').write_bytes(vectors)
 profiles=[]
 for name,w,h in [('black',1,1),('small',3,2),('random-small',7,5),('padded',17,19),('fine-cube',64,8),('random',33,9)]:
  raw=bytes(3*w*h) if name=='black' else bytes(v for i in range(w*h) for v in (i&7,(i>>3)&7,(i>>6)&7)) if name=='fine-cube' else bytes(rng.randrange(256) for _ in range(3*w*h));stride=3*w+2;data=b''.join(raw[y*3*w:(y+1)*3*w]+b'\xe7\xe7' for y in range(h));profiles.append(dict(name=name,width=w,height=h,stride=stride,input=data.hex()))
  for selector,reserve in [(1002,0),(0,0),(1005,0),*[(1004,n) for n in (0,1,2,20,256)]]:
   system.reserved=reserve
   if selector==1004:
    built=constructor.build(data,w,h,stride,256,reserve,0);count=struct.unpack_from('<I',built)[0];pal=built[4:4+4*count];has_match,dither=struct.unpack_from('<II',built,1028);match=built[1036:] if has_match else None
   else:pal=fixed if selector==1002 else web;count=256;has_match=0;dither=1;match=None
   indices=bytearray();errors=b''
   if dither:
    quant.start(w,pal,match)
    for y in range(h):line,errors=quant.row(raw[y*3*w:(y+1)*3*w]);indices.extend(line)
    quant.finish()
   else:
    for i in range(w*h):b,g,r=raw[3*i:3*i+3];indices.append(quant.nearest(pal,r,g,b))
   expected=struct.pack('<I',count)+pal+bytes(1024-len(pal))+indices+errors
   assert not lib.si_convert_workspace(w,C.byref(size));work=(C.c_uint32*((size.value+3)//4))();out=(C.c_ubyte*(w*h))();got=Palette();source=C.create_string_buffer(data);before=bytes(system);assert not lib.si_convert(source,len(data),w,h,stride,selector,C.byref(system),out,len(out),C.byref(got),work,C.sizeof(work));error_offset=132108+67616 if dither else None;actual=bytes(got)+bytes(out)+(bytes(work)[error_offset:error_offset+len(errors)] if dither else b'');assert actual==expected,(name,selector,reserve,next((i for i,(a,b) in enumerate(zip(actual,expected)) if a!=b),None));assert source.raw[:len(data)]==data and bytes(system)==before
   c=dict(kind='convert',profile=name,width=w,height=h,stride=stride,input=data.hex(),selector=selector,reserved=reserve,count=count,has_match=has_match,dither=dither,output_bytes=len(indices),error_bytes=len(errors),error_offset_in_work=error_offset,workspace_bytes=size.value);record(c,expected);classes['convert-'+str((has_match,dither))]=classes.get('convert-'+str((has_match,dither)),0)+1
  print(json.dumps(dict(convert_profiles=len(profiles),cases=len(cases))),flush=True)
 (HERE/'profiles.json').write_text(json.dumps(profiles,indent=2)+'\n')
 for name,pal in palettes.items():
  count=len(pal)//4
  for sw,sh in ((1,1),(1,3),(2,2),(4,5),(7,3),(11,9)):
   for fx,fy in ((1,1),(2,2),(3,2),(16,8)):
    dw,dh=sw*fx,sh*fy;raw=bytes(rng.randrange(count) for _ in range(sw*sh));(HERE/'original-progress.json').write_text(json.dumps(dict(palette=name,sw=sw,sh=sh,dw=dw,dh=dh))+'\n');expected=resizer.frame(raw,sw,sh,dw,dh,pal);gray=name=='gray';errors=b''
    if not gray:errors=b''.join(bytes(resizer.mu.mem_read(struct.unpack('<I',resizer.mu.mem_read(resizer.last_context+o,4))[0],4*(dw+2))) for o in (0x824,0x830,0x83c))
    padded=b''.join(raw[y*sw:(y+1)*sw]+b'\xe7\xe7' for y in range(sh));source=C.create_string_buffer(padded);page=Page(C.addressof(source),None,len(padded),sw,sh,sw+2,150,150,3);p=Palette();p.count=count;C.memmove(C.addressof(p)+4,pal,len(pal));before=bytes(p);assert not lib.si_enlarge_workspace(sw,dw,C.byref(size));work=(C.c_uint32*((size.value+3)//4))();out=(C.c_ubyte*(dw*dh))();assert not lib.si_enlarge(C.byref(page),C.byref(p),dw,dh,out,len(out),work,C.sizeof(work));base=24*sw+4*((3*dw+3)&~3)+24*dw;error_offset=base+((3*sw+3)&~3)+((3*dw+3)&~3)+67616 if not gray else None;actual=bytes(out)+(bytes(work)[error_offset:error_offset+len(errors)] if not gray else b'');assert actual==expected+errors,('resize',name,sw,sh,dw,dh,next((i for i,(a,b) in enumerate(zip(actual,expected+errors)) if a!=b),None));assert source.raw[:len(padded)]==padded and bytes(p)==before
    record(dict(kind='enlarge',palette=name,sw=sw,sh=sh,dw=dw,dh=dh,stride=sw+2,input=padded.hex(),count=count,linear_gray=gray,output_bytes=len(expected),error_bytes=len(errors),error_offset_in_work=error_offset,workspace_bytes=size.value),before+expected+errors)
  print(json.dumps(dict(resize_palette=name,cases=len(cases))),flush=True)
 (HERE/'cases.json').write_text(json.dumps(cases,indent=2)+'\n');(HERE/'original-frame-vectors.bin').write_bytes(vectors)
 result=dict(result='PASS-composed-original-indexed-conversion-and-actual-full-indexed-resizer',conversion_frames=48,enlargement_frames=192,cases=len(cases),palettes=len(palettes),bytes=len(vectors),sha256=hashlib.sha256(vectors).hexdigest(),branches=classes,original_resizer_events=resizer.events,original_quantizer_calls=quant.counts,resizer_quantizer_calls=resizer.counts,constructor_fixtures=constructor.stats,actual_index8_BRG_conversion_and_gray_classification=True,full_resizer_body_executed=True,final_three_error_arrays_compared=True,composed_constructor_and_quantizer=True,whole_SDK_ColorRes_executed=False,allocator_TLS_GDI_palette_row_fixtures=True,seconds=time.monotonic()-start,compile_argv=args,Windows_execution=False,physical_scan=False,driver_complete=False);(HERE/'original-reference-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('compile_argv','constructor_fixtures')},indent=2))
if __name__=='__main__':main()
