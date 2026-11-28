"""Differential preview fit and four-format preparation, synthetic only."""
from pathlib import Path
import ctypes as C,hashlib,json,random,struct,subprocess,time
from original_model import Shrink
from original_fit import Fit
from verify_shrink import Page,Palette
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
STEMS=('twain_preview','scan_shrink','scan_indexed_frame','scan_adaptive','scan_indexed','twain_resample','twain_color')
class Layout(C.Structure):_fields_=[(n,C.c_uint32) for n in ('width','height','stride','bytes','workspace')]
def sha(raw):return hashlib.sha256(raw).hexdigest()
def main():
 start=time.monotonic();n=ROOT/'driver_reimplementation/native';path=HERE/'preview-reference.dylib';argv=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-shared','-ffp-contract=off',*[str(n/(s+'.c')) for s in STEMS],'-o',str(path)];r=subprocess.run(argv,capture_output=True,timeout=60)
 for key in ('stdout','stderr'):(HERE/('preview-compile.'+key)).write_bytes(getattr(r,key))
 assert not r.returncode and not r.stderr,r.stderr.decode();lib=C.CDLL(str(path));lib.tp_plan.argtypes=[C.c_uint32]*4+[C.c_uint16,C.POINTER(Layout)];lib.tp_prepare.argtypes=[C.POINTER(Page),C.POINTER(Palette),C.c_uint32,C.c_uint32,C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32];lib.ss_row8.argtypes=[C.c_void_p,C.c_uint32,C.c_uint32,C.c_uint16,C.c_void_p];lib.ss_workspace.argtypes=[C.c_uint32,C.c_uint32,C.c_uint16,C.POINTER(C.c_uint32)];lib.ss_resize.argtypes=lib.tp_prepare.argtypes
 fit=Fit();original=Shrink();rng=random.Random(0x1136273f);fit_cases=[];fit_wire=bytearray();prep_cases=[];prep_wire=bytearray();overflow=[]
 dims={(sw,sh,cw,ch) for sw,sh in ((1,1),(1,65535),(65535,1),(13,17),(33,31),(1275,1754),(2550,3508),(65535,65535)) for cw,ch in ((1,1),(7,19),(256,256),(400,600),(33,31),(65535,65535))}
 dims.update(tuple(rng.randint(1,65535) for _ in range(4)) for _ in range(512))
 dims.update((sw,sh,cw,ch) for sw,sh in ((3,7),(7,13),(13,17),(29,31),(65535,65534)) for cw,ch in ((3,7),(7,13),(13,17),(29,31),(65535,65534)))
 for sw,sh,cw,ch in sorted(dims):
  for fast in (0,1):
   expected,result,calls=fit.fit(sw,sh,cw,ch,fast=fast,left=37,top=19);assert result==1 and calls[-2:]==['Copy','Size'];dw,dh,_=expected
   for pixel in range(4):
    plan=Layout();C.memset(C.byref(plan),0xa5,C.sizeof(plan));cc=lib.tp_plan(sw,sh,cw,ch,pixel,C.byref(plan));stride=((dw+31)//32)*4 if pixel==0 else dw*(3 if pixel==2 else 1);valid=bool(dw and dh and stride*dh<=64*1024*1024)
    assert cc==(0 if valid else 10),(sw,sh,cw,ch,pixel,cc,expected)
    if valid:assert (plan.width,plan.height,plan.stride,plan.bytes)==(dw,dh,stride,stride*dh)
    else:assert bytes(plan)==b'\xa5'*C.sizeof(plan)
   fit_cases.append(dict(sw=sw,sh=sh,cw=cw,ch=ch,fast=fast,dw=dw,dh=dh,offset=len(fit_wire)));fit_wire.extend(struct.pack('<2I',dw,dh))
 # Wrapper failure branches execute too. Copy failure must never call Size.
 for copy,size in ((0,1),(2,1),(1,0),(1,2)):
  dimensions,result,calls=fit.fit(13,17,41,53,copy=copy,size=size);assert result==0
  assert ('Size' in calls)==(copy==1);fit_cases.append(dict(sw=13,sh=17,cw=41,ch=53,copy=copy,size=size,result=result,calls=calls,dimensions=dimensions))
 palettes=[b''.join(bytes([i,i,i,3]) for i in range(256)),b''.join(bytes([i*17,i*11%256,i*73%256,0]) for i in range(16)),bytes([0,0,0,0,255,255,255,0]),bytes([7,13,29,0])]
 for sw,sh in ((1,1),(7,9),(13,17),(17,11)):
  for cw,ch in ((2,2),(7,19),(sw,sh),(41,53)):
   expected,_,_=fit.fit(sw,sh,cw,ch);dw,dh,_=expected
   if not dw or not dh:continue
   for pixel in (0,1,2,3):
    for palette_raw in palettes if pixel==3 else (None,):
     logical=(sw+7)//8 if pixel==0 else sw*(3 if pixel==2 else 1);raw=bytearray(rng.randrange(256) for _ in range(logical*sh))
     if pixel==3:
      for i in range(len(raw)):raw[i]%=len(palette_raw)//4
     raw=bytes(raw);palette=None
     if palette_raw:
      palette=Palette();palette.count=len(palette_raw)//4;C.memmove(C.addressof(palette)+4,palette_raw,len(palette_raw))
     if (sw,sh)==(dw,dh):
      expected=bytearray(raw)
      if pixel==0 and sw&7:
       for y in range(sh):expected[(y+1)*logical-1]&=(255<<(8-sw%8))&255
      expected=bytes(expected)
     else:expected=original.frame(raw,sw,sh,dw,dh,pixel,palette_raw,shrink=dw<=sw and dh<=sh)
     stride=((logical+3)&~3) if pixel==0 else logical+5;data=b''.join(raw[y*logical:(y+1)*logical]+b'\xe7'*(stride-logical) for y in range(sh));source=C.create_string_buffer(data);page=Page(C.addressof(source),None,len(data),sw,sh,stride,150,150,pixel);plan=Layout();assert not lib.tp_plan(sw,sh,cw,ch,pixel,C.byref(plan));out=(C.c_ubyte*(plan.bytes+32))();C.memset(out,0xa5,C.sizeof(out));work=(C.c_uint32*((plan.workspace+3)//4+8))();C.memset(work,0xe7,C.sizeof(work));before=bytes(palette) if palette else None
     assert not lib.tp_prepare(C.byref(page),C.byref(palette) if palette else None,cw,ch,out,plan.bytes,work,plan.workspace)
     out_logical=(dw+7)//8 if pixel==0 else plan.stride;actual=b''.join(bytes(out)[y*plan.stride:y*plan.stride+out_logical] for y in range(dh));assert actual==expected,('preview',sw,sh,cw,ch,pixel,actual.hex(),expected.hex());assert bytes(out)[plan.bytes:]==b'\xa5'*32 and bytes(work)[plan.workspace:]==b'\xe7'*(C.sizeof(work)-plan.workspace);assert source.raw[:len(data)]==data and (bytes(palette) if palette else None)==before
     prep_cases.append(dict(sw=sw,sh=sh,cw=cw,ch=ch,dw=dw,dh=dh,pixel=pixel,input=raw.hex(),palette=palette_raw.hex() if palette_raw else None,offset=len(prep_wire),bytes=len(expected),sha256=sha(expected)));prep_wire.extend(expected)
 # Original unsigned32 accumulation overflow is intentional, including white.
 for sw in (16449,20001,65535):
  for channels in (1,3):
   raw=b'\xff'*(sw*channels);expected=original.reduced_row(raw,sw,1,channels);source=C.create_string_buffer(raw);out=(C.c_ubyte*channels)();assert not lib.ss_row8(source,sw,1,channels,out) and bytes(out)==expected;overflow.append(dict(kind='horizontal',sw=sw,channels=channels,result=expected.hex()))
 for sh in (20001,65535):
  raw=b'\xff'*sh;expected=original.frame(raw,1,sh,1,1,1);source=C.create_string_buffer(raw);page=Page(C.addressof(source),None,len(raw),1,sh,1,150,150,1);size=C.c_uint32();assert not lib.ss_workspace(1,1,1,C.byref(size));work=(C.c_uint32*((size.value+3)//4))();out=(C.c_ubyte*1)();assert not lib.ss_resize(C.byref(page),None,1,1,out,1,work,C.sizeof(work)) and bytes(out)==expected;overflow.append(dict(kind='vertical',sh=sh,result=expected.hex()))
 for name,cases,wire in (('fit',fit_cases,fit_wire),('preview',prep_cases,prep_wire)):
  (HERE/(name+'-cases.json')).write_text(json.dumps(cases,indent=2)+'\n');(HERE/('original-'+name+'.bin')).write_bytes(wire)
 (HERE/'overflow-cases.json').write_text(json.dumps(overflow,indent=2)+'\n')
 result=dict(result='PASS-original-fit-CRT-and-preview-preparation',fit_cases=len(fit_cases),fit_bytes=len(fit_wire),fit_sha256=sha(fit_wire),preview_cases=len(prep_cases),preview_bytes=len(prep_wire),preview_sha256=sha(prep_wire),overflow_cases=len(overflow),seconds=time.monotonic()-start,original_SDK_or_OS_loaded=False,Windows_execution=False,USB_opened=False,driver_complete=False);(HERE/'preview-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
