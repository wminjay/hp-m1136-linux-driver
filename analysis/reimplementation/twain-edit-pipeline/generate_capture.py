"""Original components for final transfers and the resized retained preview.
No whole original Apply, native Windows, USB or scanner-document access.
"""
from pathlib import Path
import datetime,json,secrets,struct,sys,time
from generate_original import Components,HERE,ROOT,module,pin
sys.path.insert(0,str(ROOT/'analysis/reimplementation/twain-saturation'))
old=module('pipeline_previous_capture',ROOT/'analysis/reimplementation/twain-saturation/verify_pipeline.py')
sys.path.insert(0,str(ROOT))
from test_capture_win32 import PIPELINE_CASES,PIPELINE_UI_IMAGES
RGB=bytes([255,0,0,0,255,0,0,0,255,73,17,201,250,255,7,127,128,129])
GRAY=bytes([0,126,128,255,129,254])
def records(order,color=True):
    turn=([(1,1)] if order<2 else [])+[(5,-9000 if order==3 else 9000)]
    if order==0:return [(3,683)]+turn+[(4,-683)]+([(10,683)] if color else [])
    if order==1:return [(4,-683)]+([(10,683)] if color else [])+turn+[(3,683)]
    if order==2:return turn+[(3,-1000),(4,1000)]+([(10,-1000)] if color else [])
    return [(3,1000),(4,-683)]+turn+([(10,683)] if color else [])
def main():
    start=time.monotonic();work=HERE/('capture-reference-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    paths=[Path(__file__),HERE/'generate_original.py',ROOT/'analysis/reimplementation/twain-saturation/verify_pipeline.py',ROOT/'test_capture_win32.py'];pins={str(p.relative_to(ROOT)):pin(p.read_bytes()) for p in paths}
    model=Components();resize=old.frame.Resizer();rgbresize=old.frame.indexed.base.Reference();quant=old.frame.indexed.Indexed();adaptive=old.frame.adaptive.Adaptive();small=old.preview.Shrink();cache={};rows=[];wire=bytearray();gray_palette=b''.join(bytes((i,i,i,0)) for i in range(256));visible_gray=b''.join(bytes((i,i,i)) for i in range(256))
    def base(pixel,high):
        key=pixel,high
        if key in cache:return cache[key]
        w,h=3,2;palette=None;visible=visible_gray
        if pixel==0:data=bytes((0x60,0x40));palette=bytes((0,0,0,0,255,255,255,0))
        elif pixel==1:data=GRAY;palette=gray_palette
        elif pixel==2:data=RGB
        else:
            bgr=b''.join(RGB[i:i+3][::-1] for i in range(0,len(RGB),3));built=adaptive.build(bgr,3,2,9,256,0,0);count=struct.unpack_from('<I',built)[0];palette=built[4:4+4*count];match,dither=struct.unpack_from('<II',built,1028);data=bytearray()
            if dither:
                quant.start(3,palette,built[1036:] if match else None)
                for y in range(2):line,_=quant.row(bgr[y*9:y*9+9]);data.extend(line)
                quant.finish()
            else:
                for i in range(6):b,g,r=bgr[3*i:3*i+3];data.append(quant.nearest(palette,r,g,b))
            data=bytes(data);visible=b''.join(palette[i:i+3][::-1] for i in range(0,len(palette),4))+bytes((256-count)*3)
        if high:
            w,h=48,32;data=resize.frame(data,3,2,w,h,palette) if pixel==3 else rgbresize.frame(data,3,2,w,h,pixel)
        cache[key]=data,w,h,palette,visible;return cache[key]
    outputs={}
    for case in PIPELINE_CASES:
        _,p,xfer,high,order=case.split('-');p,xfer,high,order=map(int,(p,xfer,high,order));key=p,high,order
        if key not in outputs:
            data,w,h,palette,visible=base(p,high);data,w,h,palette,dpi,geometry=model.apply(data,w,h,p,palette or b'',records(order));outputs[key]=data,w,h,palette or None,visible
        data,w,h,palette,visible=outputs[key];dpi=19200 if high else 150
        if xfer==2:
            line=(w+7)//8 if p==0 else w*(3 if p==2 else 1);stride=(line+3)&~3;payload=b''.join(data[y*line:(y+1)*line]+bytes([0 if p==0 else 0xa5])*(stride-line) for y in range(h))
        else:payload,stride=old.bitmap(data,w,h,p,palette,dpi,file=xfer==1)
        flag=(5,5,1,3)[order];gold=struct.pack('<8I',0x3144524f,w,h,p,flag,xfer,stride,len(payload))+visible+payload
        rows.append(dict(case=case,mode='--dump-orientation',pixel=p,order=order,xfer=xfer,high=high,records=records(order),offset=len(wire),**pin(gold)));wire.extend(gold)
        if len(rows)%12==0:print(json.dumps(dict(cases=len(rows),sharp_calls=model.sharp_calls,seconds=round(time.monotonic()-start,2))),flush=True)
    for case in PIPELINE_UI_IMAGES:
        _,_,order,name=case.split('-');order=int(order);p={'bw':0,'gray':1,'rgb':2,'indexed':3}[name];kind=3 if p<2 else 2
        data=bytes((126,127,128,0,255,126)) if p==0 else GRAY if p==1 else RGB
        palette=b''.join(bytes((255 if i>=127 else 0,)*3+(0,)) for i in range(256)) if p==0 else gray_palette if p==1 else b''
        data,w,h,palette,dpi,geometry=model.apply(data,3,2,kind,palette,records(order,p>=2));dw,dh=16,24
        data=small.frame(data,w,h,dw,dh,kind,palette or None,shrink=False);gold,_=old.bitmap(data,dw,dh,kind,palette or None,150)
        rows.append(dict(case=case,mode='--dump-ui',pixel=p,order=order,records=records(order,p>=2),offset=len(wire),**pin(gold)));wire.extend(gold)
    assert all(pin((ROOT/n).read_bytes())==p for n,p in pins.items());(HERE/'capture-cases.json').write_text(json.dumps(rows,indent=2)+'\n');(HERE/'original-capture-vectors.bin').write_bytes(wire)
    result=dict(result='ACQUIRED-original-components-final-and-resized-preview-gold',final_cases=len(PIPELINE_CASES),UI_cases=len(PIPELINE_UI_IMAGES),sharp_calls=model.sharp_calls,geometry_calls=model.geo_calls,saturation_calls=model.saturation.calls,vectors=pin(wire),source_pins=pins,whole_original_Apply_executed=False,Windows_execution=False,USB_opened=False,driver_complete=False,seconds=time.monotonic()-start);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='source_pins'},indent=2));print(str(work))
if __name__=='__main__':main()
