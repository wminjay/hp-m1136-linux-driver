"""Execute acquired converters, mode1 dither and complete byte scan resize.
No OS PE loading or Windows/USB execution. Only fixture memory/TLS callbacks,
palette identity detection and bitmap storage/ownership are substituted.
"""
from pathlib import Path
import ctypes as C,hashlib,json,random,subprocess,time
from original_model import Reference,HERE,ROOT
class Page(C.Structure):_fields_=[('data',C.c_void_p),('lease',C.c_void_p),('bytes',C.c_uint32),('width',C.c_uint32),('height',C.c_uint32),('stride',C.c_uint32),('x_dpi',C.c_uint32),('y_dpi',C.c_uint32),('pixel_type',C.c_uint16)]
def main():
 start=time.monotonic();native=ROOT/'driver_reimplementation/native';path=HERE/'color-reference.dylib';args=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-shared','-I'+str(native),str(native/'twain_resample.c'),str(native/'twain_color.c'),'-o',str(path)]
 r=subprocess.run(args,capture_output=True,timeout=45)
 for n in ('stdout','stderr'):(HERE/('reference-compile.'+n)).write_bytes(getattr(r,n))
 assert not r.returncode,r.stderr
 lib=C.CDLL(str(path))
 for name in ('tw_color_gray_to_bgr24','tw_color_bw_to_bgr24','tw_color_bgr_to_gray8','tw_color_swap24'):getattr(lib,name).argtypes=[C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32]
 lib.tw_bw_dither_size.argtypes=[C.c_uint32,C.POINTER(C.c_uint32)];lib.tw_bw_dither_init.argtypes=[C.c_uint32,C.c_void_p,C.c_uint32];lib.tw_bw_dither_row.argtypes=[C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32]
 lib.tw_scan_enlarge.argtypes=[C.POINTER(Page),C.c_uint32,C.c_uint32,C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32];lib.tw_scan_enlarge_workspace.argtypes=[C.c_uint32,C.c_uint32,C.c_uint16,C.POINTER(C.c_uint32)];lib.tw_scan_enlarge_output.argtypes=[C.c_uint32,C.c_uint32,C.c_uint16,C.POINTER(C.c_uint32),C.POINTER(C.c_uint32)]
 original=Reference();rng=random.Random(0x1136b01);counts=dict(conversion_calls=0,conversion_bytes=0,dither_rows=0,dither_pixels=0,scan_frames=0,scan_pixels=0);convert_cases=[];dither_cases=[];image_cases=[];convert_vectors=bytearray();dither_vectors=bytearray();images=bytearray()
 for width in (*range(1,34),65,127,256):
  for mode,old,new in [('gray',0,24),('bw',1,24),('to-gray',24,0),('swap',24,24)]:
   n=(width+7)//8 if mode=='bw' else 3*width if mode in ('to-gray','swap') else width
   raw=bytes(rng.randrange(256) for _ in range(n));expected=original.convert(raw,width,old,new,0 if mode=='swap' else None,1 if mode=='swap' else None)
   function={'gray':'tw_color_gray_to_bgr24','bw':'tw_color_bw_to_bgr24','to-gray':'tw_color_bgr_to_gray8','swap':'tw_color_swap24'}[mode]
   source=C.create_string_buffer(raw);out=(C.c_ubyte*max(3*width,width))();assert not getattr(lib,function)(source,width,out,C.sizeof(out));assert bytes(out[:len(expected)])==expected,(mode,width,bytes(out).hex(),expected.hex())
   inplace=C.create_string_buffer(raw+bytes(3*width-n));assert not getattr(lib,function)(inplace,width,inplace,C.sizeof(inplace));assert inplace.raw[:len(expected)]==expected
   convert_cases.append(dict(mode=mode,width=width,input=raw.hex(),output=expected.hex()));convert_vectors.extend(expected);counts['conversion_calls']+=2;counts['conversion_bytes']+=2*len(expected)
 for width in (1,2,3,7,8,9,17,31,32,65,127):
  original.start_dither(width);n=C.c_uint32();assert not lib.tw_bw_dither_size(width,C.byref(n));state=(C.c_ubyte*n.value)();assert not lib.tw_bw_dither_init(width,state,n.value);rows=[]
  for y in range(25):
   raw=bytes([127 if y==0 else 128]*3*width) if y<2 else bytes(rng.randrange(256) for _ in range(3*width));expected=original.dither(raw,width);source=C.create_string_buffer(raw);out=(C.c_ubyte*((width+7)//8))()
   assert not lib.tw_bw_dither_row(source,width,out,len(out),state,n.value);assert bytes(out)==expected,('dither',width,y,bytes(out).hex(),expected.hex())
   rows.append(dict(input=raw.hex(),output=expected.hex()));dither_vectors.extend(expected);counts['dither_rows']+=1;counts['dither_pixels']+=width
  dither_cases.append(dict(width=width,rows=rows));original.stop_dither()
 for sw,sh in ((1,1),(1,3),(2,1),(2,2),(3,3),(4,5),(5,4),(7,3),(8,8),(11,9)):
  for fx,fy in ((1,1),(2,2),(4,4),(3,2),(2,3),(16,8)):
   for pixel in (0,1,2):
    dw,dh=sw*fx,sh*fy;bits=(1,8,24)[pixel];logical=(sw*bits+7)//8;raw=bytes(rng.randrange(256) for _ in range(logical*sh));expected=original.frame(raw,sw,sh,dw,dh,pixel)
    stride=(((sw+7)//8+3)&~3) if pixel==0 else sw*(1 if pixel==1 else 3)+2
    padded=b''.join(raw[y*logical:(y+1)*logical]+bytes([0xe7])*(stride-logical) for y in range(sh));source=C.create_string_buffer(padded);page=Page(C.addressof(source),0,len(padded),sw,sh,stride,150,150,pixel)
    size=C.c_uint32();out_stride=C.c_uint32();assert not lib.tw_scan_enlarge_output(dw,dh,pixel,C.byref(out_stride),C.byref(size));out=(C.c_ubyte*size.value)();n=C.c_uint32();assert not lib.tw_scan_enlarge_workspace(sw,dw,pixel,C.byref(n));state=(C.c_float*((n.value+3)//4))()
    assert not lib.tw_scan_enlarge(C.byref(page),dw,dh,out,len(out),state,C.sizeof(state));logical_out=(dw*bits+7)//8;got=b''.join(bytes(out[y*out_stride.value:y*out_stride.value+logical_out]) for y in range(dh))
    assert got==expected,('frame',sw,sh,dw,dh,pixel,got.hex(),expected.hex());assert source.raw[:len(padded)]==padded
    if pixel==0:
     for y in range(dh):assert not any(out[y*out_stride.value+logical_out:(y+1)*out_stride.value])
    image_cases.append(dict(sw=sw,sh=sh,dw=dw,dh=dh,pixel=pixel,input=raw.hex(),output_sha256=hashlib.sha256(expected).hexdigest(),output_bytes=len(expected)));images.extend(expected);counts['scan_frames']+=1;counts['scan_pixels']+=dw*dh
 for name,data in [('conversion-cases.json',convert_cases),('dither-cases.json',dither_cases),('scan-cases.json',image_cases)]:(HERE/name).write_text(json.dumps(data,indent=2)+'\n')
 vectors={}
 for name,data in [('conversion',convert_vectors),('dither',dither_vectors),('scan',images)]:
  (HERE/('original-'+name+'-vectors.bin')).write_bytes(data);vectors[name]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
 result=dict(result='PASS-acquired-conversion-mode1-dither-and-three-format-enlargement',counts=counts,vectors=vectors,seconds=time.monotonic()-start,compile_argv=args,source_pins={str((native/n).relative_to(ROOT)):hashlib.sha256((native/n).read_bytes()).hexdigest() for n in ('twain_core.h','twain_resample.h','twain_resample.c','twain_color.h','twain_color.c')},actual_converter_dither_code_executed=True,allocator_and_bitmap_storage_substituted=True,linear_gray_palette_detection_substituted=True,fixed_black_white_palette_supplied=True,TLS_supplied=True,Windows_execution=False,physical_scan=False,driver_complete=False)
 (HERE/'original-reference-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
