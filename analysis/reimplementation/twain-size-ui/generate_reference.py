"""Acquire full original tracker setter plus selected/no-preview focus commits."""
from pathlib import Path
import collections,hashlib,json,math,random,struct,time
from original_size_ui import Original
HERE=Path(__file__).resolve().parent;OLD=HERE.parent/'twain-size-edit'
INPUT=struct.Struct('<4I4i4H3d');RESULT=struct.Struct('<4d4i4I')
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def current(bounds):l,t,r,b=bounds;return (l+1,t+1,r-1,b-1)
def output(value):return RESULT.pack(*value['physical'],*value['factors'],*value['rect'],int(value['accepted']),value['decision'],*value['valid'])+struct.pack('<4i',*value['tracker'])
def main():
    start=time.monotonic();o=Original();rng=random.Random(1136003);edits=[];wire=bytearray();oldgold=(OLD/'original-edit-vectors.bin').read_bytes();shapes=((0,0,162,286),(7,11,41,37),(-100,-20,199,481))
    for index,row in enumerate(json.loads((OLD/'edit-cases.json').read_bytes())):
        raw=bytes.fromhex(row['input']);values=INPUT.unpack(raw);sw,sh,sd,dpi=values[:4];rect=values[4:8];unit,ori,axis,lock=values[8:12];ratio,w,h=values[12:];bounds=shapes[index%3];tracker=current(bounds)
        result=o.commit(sw,sh,sd,dpi,rect,unit,ori,axis,lock,ratio,w,h,bounds=bounds,tracker=tracker);result_raw=output(result)
        assert result_raw[:64]==oldgold[row['offset']:row['offset']+64]
        edits.append(dict(mode=0,input=raw.hex(),physical=[0,0],bounds=bounds,tracker=tracker,offset=len(wire),**pin(result_raw)));wire.extend(result_raw)
    fixed=((0x80000008,0xb0a3000b),(0x80000008,15),(1,1))
    for physical in fixed:
        inches=[(n&65535)+(n>>16)/65536 for n in physical]
        for rect in ((0,0,8500,11690),(1000,2000,5000,8000),(-10,-10,8510,11700)):
            for dpi in (150,1200):
                for unit in range(4):
                    cv=lambda x:(x,x*2.54,x*72,x*dpi)[unit]
                    for ori in range(8):
                        for axis in range(2):
                            for lock in range(2):
                                for size in ((2,3),(.99,1),(8.51,11.69),(2,11.70)):
                                    w,h=map(cv,size)
                                    if ori&1:w,h=h,w
                                    bounds=shapes[len(edits)%3];tracker=current(bounds);values=(0,0,0,dpi,*rect,unit,ori,axis,lock,2/3,w,h);raw=INPUT.pack(*values)
                                    result=o.commit(0,0,0,dpi,rect,unit,ori,axis,lock,2/3,w,h,bounds=bounds,tracker=tracker,physical=physical);result_raw=output(result)
                                    edits.append(dict(mode=1,input=raw.hex(),physical=inches,physical_TW_FIX32=list(physical),bounds=bounds,tracker=tracker,offset=len(wire),**pin(result_raw)));wire.extend(result_raw)
    (HERE/'edit-cases.json').write_text(json.dumps(edits,indent=2)+'\n');(HERE/'original-edit-vectors.bin').write_bytes(wire)
    trackers=[];trackerwire=bytearray()
    for bounds in ((0,0,1,1),(0,0,2,3),(0,0,17,19),(0,0,162,286),(-77,13,199,481),(0,0,65535,65535)):
        for rect in (current(bounds),(-100,-100,0,0),(1,2,0,1)):
            for x,y in ((0,0),(.5,.5),(1,1),(-.5,-.5),(1.01,1.25),(1/3,2/3),(.000001,.000001)):
                for minimum in ((0,0),(1,2)):
                    result,mins=o.resize(bounds,rect,(x,y),minimum);raw=struct.pack('<6i',*result,*mins);trackers.append(dict(bounds=bounds,tracker=rect,factors=[x,y],minimum=minimum,offset=len(trackerwire),**pin(raw)));trackerwire.extend(raw)
    for _ in range(2048):
        w,h=rng.randint(1,65535),rng.randint(1,65535);bounds=(rng.randint(-1000,1000),rng.randint(-1000,1000),0,0);bounds=(*bounds[:2],bounds[0]+w,bounds[1]+h);rect=current(bounds);x,y=rng.uniform(-2,2),rng.uniform(-2,2);minimum=(1,2)
        result,mins=o.resize(bounds,rect,(x,y),minimum);raw=struct.pack('<6i',*result,*mins);trackers.append(dict(bounds=bounds,tracker=rect,factors=[x,y],minimum=minimum,offset=len(trackerwire),**pin(raw)));trackerwire.extend(raw)
    (HERE/'tracker-cases.json').write_text(json.dumps(trackers,indent=2)+'\n');(HERE/'original-tracker-vectors.bin').write_bytes(trackerwire)
    ratios=[];ratiowire=bytearray()
    for width,height in ((1,1),(13,17),(1001,2009),(2001,3003),(8500,11690),(14999,15000)):
        for percent in (50,100,150,200,300,400,600):
            for ori in range(8):
                scaled,raw=o.scaled_ratio(width,height,percent,ori);ratios.append(dict(width=width,height=height,percent=percent,orientation=ori,original_scaled_mils=scaled,offset=len(ratiowire),**pin(raw)));ratiowire.extend(raw)
    (HERE/'ratio-cases.json').write_text(json.dumps(ratios,indent=2)+'\n');(HERE/'original-ratio-vectors.bin').write_bytes(ratiowire)
    result=dict(result='ACQUIRED-original-tracker-and-pre-preview-Size-focus-behavior',original_sha256=o.sha,selected_focus_cases=13408,no_preview_focus_cases=len(edits)-13408,focus_cases=len(edits),tracker_cases=len(trackers),ratio_cases=len(ratios),edit_vectors=pin(wire),tracker_vectors=pin(trackerwire),ratio_vectors=pin(ratiowire),whole_original_tracker_SetWidthAndHeight_executed=True,actual_ratio_notification_executed=True,fixtures=['original_Size base fixtures for numeric fields and selected bitmap geometry','CString diagnostic output and logger only; refcount cleanup actually executes','IsWindow and InvalidateRect synthetic success','ratio refresh uses already acquired actual dimension-slice output; actual notification division executes','no-preview GetSelected=NULL, explicit TW_FIX32 physical bounds and global ROI'],Windows_execution=False,USB_opened=False,full_original_Size_UI_complete=False,driver_complete=False,seconds=time.monotonic()-start);(HERE/'reference.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
