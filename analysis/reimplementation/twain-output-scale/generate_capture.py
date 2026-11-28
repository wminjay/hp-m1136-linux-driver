"""Actual scale decision, established original resizers and ordered SDK operations.
Storage, OS and image containers are modeled. No whole Apply or Windows.
"""
from pathlib import Path
import hashlib,importlib.util,json,struct,sys,time
from original_scale import Scale
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
sys.path.insert(0,str(HERE.parent/'twain-edit-pipeline'))
from generate_original import Components
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
previous=module('scale_previous_capture',HERE.parent/'twain-edit-pipeline/generate_capture.py')
old=previous.old
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    start=time.monotonic();model=Components();scale=Scale();small=old.preview.Shrink();quant=old.frame.indexed.Indexed();adaptive=old.frame.adaptive.Adaptive();bases={};outputs={};rows=[];wire=bytearray()
    gray_palette=b''.join(bytes((i,i,i,0)) for i in range(256));visible_gray=b''.join(bytes((i,i,i)) for i in range(256))
    def base(pixel):
        if pixel in bases:return bases[pixel]
        palette=None;visible=visible_gray
        if pixel==0:data=bytes((0x60,0x40));palette=bytes((0,0,0,0,255,255,255,0))
        elif pixel==1:data=previous.GRAY;palette=gray_palette
        elif pixel==2:data=previous.RGB
        else:
            rgb=previous.RGB;bgr=b''.join(rgb[i:i+3][::-1] for i in range(0,len(rgb),3));built=adaptive.build(bgr,3,2,9,256,0,0);count=struct.unpack_from('<I',built)[0];palette=built[4:4+4*count];match,dither=struct.unpack_from('<II',built,1028);data=bytearray()
            if dither:
                quant.start(3,palette,built[1036:] if match else None)
                for y in range(2):line,_=quant.row(bgr[y*9:y*9+9]);data.extend(line)
                quant.finish()
            else:
                for i in range(6):b,g,r=bgr[3*i:3*i+3];data.append(quant.nearest(palette,r,g,b))
            data=bytes(data);visible=b''.join(palette[i:i+3][::-1] for i in range(0,len(palette),4))+bytes((256-count)*3)
        bases[pixel]=data,palette,visible;return bases[pixel]
    for pixel in range(4):
        for xfer in range(3):
            for high in range(2):
                for percent in (33,50,67,100,150,200,600):
                    for order in range(2):
                        key=pixel,high,percent,order;dpi=2400 if high else 150
                        if key not in outputs:
                            data,palette,visible=base(pixel);resize,w,h=scale.extent(3,2,1200 if high else 150,dpi,percent)
                            if resize:data=small.frame(data,3,2,w,h,pixel,palette,shrink=w<=3 and h<=2)
                            data,w,h,palette,_,_=model.apply(data,w,h,pixel,palette or b'',previous.records(order))
                            outputs[key]=data,w,h,palette or None,visible
                        data,w,h,palette,visible=outputs[key]
                        if xfer==2:
                            line=(w+7)//8 if pixel==0 else w*(3 if pixel==2 else 1);stride=(line+3)&~3;payload=b''.join(data[y*line:(y+1)*line]+bytes([0 if pixel==0 else 0xa5])*(stride-line) for y in range(h))
                        else:payload,stride=old.bitmap(data,w,h,pixel,palette,dpi,file=xfer==1)
                        gold=struct.pack('<8I',0x3144524f,w,h,pixel,5,xfer,stride,len(payload))+visible+payload
                        case=f'scale-{pixel}-{xfer}-{high}-{percent}-{order}'
                        rows.append(dict(case=case,mode='--dump-orientation',pixel=pixel,xfer=xfer,dpi=dpi,percent=percent,order=order,records=previous.records(order),offset=len(wire),**pin(gold)));wire.extend(gold)
        print(json.dumps(dict(cases=len(rows),seconds=round(time.monotonic()-start,2))),flush=True)
    (HERE/'capture-cases.json').write_text(json.dumps(rows,indent=2)+'\n');(HERE/'original-capture-vectors.bin').write_bytes(wire)
    result=dict(result='ACQUIRED-combined-scale-original-components-final-transfers',cases=len(rows),vectors=pin(wire),original_scale_instructions_executed=True,SDK_resize_and_edit_components_executed=True,whole_Apply_executed=False,Windows_execution=False,USB_opened=False,driver_complete=False,seconds=time.monotonic()-start)
    (HERE/'capture-reference.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
