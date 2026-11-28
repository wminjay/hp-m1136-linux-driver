"""Freeze independent decoded palette codecs, including wide row boundaries."""
from pathlib import Path
import ctypes as C,hashlib,io,json,subprocess,sys
from PIL import Image
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from test_twain_palette import Page,Palette
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
 native=ROOT/'driver_reimplementation/native';out=HERE/'palette-codecs.dylib';args=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-shared',str(native/'twain_dib.c'),str(native/'twain_bmp.c'),'-o',str(out)];r=subprocess.run(args,capture_output=True,timeout=30)
 for n in ('stdout','stderr'):(HERE/('palette-compile.'+n)).write_bytes(getattr(r,n))
 assert not r.returncode,r.stderr
 lib=C.CDLL(str(out));lib.tw_dib_palette_size.argtypes=[C.c_void_p]*3;lib.tw_dib_palette_encode.argtypes=[C.c_void_p,C.c_void_p,C.c_void_p,C.c_uint32];callback=C.CFUNCTYPE(C.c_uint16,C.c_void_p,C.c_void_p,C.c_uint32);lib.tw_bmp_palette_encode.argtypes=[C.c_void_p,C.c_void_p,C.c_void_p,C.c_uint32,C.c_void_p,callback]
 cases=[];vectors=bytearray();pictures=HERE/'decoded-images';pictures.mkdir(mode=0o700)
 for pixel in (0,1):
  for w,h in ((1,1),(3,2),(9,7),(17,3),(65535 if pixel==0 else 16384,1)):
   stride=(((w+7)//8+3)&~3) if pixel==0 else (w if w==16384 else w+3);data=bytearray([0xe7]*(stride*h));indices=[]
   for y in range(h):
    if pixel==0:
     for x in range((w+7)//8):data[y*stride+x]=0
    for x in range(w):
     index=(x*7+y*11)&1 if pixel==0 else (x*17+y*79)&255;indices.append(index)
     if pixel==0:data[y*stride+x//8]|=index<<(7-x%8)
     else:data[y*stride+x]=index
   source=C.create_string_buffer(bytes(data));page=Page(C.addressof(source),0,len(data),w,h,stride,150,150,pixel)
   for mode in ('dark','light','colored'):
    palette=Palette();palette.count=2 if pixel==0 else 256
    for i in range(palette.count):
     level=255*i if pixel==0 else i;rgb=(32+level*132//255,)*3 if mode=='dark' else (128+level*127//255,)*3 if mode=='light' else (level,255-level,(level*3)&255)
     for c in range(3):palette.colors[i][c]=rgb[c]
     palette.colors[i][3]=(i*11+7)&255
    wanted=bytes(palette.colors[index][c] for index in indices for c in (2,1,0));size=C.c_uint32();assert not lib.tw_dib_palette_size(C.byref(page),C.byref(palette),C.byref(size));dib=(C.c_ubyte*size.value)();assert not lib.tw_dib_palette_encode(C.byref(page),C.byref(palette),dib,len(dib));dib=bytes(dib);chunks=[]
    @callback
    def write(_,p,n):chunks.append(C.string_at(p,n));return 0
    scratch=(C.c_ubyte*((w*3+3)&~3))();assert not lib.tw_bmp_palette_encode(C.byref(page),C.byref(palette),scratch,len(scratch),None,write);bmp=b''.join(chunks)
    record=dict(pixel=pixel,width=w,height=h,stride=stride,mode=mode,input=bytes(data).hex(),palette=bytes(palette).hex(),rgb=pin(wanted))
    for fmt,raw in [('dib',dib),('bmp',bmp)]:
     decoded=Image.open(io.BytesIO(raw)).convert('RGB');assert decoded.size==(w,h) and decoded.tobytes()==wanted
     if w<1000:(pictures/(f'{pixel}-{w}-{h}-{mode}-{fmt}.bmp')).write_bytes(raw if fmt=='bmp' else b'BM'+(14+len(raw)).to_bytes(4,'little')+bytes(4)+(14+40+palette.count*4).to_bytes(4,'little')+raw)
     record[fmt]=dict(**pin(raw),offset=len(vectors));vectors.extend(raw)
    assert source.raw[:len(data)]==bytes(data);cases.append(record)
 (HERE/'palette-codec-cases.json').write_text(json.dumps(cases,indent=2)+'\n');(HERE/'host-palette-vectors.bin').write_bytes(vectors)
 result=dict(result='PASS-independent-decoded-palette-codecs',cases=len(cases),decoded_images=2*len(cases),stored_images=48,wide_BW_width=65535,wide_Gray_width=16384,**pin(vectors),Windows_execution=False,USB=False,driver_complete=False);(HERE/'palette-codec-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
if __name__=='__main__':main()
