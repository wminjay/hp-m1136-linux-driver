"""Compare current shrink component with bounded original SDK instructions."""
from pathlib import Path
import ctypes as C,hashlib,json,random,subprocess,time
from original_model import Shrink
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
class Page(C.Structure):_fields_=[('data',C.c_void_p),('lease',C.c_void_p),('bytes',C.c_uint32),('width',C.c_uint32),('height',C.c_uint32),('stride',C.c_uint32),('x_dpi',C.c_uint32),('y_dpi',C.c_uint32),('pixel_type',C.c_uint16)]
class Palette(C.Structure):_fields_=[('count',C.c_uint32),('colors',(C.c_ubyte*4)*256)]
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
 start=time.monotonic();n=ROOT/'driver_reimplementation/native';path=HERE/'shrink-reference.dylib';stems=('scan_shrink','twain_color','scan_indexed');args=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-shared','-I'+str(n),*[str(n/(s+'.c')) for s in stems],'-o',str(path)];r=subprocess.run(args,capture_output=True,timeout=60)
 for k in ('stdout','stderr'):(HERE/('compile.'+k)).write_bytes(getattr(r,k))
 assert not r.returncode and not r.stderr,r.stderr.decode();lib=C.CDLL(str(path));lib.ss_row8.argtypes=[C.c_void_p,C.c_uint32,C.c_uint32,C.c_uint16,C.c_void_p];lib.ss_workspace.argtypes=[C.c_uint32,C.c_uint32,C.c_uint16,C.POINTER(C.c_uint32)];lib.ss_resize.argtypes=[C.POINTER(Page),C.POINTER(Palette),C.c_uint32,C.c_uint32,C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32]
 original=Shrink();rng=random.Random(0x113634b2);rows=[];row_bytes=bytearray();frames=[];frame_bytes=bytearray()
 for sw in (1,2,3,4,5,7,8,11,17,31,65,257):
  for dw in sorted({1,max(1,sw//2),max(1,sw-1),sw}):
   for channels in (1,3):
    raw=bytes(rng.randrange(256) for _ in range(sw*channels));source=C.create_string_buffer(raw);out=(C.c_ubyte*(dw*channels))();expected=original.reduced_row(raw,sw,dw,channels);assert not lib.ss_row8(source,sw,dw,channels,out);assert bytes(out)==expected,('row',sw,dw,channels,bytes(out).hex(),expected.hex());rows.append(dict(sw=sw,dw=dw,channels=channels,input=raw.hex(),offset=len(row_bytes),bytes=len(expected),sha256=sha(expected)));row_bytes.extend(expected)
 palettes=[b''.join(bytes([i,i,i,0]) for i in range(256)),b''.join(bytes([i*17,i*11%256,i*73%256,0]) for i in range(16)),bytes([0,0,0,0,255,255,255,0]),bytes([7,13,29,0])]
 for sw,sh in ((1,1),(1,9),(9,1),(2,3),(3,2),(7,9),(17,11),(33,31)):
  for dw,dh in sorted({(1,1),(max(1,sw//2),max(1,sh//2)),(max(1,sw-1),sh),(sw,max(1,sh-1))}):
   for pixel in (2,1,0,3):
    for palette_raw in palettes if pixel==3 else (None,):
     logical=(sw+7)//8 if pixel==0 else sw*(3 if pixel==2 else 1);raw=bytearray(rng.randrange(256) for _ in range(logical*sh))
     if pixel==3:
      for i in range(len(raw)):raw[i]%=len(palette_raw)//4
     palette=None
     if palette_raw is not None:
      palette=Palette();palette.count=len(palette_raw)//4;C.memmove(C.addressof(palette)+4,palette_raw,len(palette_raw))
     raw=bytes(raw);expected=original.frame(raw,sw,sh,dw,dh,pixel,palette_raw)
     if sw==dw and sh==dh:
      expected=raw
      if pixel==0 and sw&7:
       canonical=bytearray(raw)
       for y in range(sh):canonical[(y+1)*logical-1]&=(255<<(8-sw%8))&255
       expected=bytes(canonical)
     stride=((logical+3)&~3) if pixel==0 else logical;data=b''.join(raw[y*logical:(y+1)*logical]+b'\xe7'*(stride-logical) for y in range(sh));source=C.create_string_buffer(data);page=Page(C.addressof(source),None,len(data),sw,sh,stride,150,150,pixel);out_stride=((dw+31)//32)*4 if pixel==0 else dw*(3 if pixel==2 else 1);out=(C.c_ubyte*(out_stride*dh))();size=C.c_uint32();assert not lib.ss_workspace(sw,dw,pixel,C.byref(size));work=(C.c_uint32*((size.value+3)//4))();assert not lib.ss_resize(C.byref(page),C.byref(palette) if palette else None,dw,dh,out,len(out),work,C.sizeof(work))
     out_logical=(dw+7)//8 if pixel==0 else out_stride;actual=b''.join(bytes(out)[y*out_stride:y*out_stride+out_logical] for y in range(dh));assert actual==expected,('frame',sw,sh,dw,dh,pixel,(len(palette_raw)//4 if palette_raw else None),actual.hex(),expected.hex());frames.append(dict(sw=sw,sh=sh,dw=dw,dh=dh,pixel=pixel,input=raw.hex(),palette=palette_raw.hex() if palette_raw else None,offset=len(frame_bytes),bytes=len(expected),sha256=sha(expected)));frame_bytes.extend(expected)
 for name,items,raw in [('rows',rows,row_bytes),('frames',frames,frame_bytes)]:
  (HERE/(name+'-cases.json')).write_text(json.dumps(items,indent=2)+'\n');(HERE/('original-'+name+'.bin')).write_bytes(raw)
 result=dict(result='PASS-acquired-shrink-row-and-four-format-frame-instructions',rows=len(rows),frames=len(frames),row_bytes=len(row_bytes),row_sha256=sha(row_bytes),frame_bytes=len(frame_bytes),frame_sha256=sha(frame_bytes),seconds=time.monotonic()-start,original_SDK_or_OS_loaded=False,Windows_execution=False,USB_opened=False,driver_complete=False);(HERE/'shrink-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
