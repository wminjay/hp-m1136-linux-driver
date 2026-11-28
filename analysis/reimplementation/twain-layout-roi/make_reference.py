"""Capture actual original Layout GET and signed wire/crop boundary vectors."""
from pathlib import Path
import hashlib
import json
import random
import struct
import time
from original_roi import Original

HERE=Path(__file__).resolve().parent
def pin(data):return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())

def main():
    started=time.monotonic();o=Original();rng=random.Random(0x113607)
    rects=[(0,0,8500,11690),(-1,-9,8501,11700),(-10,-11,9000,12000),
           (-9,-1,8509,11699),(-1000,-2000,7500,9690),(1000,2000,8501,11709),
           (-2147483648,-2147483647,2147483646,2147483647),
           (-1000000,-999999,999999,1000000)]
    coordinates=[-2147483648,-2147483647,-1000000,-65536,-32768,-1001,-1000,-999,-101,-100,-99,-11,-10,-9,-2,-1,0,1,2,9,10,11,99,100,101,999,1000,1001,8499,8500,8501,8509,8510,11689,11690,11691,11699,11700,65535,65536,1000000,2147483646,2147483647]
    rects += [tuple(coordinates[(i+j*11)%len(coordinates)] for j in range(4)) for i in range(len(coordinates))]
    rects += [tuple(rng.randint(-1000000,1000000) for _ in range(4)) for _ in range(128)]
    previous=json.loads((HERE.parent/'twain-size-ui/edit-cases.json').read_text());gold=(HERE.parent/'twain-size-ui/original-edit-vectors.bin').read_bytes()
    accepted=[]
    for r in previous:
        value=gold[r['offset']:r['offset']+80]
        if struct.unpack_from('<I',value,48)[0]:accepted.append(tuple(struct.unpack_from('<4i',value)))
    rects += list(dict.fromkeys(accepted))
    rects=list(dict.fromkeys(rects));layout_rows=[];layout_data=bytearray()
    for i,rect in enumerate(rects):
        for unit in range(6):
            dpi=(75,150,300,1200,19200)[(i+unit)%5]
            for selected in (False,True):
                state=4+(i+unit+selected)%3
                cc,raw=o.layout(rect,unit,dpi,selected,state);assert cc==0
                row=dict(rect=rect,unit=unit,dpi=dpi,selected=selected,state=state,offset=len(layout_data),**pin(raw))
                layout_rows.append(row);layout_data.extend(raw)
    for state in (0,3,7,8):
        cc,raw=o.layout((0,0,8500,11690),0,150,False,state)
        assert cc==1 and raw==b'\xa5'*28
    wire_rows=[];wire_data=bytearray()
    for rect in rects:
        for maximum_right,feeder in ((850,False),(800,False),(850,True)):
            result=o.endpoints(rect,maximum_right,feeder);raw=struct.pack('<4i',*result)
            wire_rows.append(dict(rect=rect,maximum_right=maximum_right,feeder=feeder,offset=len(wire_data),**pin(raw)));wire_data.extend(raw)
    crop_rows=[];crop_data=bytearray()
    for rect in rects[:200]:
        if any(abs(n)>1000000 for n in rect):continue
        for dpi in (75,150,300,1200):
            r=o.crop(rect,1275,1754,dpi);assert r['accepted']==1
            raw=struct.pack('<4i',*r['rect']);crop_rows.append(dict(rect=rect,width=1275,height=1754,dpi=dpi,units=1000,trim_called=r['trim'] is not None,offset=len(crop_data),**pin(raw)));crop_data.extend(raw)
    errors=[]
    for result in (-1,-2,0,1,2):errors.append(dict(trim_result=result,observed=o.crop((10,20,4000,5000),1275,1754,150,trim_result=result)))
    errors.append(dict(cancelled=True,observed=o.crop((10,20,4000,5000),1275,1754,150,cancelled=True)))
    for name,rows,data in (('layout',layout_rows,layout_data),('wire',wire_rows,wire_data),('crop',crop_rows,crop_data)):
        (HERE/(name+'-cases.json')).write_text(json.dumps(rows,separators=(',',':'))+'\n')
        (HERE/('original-'+name+'-vectors.bin')).write_bytes(data)
    metadata=dict(result='PASS-original-raw-Layout-GET-and-wire-crop-coordinate-boundaries',original_DS_sha256=o.sha,layout_cases=len(layout_rows),wire_cases=len(wire_rows),crop_cases=len(crop_rows),unique_rectangles=len(rects),previous_accepted_focus_rectangles=len(set(accepted)),layout=pin(layout_data),wire=pin(wire_data),crop=pin(crop_data),trim_error_branches=errors,selected_lookup_logging_SDK_dimensions_EqualRect_and_Trim_are_fixtures=True,original_SDK_trim_pixels_executed=False,Windows_execution=False,USB_opened=False,seconds=time.monotonic()-started,driver_complete=False)
    (HERE/'original-result.json').write_text(json.dumps(metadata,indent=2)+'\n');print(json.dumps(metadata,indent=2),flush=True)
if __name__=='__main__':main()
