from pathlib import Path
import ctypes as C,hashlib,json,random,struct,subprocess,time
from original_selection import Original
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
class Rect(C.Structure):_fields_=[(n,C.c_int32) for n in ('left','top','right','bottom')]
class Roi(C.Structure):_fields_=[(n,C.c_uint32) for n in ('left','top','right','bottom')]
def values(r):return [getattr(r,n) for n in ('left','top','right','bottom')]
def main():
 start=time.monotonic();native=ROOT/'driver_reimplementation/native';path=HERE/'selection-reference.dylib';r=subprocess.run(['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-shared','-ffp-contract=off',str(native/'twain_selection.c'),'-o',str(path)],capture_output=True,timeout=45)
 for n in ('stdout','stderr'):(HERE/('compile.'+n)).write_bytes(getattr(r,n))
 assert not r.returncode and not r.stderr,r.stderr.decode();lib=C.CDLL(str(path));lib.ts_map.argtypes=[C.c_int32]*5+[C.POINTER(C.c_int32)];lib.ts_to_tracker.argtypes=[C.POINTER(Rect),C.c_uint32,C.c_uint32,C.POINTER(Roi),C.POINTER(Rect)];lib.ts_from_tracker.argtypes=[C.POINTER(Rect),C.c_uint32,C.c_uint32,C.POINTER(Rect),C.POINTER(Rect),C.POINTER(Roi),C.POINTER(Roi)];lib.ts_minimum.argtypes=[C.POINTER(Rect),C.POINTER(C.c_uint32),C.POINTER(C.c_uint32)];lib.ts_adjust.argtypes=[C.POINTER(Rect),C.c_uint32,C.c_uint32,C.c_uint32,C.POINTER(Rect)]
 original=Original();rng=random.Random(0x1136233e);cases=[];wire=bytearray()
 def record(kind,inp,expected):
  raw=struct.pack('<'+'i'*len(expected),*expected);cases.append(dict(kind=kind,input=inp,offset=len(wire),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()));wire.extend(raw)
 inputs=[(100,0,50,0,1000),(2,0,-1,0,1),(2,0,1,0,1),(3,0,1,0,11690),(65535,0,32767,0,8500)]
 inputs.extend((rng.randint(1,65535),rng.randint(-127,0),rng.randint(-127,65535),rng.randint(-2000,0),rng.randint(1,11690)) for _ in range(1019))
 for a in inputs:
  expected=original.mapper(*a);out=C.c_int32();assert not lib.ts_map(*a,C.byref(out)) and out.value==expected,(a,out.value,expected);record('map',list(a),[expected])
 for width,height,w,h in ((32,21,20,13),(64,97,8500,11690),(320,440,8500,11690),(1003,769,8187,11291),(65535,65535,8500,11690)):
  bounds=[0,19,width,19+height];b=Rect(*bounds);minimum=(C.c_uint32*2)();assert not lib.ts_minimum(C.byref(b),C.cast(C.byref(minimum,0),C.POINTER(C.c_uint32)),C.cast(C.byref(minimum,4),C.POINTER(C.c_uint32)))
  for i in range(32):
   l=rng.randrange(w);t=rng.randrange(h);roi=[l,t,rng.randint(l+1,w),rng.randint(t+1,h)];expected=original.to_tracker(bounds,w,h,roi);out=Rect();assert not lib.ts_to_tracker(C.byref(b),w,h,C.byref(Roi(*roi)),C.byref(out)) and values(out)==expected['tracker'],('to',bounds,w,h,roi,values(out),expected);assert list(minimum)==expected['minimum'];record('to',dict(bounds=bounds,w=w,h=h,roi=roi),expected['tracker']+expected['minimum'])
  for i in range(32):
   l=rng.randint(1,width-3);t=rng.randint(20,19+height-3);rect=[l,t,rng.randint(l+1,width-1),rng.randint(t+1,19+height-1)];roi=[0,0,w,h];expected=original.from_tracker(bounds,w,h,roi,rect,[0]*4);out=Roi();cc=lib.ts_from_tracker(C.byref(b),w,h,C.byref(Rect(*rect)),None,None,C.byref(out));valid=expected[0]<expected[2] and expected[1]<expected[3];assert cc==(0 if valid else 10) and (not valid or values(out)==expected),('from',bounds,rect,values(out),expected,cc);record('from',dict(bounds=bounds,w=w,h=h,rect=rect,valid=valid),expected)
  clip=[1,20,width-1,19+height-1]
  for handle in range(9):
   for i in range(24):
    rect=[rng.randint(-width,2*width),rng.randint(-height,2*height),rng.randint(-width,2*width),rng.randint(-height,2*height)];expected=original.adjust(clip,list(minimum),handle,rect);out=Rect(*rect);assert not lib.ts_adjust(C.byref(Rect(*clip)),minimum[0],minimum[1],handle,C.byref(out)) and values(out)==expected,('adjust',clip,list(minimum),handle,rect,values(out),expected);record('adjust',dict(clip=clip,minimum=list(minimum),handle=handle,rect=rect),expected)
  for i in range(24):
   roi=[w//4,h//4,3*w//4,3*h//4];prior=original.to_tracker(bounds,w,h,roi)['tracker']
   if prior[0]>=prior[2] or prior[1]>=prior[3]:continue
   dx=rng.randint(-width,width);dy=rng.randint(-height,height);rect=[prior[0]+dx,prior[1]+dy,prior[2]+dx,prior[3]+dy];rect=original.adjust(clip,list(minimum),8,rect);expected=original.from_tracker(bounds,w,h,roi,rect,prior);out=Roi();cc=lib.ts_from_tracker(C.byref(b),w,h,C.byref(Rect(*rect)),C.byref(Rect(*prior)),C.byref(Roi(*roi)),C.byref(out));valid=expected[0]<expected[2] and expected[1]<expected[3];assert cc==(0 if valid else 10) and (not valid or values(out)==expected),('move',bounds,roi,prior,rect,values(out),expected,cc);record('move',dict(bounds=bounds,w=w,h=h,roi=roi,prior=prior,rect=rect,valid=valid),expected)
 (HERE/'cases.json').write_text(json.dumps(cases,indent=2)+'\n');(HERE/'original-vectors.bin').write_bytes(wire);result=dict(result='PASS-bounded-original-mapper-tracker-conversion-and-unconstrained-adjustment',cases=len(cases),groups={name:sum(c['kind']==name for c in cases) for name in ('map','to','from','adjust','move')},bytes=len(wire),sha256=hashlib.sha256(wire).hexdigest(),seconds=time.monotonic()-start,source='extracted/catalog/English/ScanDriver/M1130.ds',source_sha256='da1d5d74d3bde07df85f4fe6792520712b8414766aed06e982914663d4671253',angle=0,mirror=False,constrain_aspect=False,SDK_bitmap_and_MFC_strings_and_OS_are_fixtures=True,Windows_execution=False,USB_opened=False,driver_complete=False);(HERE/'original-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
