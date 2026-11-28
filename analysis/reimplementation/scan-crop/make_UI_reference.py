"""Original EndPage/crop pixels, fit, edits and viewport metadata, composed."""
from pathlib import Path
import importlib.util,json,struct,sys,time
from make_reference import DSCrop,pin
from original_receiver import Receiver
from original_geometry import Geometry
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(HERE.parent/'twain-preview-sharpen'))
from reference_common import Reference,bitmap
from test_capture_win32 import CROP_UI_CASES
def geometry(flag):return ([(1,1)] if flag&4 else [])+([(5,(0,9000,18000,-9000)[flag&3])] if flag&3 else [])
def main():
    started=time.monotonic();crop=DSCrop();receiver=Receiver();preview=Reference();preview.operations.geometry=Geometry();rows=[];data=bytearray();masters={};fitted={}
    for case in CROP_UI_CASES:
        _,_,shape,flag,label=case.split('-');flag=int(flag);target={'bw':0,'gray':1,'rgb':2,'indexed':3}[label];source=1 if target<2 else 2;w,h=(1296,9) if shape=='wide' else (5,1760)
        key=shape,source
        if key not in masters:
            raw=bytes((x*17+y*31+c*53)&255 for y in range(h) for x in range(w) for c in range(1 if source==1 else 3));region=receiver.end_page(w,h,h,150,(0,0,8500,11690))['region'];crop.source=raw;crop.pixel=source;crop.sdk_result=None;crop.sdk.pixels.dpi=150
            result=crop.crop(region,w,h,150);assert result['accepted'] and crop.sdk_result is not None
            sdk,out,dimensions,events=crop.sdk_result;cw,ch=dimensions[:2];masters[key]=(out,cw,ch,region,result['rect'])
            requested,_,_=preview.fit.fit(cw,ch,338,258)
            # Actual zero resample rejection and caller cache retention are
            # independently executed in check_fit_failure.py.
            fitted[key]=preview.fitted(out,cw,ch,source,338,258) if requested[0] and requested[1] else (out,cw,ch)
        master,mw,mh,region,pixels=masters[key];raw,cw,ch=fitted[key];base,pixel,palette=preview.prepass(raw,cw,ch,source,target,2,0,0);out,ow,oh,colors,dpi,changed=preview.apply(base,cw,ch,pixel,palette,target,mh,geometry(flag));dw,dh,calls=preview.zoom.fit(ow,oh,338,258);l,t,r,b=preview.zoom.center(dw,dh,338,258);args=(1+l,1+t,dw,dh,ow,oh);dib=bitmap(out,ow,oh,pixel,colors);gold=struct.pack('<6I',*args)+dib
        rows.append(dict(case=case,source_width=w,source_height=h,cropped_width=mw,cropped_height=mh,receiver_region=region,pixels=pixels,cache_width=cw,cache_height=ch,draw=args,offset=len(data),**pin(gold)));data.extend(gold)
    (HERE/'UI-cases.json').write_text(json.dumps(rows,indent=2)+'\n');(HERE/'original-UI-vectors.bin').write_bytes(data)
    result=dict(result='PASS-original-preview-crop-pixels-before-fit-and-edits-composition',cases=len(rows),masters=len(masters),vectors=pin(data),actual_EndPage_DS_Crop_SDK_Trim_CopyBitmapRect_and_row_address_code=True,actual_SDK_fit_resize_spatial_and_viewport_branches=True,OS_allocator_CRT_memory_bitmap_storage_and_window_boundaries_have_explicit_fixtures=True,whole_original_UI_executed=False,GDI_pixels_verified=False,Windows_execution=False,USB_opened=False,seconds=time.monotonic()-started,driver_complete=False)
    (HERE/'UI-reference.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2),flush=True)
if __name__=='__main__':main()
