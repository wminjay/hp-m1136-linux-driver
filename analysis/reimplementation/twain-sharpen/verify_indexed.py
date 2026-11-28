"""Full original palette conversion/filter/dither against the independent stream.
Actual SDK math; emulated heap, TLS, single-thread locks, clip and no status.
ntdll/unicows are absent from the emulator. Not native Windows/full SDK ABI.
"""
from pathlib import Path
import ctypes as C,datetime,gc,hashlib,json,random,secrets,subprocess,time
from probe_image_process import Probe,HERE,ROOT
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
class Palette(C.Structure):_fields_=[('count',C.c_uint32),('colors',(C.c_ubyte*4)*256)]
class Page(C.Structure):_fields_=[('data',C.c_void_p),('lease',C.c_void_p),*[(n,C.c_uint32) for n in ('bytes','width','height','stride','x_dpi','y_dpi')],('pixel_type',C.c_uint16)]
def families():
    rng=random.Random(0x113633);rows=[]
    def add(name,colors):rows.append((name,b''.join(bytes(c) for c in colors),8))
    add('linear',[(i,i,i,0) for i in range(256)]);add('linear-flags',[(i,i,i,i&3) for i in range(256)]);add('inverse',[(255-i,)*3+(0,) for i in range(256)]);add('gray-permutation',[((i*73+17)&255,)*3+(0,) for i in range(256)])
    luts=(ROOT/'analysis/reimplementation/twain-brightness/original-sdk-luts.bin').read_bytes();assert pin(luts)['sha256']=='41c7e5a6e4f228088b59cb63700fd60a6767ec55359b814a93d424d336a86bbe'
    for value in (-1000,-500,500,1000):add('brightness-'+str(value),[(i,i,i,0) for i in luts[(value+1000)*256:(value+1001)*256]])
    add('gray-reserved',[((i*73+17)&255,)*3+(i&3,) for i in range(256)]);add('gray-ineligible',[((i*73+17)&255,)*3+(3,) for i in range(256)]);add('gray-16',[(i*17,)*3+(0,) for i in range(16)]);add('gray-3',[(i,)*3+(0,) for i in (0,127,255)])
    for n in (1,5,16,64,256):add('random-'+str(n),[tuple(rng.randrange(256) for _ in range(3))+(0,) for i in range(n)])
    add('random-reserved',[tuple(rng.randrange(256) for _ in range(3))+(i&3,) for i in range(64)])
    add('fixed332',[(i%4*85,((i>>2)&7)*255//7,((i>>5)&7)*255//7,0) for i in range(256)])
    add('web',[(i%6*51,(i//6)%6*51,(i//36)*51,0) if i<216 else (0,0,0,0) for i in range(256)])
    for name,values in [('bw',(0,255)),('bw-inverse',(255,0)),('bw-levels',(64,192)),('bw-constant',(128,128))]:rows.append((name,b''.join(bytes((v,v,v,0)) for v in values),1))
    rows.append(('bw-color',bytes((0,0,255,0,255,0,0,0)),1));rows.append(('bw-ineligible',bytes((0,0,0,3,255,255,255,3)),1))
    return rows
def main():
    start=time.monotonic();work=HERE/('indexed-reference-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700);native=ROOT/'driver_reimplementation/native';sources=['scan_sharpen.h','scan_sharpen.c','scan_sharpen_indexed.h','scan_sharpen_indexed.c','scan_indexed.h','scan_indexed.c','twain_core.h'];pins={str((native/n).relative_to(ROOT)):pin((native/n).read_bytes()) for n in sources};pins[str((HERE/'probe_image_process.py').relative_to(ROOT))]=pin((HERE/'probe_image_process.py').read_bytes());libpath=work/'reference.dylib';r=subprocess.run(['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-shared','-fPIC','-I'+str(native),*[str(native/(n+'.c')) for n in ('scan_sharpen','scan_sharpen_indexed','scan_indexed')],'-o',str(libpath)],capture_output=True,timeout=45)
    for n in ('stdout','stderr'):(work/('compile.'+n)).write_bytes(getattr(r,n))
    assert not r.returncode and not r.stderr,r.stderr;lib=C.CDLL(str(libpath));lib.shi_workspace.argtypes=[C.POINTER(Page),C.POINTER(Palette),C.c_int32,C.POINTER(C.c_uint32)];lib.shi_apply.argtypes=[C.POINTER(Page),C.POINTER(Palette),C.c_int32,C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32];rng=random.Random(0x11363355);cases=[];wire=bytearray();runtime_caches=set();traces={};plans=[]
    for family,palette,bits in families():
        shapes=((1,1),(3,2),(5,4)) if bits==8 else ((1,1),(1,4),(4,1),(2,2),(3,3),(9,4),(17,3))
        for w,h in shapes:
            packed=(w*bits+7)//8
            if bits==8:raw=bytes(rng.randrange(len(palette)//4) for _ in range(w*h))
            else:raw=bytes(rng.randrange(256) for _ in range(packed*h))
            for level in (-1000,-683,0,683,1000):plans.append((family,palette,bits,w,h,raw,level,1))
        for level in (-1000,683):
            w,h=3,2;raw=bytes(rng.randrange(len(palette)//4) for _ in range(w*h)) if bits==8 else bytes(rng.randrange(256) for _ in range(h));plans.append((family,palette,bits,w,h,raw,level,0))
    try:
        for index,(family,palette,bits,w,h,raw,level,order) in enumerate(plans):
            model=Probe();observed=model.frame(raw,w,h,bits,palette,level,order);gold=bytes.fromhex(observed['pixels']);p=Palette();p.count=len(palette)//4;C.memmove(p.colors,palette,len(palette));packed=(w*bits+7)//8;source=C.create_string_buffer(raw);page=Page(C.addressof(source),None,len(raw),w,h,packed,150,150,0 if bits==1 else 1 if family.startswith(('linear','gray','inverse','brightness')) else 3);need=C.c_uint32();assert not lib.shi_workspace(C.byref(page),C.byref(p),level,C.byref(need));scratch=C.create_string_buffer(b'\xa5'*(need.value+32),need.value+32);output=C.create_string_buffer(b'\xa5'*(len(raw)+32),len(raw)+32);cc=lib.shi_apply(C.byref(page),C.byref(p),level,output,len(raw),scratch,need.value);actual=output.raw[:len(raw)]
            if cc or actual!=gold:
                (work/'failure.json').write_text(json.dumps(dict(index=index,family=family,w=w,h=h,bits=bits,level=level,order=order,input=raw.hex(),palette=palette.hex(),condition=cc,actual=actual.hex(),original=gold.hex(),imports=model.trace),indent=2)+'\n');raise AssertionError((index,family,w,h,bits,level,order,cc,actual.hex(),gold.hex()))
            assert output.raw[len(raw):]==b'\xa5'*32 and scratch.raw[need.value:]==b'\xa5'*32 and source.raw[:-1]==raw and bytes(p.colors)==palette+bytes(1024-len(palette))
            cases.append(dict(family=family,bits=bits,w=w,h=h,pixel=page.pixel_type,level=level,order=order,input=raw.hex(),palette=palette.hex(),sdk_gray_class=observed['gray_class'],sdk_components=observed['actual_components'],offset=len(wire),**pin(gold)));wire.extend(gold)
            for item in observed['live_CRT_thread_caches']:runtime_caches.add(item['bytes'])
            traces[family]=sorted({t['name'] for t in model.trace});model=None
            if (index+1)%25==0:gc.collect();print(json.dumps(dict(cases=index+1,total=len(plans),seconds=round(time.monotonic()-start,2))),flush=True)
        assert all(pin((ROOT/n).read_bytes())==p for n,p in pins.items());(HERE/'indexed-cases.json').write_text(json.dumps(cases,indent=2)+'\n');(HERE/'original-indexed-vectors.bin').write_bytes(wire)
        result=dict(result='PASS-original-ImageProcess-convert-sharpen-and-dither-vs-independent-stream',cases=len(cases),families=len(families()),vectors=pin(wire),source_pins=pins,SDK_imports_by_family=traces,live_thread_cache_bytes=sorted(runtime_caches),actual_palette_conversion_executed=True,actual_dither_executed=True,heap_TLS_single_thread_locks_and_clip_are_fixtures=True,ntdll_and_unicows_absent=True,full_SDK_ABI_verified=False,Windows_execution=False,USB_opened=False,driver_wiring_complete=False,driver_complete=False,seconds=time.monotonic()-start);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','SDK_imports_by_family')},indent=2));print(str(work))
    except Exception as e:
        (work/'failure-summary.json').write_text(json.dumps(dict(result='FAIL-reference-or-independent-stream',completed=len(cases),planned=len(plans),exception=str(e)),indent=2)+'\n');raise
if __name__=='__main__':main()
