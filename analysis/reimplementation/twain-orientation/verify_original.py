"""Original selection/constraint and SDK orientation outputs vs current C."""
from pathlib import Path
import ctypes as C,hashlib,json,random,struct,subprocess,time
from original_selection import Original as Selection
from original_pixels import Original as Pixels
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
class Rect(C.Structure):_fields_=[(n,C.c_int32) for n in ('left','top','right','bottom')]
class Roi(C.Structure):_fields_=[(n,C.c_uint32) for n in ('left','top','right','bottom')]
class Layout(C.Structure):_fields_=[(n,C.c_uint32) for n in ('width','height','stride','bytes')]
class Page(C.Structure):_fields_=[('data',C.c_void_p),('lease',C.c_void_p)]+[(n,C.c_uint32) for n in ('bytes','width','height','stride','x_dpi','y_dpi')]+[('pixel_type',C.c_uint16)]
def vals(r):return list(struct.unpack('<4i',bytes(r)))
def main():
 start=time.monotonic();native=ROOT/'driver_reimplementation/native';path=HERE/'orientation-reference.dylib';r=subprocess.run(['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-shared','-ffp-contract=off',str(native/'twain_selection.c'),str(native/'scan_orientation.c'),'-o',str(path)],capture_output=True,timeout=45)
 for n in ('stdout','stderr'):(HERE/('compile.'+n)).write_bytes(getattr(r,n))
 assert not r.returncode and not r.stderr,r.stderr.decode();lib=C.CDLL(str(path));lib.ts_to_oriented.argtypes=[C.POINTER(Rect),C.c_uint32,C.c_uint32,C.POINTER(Roi),C.c_uint16,C.POINTER(Rect)];lib.ts_from_oriented.argtypes=[C.POINTER(Rect),C.c_uint32,C.c_uint32,C.POINTER(Rect),C.POINTER(Rect),C.POINTER(Roi),C.c_uint16,C.POINTER(Roi)];lib.ts_adjust_constrained.argtypes=[C.POINTER(Rect),C.c_uint32,C.c_uint32,C.c_uint32,C.c_uint32,C.c_uint32,C.POINTER(Rect)];lib.so_plan.argtypes=[C.c_uint32,C.c_uint32,C.c_uint16,C.c_uint16,C.POINTER(Layout)];lib.so_apply.argtypes=[C.POINTER(Page),C.c_uint16,C.c_void_p,C.c_uint32]
 rng=random.Random(0x113690);selection=Selection();pixels=Pixels();cases=[];wire=bytearray()
 def record(kind,a,out):
  if not isinstance(out,bytes):out=struct.pack('<'+'i'*len(out),*out)
  cases.append(dict(kind=kind,input=a,offset=len(wire),bytes=len(out),sha256=hashlib.sha256(out).hexdigest()));wire.extend(out)
 for pixel in range(4):
  for w,h in ((1,1),(2,3),(3,2),(7,9),(8,8),(9,7),(15,17),(17,19),(31,33),(33,31)):
   line=(w+7)//8 if pixel==0 else w*(3 if pixel==2 else 1);source=bytes(rng.randrange(256) for _ in range(line*h));stride=line+5;raw=b''.join(source[y*line:(y+1)*line]+b'\xe7'*5 for y in range(h));buf=C.create_string_buffer(raw);page=Page(C.addressof(buf),None,len(raw),w,h,stride,150,150,pixel)
   for flag in range(8):
    gold=pixels.frame(source,w,h,pixel,flag);plan=Layout();assert not lib.so_plan(w,h,pixel,flag,C.byref(plan));out=C.create_string_buffer(plan.bytes);assert not lib.so_apply(C.byref(page),flag,out,plan.bytes);n=(plan.width+7)//8 if pixel==0 else plan.width*(3 if pixel==2 else 1);actual=b''.join(out.raw[y*plan.stride:y*plan.stride+n] for y in range(plan.height));assert actual==gold,('pixel',pixel,w,h,flag,actual.hex(),gold.hex());assert buf.raw[:len(raw)]==raw
    record('pixels',dict(pixel=pixel,w=w,h=h,flag=flag,source=source.hex()),gold)
 for sw,sh,w,h in ((32,21,20,13),(64,97,8500,11690),(320,440,8500,11690),(1003,769,8187,11291),(65535,65535,8500,11690)):
  bounds=[0,19,sw,19+sh];clip=[1,20,sw-1,18+sh];minimum=[int(sw/8.5+0.5),int(sh/11.69+0.5)]
  for flag in range(8):
   selection.orientation=flag
   for i in range(24):
    left=rng.randrange(w);top=rng.randrange(h);roi=[left,top,rng.randint(left+1,w),rng.randint(top+1,h)];gold=selection.to_tracker(bounds,w,h,roi)['tracker'];out=Rect();assert not lib.ts_to_oriented(C.byref(Rect(*bounds)),w,h,C.byref(Roi(*roi)),flag,C.byref(out)) and vals(out)==gold,('to',bounds,w,h,flag,roi,vals(out),gold);record('to',dict(bounds=bounds,w=w,h=h,flag=flag,roi=roi),gold)
   for i in range(24):
    left=rng.randint(1,sw-3);top=rng.randint(20,19+sh-3);rect=[left,top,rng.randint(left+1,sw-1),rng.randint(top+1,18+sh)];roi=[0,0,w,h];gold=selection.from_tracker(bounds,w,h,roi,rect,[0]*4);out=Roi();cc=lib.ts_from_oriented(C.byref(Rect(*bounds)),w,h,C.byref(Rect(*rect)),None,None,flag,C.byref(out));valid=gold[0]<gold[2] and gold[1]<gold[3];assert cc==(0 if valid else 10) and (not valid or vals(out)==gold),('from',bounds,w,h,flag,rect,vals(out),gold,cc);record('from',dict(bounds=bounds,w=w,h=h,flag=flag,rect=rect,valid=valid),gold)
   for i in range(16):
    roi=[w//4,h//4,3*w//4,3*h//4];prior=selection.to_tracker(bounds,w,h,roi)['tracker']
    if prior[0]>=prior[2] or prior[1]>=prior[3]:continue
    dx=rng.randint(-sw,sw);dy=rng.randint(-sh,sh);rect=selection.adjust(clip,minimum,8,[prior[0]+dx,prior[1]+dy,prior[2]+dx,prior[3]+dy]);gold=selection.from_tracker(bounds,w,h,roi,rect,prior);out=Roi();cc=lib.ts_from_oriented(C.byref(Rect(*bounds)),w,h,C.byref(Rect(*rect)),C.byref(Rect(*prior)),C.byref(Roi(*roi)),flag,C.byref(out));valid=gold[0]<gold[2] and gold[1]<gold[3];assert cc==(0 if valid else 10) and (not valid or vals(out)==gold),('move',bounds,w,h,flag,roi,prior,rect,vals(out),gold,cc);record('move',dict(bounds=bounds,w=w,h=h,flag=flag,roi=roi,prior=prior,rect=rect,valid=valid),gold)
  for rw,rh in ((1,1),(3,2),(2,3),(8,1),(1,8),(31,17),(17,31),(39,38)):
   for handle in range(8):
    for i in range(16):
     rect=[sw//4,19+sh//4,3*sw//4,19+3*sh//4];dx=rng.randint(-sw,sw);dy=rng.randint(-sh,sh)
     if handle in (0,3,7):rect[0]+=dx
     if handle in (1,2,5):rect[2]+=dx
     if handle in (0,1,4):rect[1]+=dy
     if handle in (2,3,6):rect[3]+=dy
     gold=selection.constrained(clip,minimum,handle,rect,rw/rh);out=Rect(*rect);cc=lib.ts_adjust_constrained(C.byref(Rect(*clip)),*minimum,handle,rw,rh,C.byref(out));assert not cc and vals(out)==gold,('ratio',clip,minimum,handle,rw,rh,rect,vals(out),gold,cc);record('ratio',dict(clip=clip,minimum=minimum,handle=handle,rw=rw,rh=rh,rect=rect),gold)
 (HERE/'cases.json').write_text(json.dumps(cases,indent=2)+'\n');(HERE/'original-vectors.bin').write_bytes(wire);result=dict(result='PASS-original-selection-orientations-constraints-and-SDK-logical-pixels',groups={k:sum(c['kind']==k for c in cases) for k in ('pixels','to','from','move','ratio')},cases=len(cases),bytes=len(wire),sha256=hashlib.sha256(wire).hexdigest(),seconds=time.monotonic()-start,Windows_execution=False,USB_opened=False,source_pixels='extracted/support/ltkrn15u.dll',source_selection='extracted/catalog/English/ScanDriver/M1130.ds',SDK_CRT_storage_MFC_access_and_OS_are_fixtures=True,pixel_padding_is_independently_defined_zero=True,driver_complete=False);(HERE/'original-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
