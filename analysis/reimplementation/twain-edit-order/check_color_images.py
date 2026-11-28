"""Compare bound transfer/UI images with acquired component and resize code.
Full Apply and OS calls are not executed. Memory gray indices and the public
indexed cache are checked separately from native/file display palettes.
"""
from pathlib import Path
import datetime,hashlib,io,json,runpy,secrets,struct,subprocess,sys,time
from PIL import Image
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(HERE))
from verify_colors import old,module,pin
frame=module('color_frame_reference',HERE.parent/'indexed-frame/original_frame.py')
orientation=module('color_orientation_reference',HERE.parent/'twain-orientation/original_pixels.py')
preview=module('color_preview_reference',HERE.parent/'scan-shrink-preview/original_model.py')
def dib(raw):
    count=struct.unpack_from('<I',raw,32)[0];return Image.open(io.BytesIO(b'BM'+struct.pack('<IHHI',14+len(raw),0,0,54+count*4)+raw)).convert('RGB')
def main():
    start=time.monotonic();stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3);work=HERE/('color-images-'+stamp);work.mkdir(mode=0o700);test=runpy.run_path(str(ROOT/'test_capture_win32.py'));native=ROOT/'driver_reimplementation/native';binary=work/'bound'
    from tools.build_capture_win32 import SOURCES
    pins={str(p.relative_to(ROOT)):pin(p.read_bytes()) for p in [*[native/n for n in SOURCES],ROOT/'test_capture_win32.c',ROOT/'test_capture_high_dpi_vectors.h',ROOT/'test_capture_contrast_vectors.h',ROOT/'test_capture_indexed_vectors.h']}
    (work/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n')
    r=subprocess.run(['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-DSW_TEST_API','-I'+str(native),*[str(native/(n+'.c')) for n in test['STEMS']],str(ROOT/'test_capture_win32.c'),'-o',str(binary)],capture_output=True,timeout=60)
    for name in ('stdout','stderr'):(work/('compile.'+name)).write_bytes(getattr(r,name))
    assert not r.returncode and not r.stderr,r.stderr
    def run(case,mode):
        r=subprocess.run([str(binary),case,mode],capture_output=True,timeout=30)
        for name in ('stdout','stderr'):(work/(case+'.'+name)).write_bytes(getattr(r,name))
        assert not r.returncode and not r.stderr,(case,r.returncode,r.stderr);return r.stdout
    resize=frame.Resizer();quant=frame.indexed.Indexed();adaptive=frame.adaptive.Adaptive();rgb_resize=old.conversion.Reference();turn=orientation.Original();small=preview.Shrink();old.contrast.mp.mp.dps=100;curve=old.contrast.Original()
    ds=old.brightness.Arithmetic('extracted/catalog/English/ScanDriver/M1130.ds',[(0x100233e0,0x1002342c),(0x1003a920,0x1003a9cb)]);sdk=old.brightness.Arithmetic('extracted/support/Ltimgutl15u.dll',[(0x1000ee40,0x1000ef19)]);luts={n:sdk.lut(n) for n in (0,-37,683,-500)};tables={n:struct.unpack('<256I',curve.table(n,256)) for n in (0,683)};offset=ds.interpolate(-37,-128,128,0x27f);records=[];cache={}
    def args(variant):return (variant!=1,-37 if variant==2 else 0,683 if variant==2 else 0,(0,0,0) if variant==0 else (683,-37,-500))
    def initial(pixel,variant,is_preview,xfer):
        inv,b,c,channels=args(variant);source=b'\x7e\x7f\x80\0\xff\x7e' if pixel==0 else b'abcdef' if pixel==1 else b'abcdefghijklmnopqr';palette=None;cached=None
        if pixel>=2:
            source=bytes(luts[channels[i%3]][255-v if inv else v] for i,v in enumerate(source))
            if pixel==3 and not is_preview:
                bgr=bytes(v for i in range(6) for v in source[3*i:3*i+3][::-1]);built=adaptive.build(bgr,3,2,9,256,0,0);count=struct.unpack_from('<I',built)[0];palette=built[4:4+4*count];match,dither=struct.unpack_from('<II',built,1028);indices=bytearray()
                if dither:
                    quant.start(3,palette,built[1036:] if match else None)
                    for y in range(2):row,_=quant.row(bgr[9*y:9*y+9]);indices.extend(row)
                    quant.finish()
                else:
                    for i in range(6):blue,green,red=bgr[3*i:3*i+3];indices.append(quant.nearest(palette,red,green,blue))
                cached=palette;source=bytes(indices);palette=bytes(luts[b][v] if i%4<3 else v for i,v in enumerate(palette));pt=3
            else:source=bytes(luts[b][v] for v in source);pt=2
        elif pixel==1:
            source=bytes(max(0,min(255,v+(offset if b else 0))) for v in source) if xfer==2 else source
            palette=bytes(v for i in range(256) for v in ((255-i if inv else i) if xfer==2 else luts[b][255-i if inv else i],)*3+(0,));pt=3 if inv or c or (b and xfer!=2) else 1
        elif is_preview:
            t=255-ds.interpolate(b,0,255,0x27f);palette=bytes(v for i in range(256) for v in ((255 if ((i>=t)!=inv) else 0),)*3+(0,));pt=3
        else:
            t=255-ds.interpolate(b,0,255,0x27f);gray=bytes(255-v if inv else v for v in source);source=bytes(sum((128>>x) if gray[3*y+x]>=t else 0 for x in range(3)) for y in range(2));pt=0
        return source,palette,cached,pt,c
    def final(pixel,xfer,high,variant):
        key=pixel,xfer,high,variant
        if key in cache:return cache[key]
        data,pal,cached,pt,c=initial(pixel,variant,False,xfer);w,h=(48,32) if high else (3,2)
        if high:data=resize.frame(data,3,2,w,h,pal) if pt==3 else rgb_resize.frame(data,3,2,w,h,pt)
        if pal is not None:pal=bytes(tables[c][v] if i%4<3 else v for i,v in enumerate(pal))
        elif c and pt==2:data=bytes(tables[c][v] for v in data)
        cache[key]=data,pal,cached,pt,w,h;return cache[key]
    def image(data,w,h,pt,pal):
        im=Image.frombytes('1' if pt==0 else 'RGB' if pt==2 else 'P' if pt==3 else 'L',(w,h),data)
        if pt==3:im.putpalette(bytes(v for i in range(len(pal)//4) for v in pal[4*i:4*i+3][::-1]))
        return im.convert('RGB')
    for case in test['COLOR_CASES']:
        _,pixel,flag,xfer,high,variant=case.split('-');pixel,flag,xfer,high,variant=map(int,(pixel,flag,xfer,high,variant));raw=run(case,'--dump-orientation');_,w,h,p,f,x,stride,n=struct.unpack_from('<8I',raw);assert (p,f,x)==(pixel,flag,xfer);visible,payload=raw[32:800],raw[800:];assert len(payload)==n
        data,pal,cached,pt,sw,sh=final(pixel,xfer,high,variant);data=turn.frame(data,sw,sh,pt,flag);assert (w,h)==((sh,sw) if flag&1 else (sw,sh))
        if xfer==2:
            logical=(w+7)//8 if pixel==0 else w*(3 if pixel==2 else 1);actual=b''.join(payload[y*stride:y*stride+logical] for y in range(h));assert actual==data,(case,'indices/components')
            if pixel==3:
                rgb=bytes(v for i in range(len(cached)//4) for v in cached[4*i:4*i+3][::-1]);assert visible[:len(rgb)]==rgb
            gold=image(data,w,h,pixel,None) if pixel!=3 else image(data,w,h,3,cached)
        else:
            actual=dib(payload) if xfer==0 else Image.open(io.BytesIO(payload)).convert('RGB');gold=image(data,w,h,pt,pal);assert actual.size==gold.size and actual.tobytes()==gold.tobytes(),(case,pin(actual.tobytes()),pin(gold.tobytes()))
        gold.save(work/(case+'.png'));records.append(dict(case=case,transfer=pin(raw),RGB=pin(gold.tobytes())))
    for case in test['COLOR_UI_IMAGES']:
        _,_,flag,variant,name=case.split('-');flag,variant=int(flag),int(variant);pixel=('bw','gray','rgb','indexed').index(name);data,pal,cached,pt,c=initial(pixel,variant,True,2)
        if pal is None:data=bytes(tables[c][v] for v in data)
        else:pal=bytes(tables[c][v] if i%4<3 else v for i,v in enumerate(pal))
        data=turn.frame(data,3,2,pt,flag);sw,sh=(2,3) if flag&1 else (3,2);dw,dh=(16,24) if flag&1 else (32,21);data=small.frame(data,sw,sh,dw,dh,pt,pal if pt==3 else None,shrink=False);gold=image(data,dw,dh,pt,pal);raw=run(case,'--dump-ui');actual=dib(raw);assert actual.size==gold.size and actual.tobytes()==gold.tobytes(),(case,pin(actual.tobytes()),pin(gold.tobytes()));actual.save(work/(case+'.png'));records.append(dict(case=case,DIB=pin(raw),RGB=pin(gold.tobytes())))
    assert all(pin((ROOT/n).read_bytes())==item for n,item in pins.items())
    result=dict(result='PASS-bound-color-transfers-and-previews-vs-acquired-components',source_pins=pins,binary=pin(binary.read_bytes()),final_cases=len(test['COLOR_CASES']),preview_cases=len(test['COLOR_UI_IMAGES']),records=records,whole_original_Apply_executed=False,Windows_execution=False,USB_opened=False,stage_complete=False,driver_complete=False,seconds=time.monotonic()-start)
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','records')},indent=2));print(str(work))
if __name__=='__main__':main()
