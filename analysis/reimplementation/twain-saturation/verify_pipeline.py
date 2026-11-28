"""Bound capture/UI bytes against acquired saturation, curve and resize code.
Row/bitmap storage, CRT and OS/GUI are fixtures. No whole original Apply,
native Windows, real GDI or physical scan is executed.
"""
from pathlib import Path
import datetime,hashlib,importlib.util,io,json,runpy,secrets,struct,subprocess,sys,time
from PIL import Image
from verify_original import Original,pin
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
frame=module('sat_reference_frame',HERE.parent/'indexed-frame/original_frame.py');turner=module('sat_reference_turn',HERE.parent/'twain-orientation/original_pixels.py');preview=module('sat_reference_preview',HERE.parent/'scan-shrink-preview/original_model.py')
def header(w,h,bits,n,pixels,dpi):
    ppm=(dpi*10000+127)//254;return struct.pack('<IiiHHIIiiII',40,w,h,1,bits,0,len(pixels),ppm,ppm,n,0)
def bitmap(data,w,h,pixel,palette,dpi,file=False):
    if file:
        if pixel==0:data=bytes((data[y*((w+7)//8)+x//8]>>(7-x%8))&1 for y in range(h) for x in range(w))
        data=bytes(v for index in data for v in palette[4*index:4*index+3]) if pixel!=2 else bytes(v for i in range(w*h) for v in data[3*i:3*i+3][::-1]);pixel=2;palette=None
    logical=(w+7)//8 if pixel==0 else w*(3 if pixel==2 else 1);stride=(logical+3)&~3
    if pixel==2 and not file:data=bytes(v for i in range(w*h) for v in data[3*i:3*i+3][::-1])
    rows=b''.join(data[y*logical:(y+1)*logical]+bytes(stride-logical) for y in range(h-1,-1,-1));count=0 if pixel==2 else len(palette)//4;out=header(w,h,24 if pixel==2 else 1 if pixel==0 else 8,count,rows,dpi)+(palette or b'')+rows
    return (b'BM'+struct.pack('<IHHI',len(out)+14,0,0,54)+out if file else out),stride
def main():
    start=time.monotonic();sys.path.insert(0,str(ROOT));from tools.build_capture_win32 import SOURCES
    test=runpy.run_path(str(ROOT/'test_capture_win32.py'));work=HERE/('pipeline-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700);native=ROOT/'driver_reimplementation/native';names=['driver_reimplementation/native/'+n for n in SOURCES]+['test_capture_win32.c','test_capture_high_dpi_vectors.h','test_capture_contrast_vectors.h','test_capture_indexed_vectors.h'];pins={n:pin((ROOT/n).read_bytes()) for n in names};(work/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n');binary=work/'bound'
    r=subprocess.run(['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-DSW_TEST_API','-I'+str(native),*[str(native/(n+'.c')) for n in test['STEMS']],str(ROOT/'test_capture_win32.c'),'-o',str(binary)],capture_output=True,timeout=60)
    for name in ('stdout','stderr'):(work/('compile.'+name)).write_bytes(getattr(r,name))
    assert not r.returncode and not r.stderr,r.stderr
    sat=Original();resize=frame.Resizer();quant=frame.indexed.Indexed();adaptive=frame.adaptive.Adaptive();rgbresize=frame.indexed.base.Reference();turn=turner.Original();small=preview.Shrink();old=ROOT/'analysis/reimplementation/scan-contrast';cases=json.loads((old/'lut-cases.json').read_bytes());raw=(old/'original-luts.bin').read_bytes();curves={}
    for c in (-683,1000):row=cases[c+1000];curves[c]=bytes(struct.unpack('<256I',raw[row['offset']:row['offset']+1024]))
    source_rgb=bytes([255,0,0,0,255,0,0,0,255,73,17,201,250,255,7,127,128,129]);records=[];wire=bytearray();cache={};display_cache=bytes(v for i in range(256) for v in (i,)*3)
    def operations(data,pal,order):
        value=683 if order<2 else -1000;c=1000 if order==3 else -683;ops=[(10,value),(4,c)] if order&1 else [(4,c),(10,value)]
        for kind,value in ops:
            if kind==4:
                table=curves[value]
                if pal is None:data=bytes(table[v] for v in data)
                else:pal=bytes(table[v] if i%4<3 else v for i,v in enumerate(pal))
            elif pal is None:data=sat.apply(data,value,'rgb')
            else:pal=sat.apply(pal,value,'palette')
        return data,pal
    def final(pixel,high,order):
        key=pixel,high,order
        if key in cache:return cache[key]
        factor=16 if high else 1;w,h=3*factor,2*factor;pal=None;visible=display_cache
        if pixel==0:data=bytes([0x60,0x40]);pal=bytes([0,0,0,0,255,255,255,0])
        elif pixel==1:data=bytes([0,126,128,255,129,254]);pal=bytes(v for i in range(256) for v in (i,i,i,0))
        elif pixel==2:data=source_rgb
        else:
            bgr=bytes(v for i in range(6) for v in source_rgb[3*i:3*i+3][::-1]);built=adaptive.build(bgr,3,2,9,256,0,0);count=struct.unpack_from('<I',built)[0];pal=built[4:4+4*count];match,dither=struct.unpack_from('<II',built,1028);data=bytearray()
            if dither:
                quant.start(3,pal,built[1036:] if match else None)
                for y in range(2):row,_=quant.row(bgr[y*9:y*9+9]);data.extend(row)
                quant.finish()
            else:
                for i in range(6):b,g,r=bgr[3*i:3*i+3];data.append(quant.nearest(pal,r,g,b))
            data=bytes(data);visible=bytes(v for i in range(count) for v in pal[4*i:4*i+3][::-1])+bytes((256-count)*3)
        if high:data=resize.frame(data,3,2,w,h,pal) if pixel==3 else rgbresize.frame(data,3,2,w,h,pixel)
        data,pal=operations(data,pal,order);flag=(0,1,5,0)[order];data=turn.frame(data,w,h,pixel,flag);w,h=(h,w) if flag&1 else (w,h);cache[key]=(data,pal,visible,w,h,flag);return cache[key]
    def check(case,mode,gold,details):
        r=subprocess.run([str(binary),case,mode],capture_output=True,timeout=30)
        for name in ('stdout','stderr'):(work/(case+'.'+name)).write_bytes(getattr(r,name))
        assert not r.returncode and not r.stderr,(case,r.returncode,r.stderr);assert r.stdout==gold,(case,pin(r.stdout),pin(gold),next((i for i,(a,b) in enumerate(zip(r.stdout,gold)) if a!=b),None));records.append(dict(case=case,mode=mode,offset=len(wire),**pin(gold),**details));wire.extend(gold)
    for case in test['SATURATION_CASES']:
        _,pixel,xfer,high,order=case.split('-');pixel,xfer,high,order=map(int,(pixel,xfer,high,order));data,pal,visible,w,h,flag=final(pixel,high,order);dpi=19200 if high else 150
        if xfer==2:
            logical=(w+7)//8 if pixel==0 else w*(3 if pixel==2 else 1);stride=(logical+3)&~3;payload=b''.join(data[y*logical:(y+1)*logical]+bytes([0 if pixel==0 else 0xa5])*(stride-logical) for y in range(h))
        else:payload,stride=bitmap(data,w,h,pixel,pal,dpi,file=xfer==1)
        gold=struct.pack('<8I',0x3144524f,w,h,pixel,flag,xfer,stride,len(payload))+visible+payload;check(case,'--dump-orientation',gold,dict(pixel=pixel,order=order,xfer=xfer,high=high))
    for case in test['SATURATION_UI_IMAGES']:
        _,_,order,name=case.split('-');order=int(order);data,_=operations(source_rgb,None,order);flag=(0,1,5,0)[order];data=turn.frame(data,3,2,2,flag);w,h=(2,3) if flag&1 else (3,2);dw,dh=(16,24) if flag&1 else (32,21);data=small.frame(data,w,h,dw,dh,2,None,shrink=False);gold,_=bitmap(data,dw,dh,2,None,150);check(case,'--dump-ui',gold,dict(pixel=name,order=order));im=Image.open(io.BytesIO(b'BM'+struct.pack('<IHHI',len(gold)+14,0,0,54)+gold));im.save(work/(case+'.png'))
    assert all(pin((ROOT/n).read_bytes())==item for n,item in pins.items());(HERE/'pipeline-cases.json').write_text(json.dumps(records,indent=2)+'\n');(HERE/'original-pipeline-vectors.bin').write_bytes(wire);result=dict(result='PASS-saturation-ordered-final-transfers-and-UI-vs-acquired-components',source_pins=pins,binary=pin(binary.read_bytes()),final_cases=96,preview_cases=8,vectors=pin(wire),whole_original_Apply_executed=False,Windows_execution=False,USB_opened=False,driver_complete=False,seconds=time.monotonic()-start);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='source_pins'},indent=2));print(str(work))
if __name__=='__main__':main()
