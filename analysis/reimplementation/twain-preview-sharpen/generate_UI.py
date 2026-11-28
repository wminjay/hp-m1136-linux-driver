"""Original fit/cache then prepass/edits, and SDK viewport-only zoom trace."""
import json,struct,sys,time
from reference_common import HERE,ROOT,Reference,bitmap,pin
sys.path.insert(0,str(ROOT))
from test_capture_win32 import FITTED_UI_IMAGES
RGB=bytes((255,0,0,0,255,0,0,0,255,73,17,201,250,255,7,127,128,129))
def geometry(flag):return ([(1,1)] if flag&4 else [])+([(5,(0,9000,18000,-9000)[flag&3])] if flag&3 else [])
def pipe(order,color):
    turn=geometry((5,5,1,3)[order])
    if order==0:return [(3,683)]+turn+[(4,-683)]+([(10,683)] if color else [])
    if order==1:return [(4,-683)]+([(10,683)] if color else [])+turn+[(3,683)]
    if order==2:return turn+[(3,-1000),(4,1000)]+([(10,-1000)] if color else [])
    return [(3,1000),(4,-683)]+turn+([(10,683)] if color else [])
def configuration(case):
    target={'bw':0,'gray':1,'rgb':2,'indexed':3}[case.rsplit('-',1)[1]];b=0;inv=0;channels=(0,0,0);known=False;records=[]
    if case.startswith('ui-orientation-'):records=geometry(int(case.split('-')[2]))
    elif case.startswith('ui-live-'):
        _,_,flag,level,_=case.split('-');flag,level=int(flag),int(level);b=(37,-37,1000,0)[level];c=(683,-683,0,0)[level];records=geometry(flag)+([(2,b)] if b else [])+([(4,c)] if c else [])
    elif case.startswith('ui-color-'):
        _,_,flag,variant,_=case.split('-');flag,variant=int(flag),int(variant);channels=(0,0,0) if variant==0 else (683,-37,-500);inv=int(variant!=1);b=-37 if variant==2 else 0;records=[(7+i,v) for i,v in enumerate(channels) if v]+([(0,1)] if inv else [])+([(2,-37),(4,683)] if variant==2 else [])+geometry(flag)
    elif case.startswith('ui-sat-'):
        known=True;order=int(case.split('-')[2]);sat=683 if order<2 else -1000;c=1000 if order==3 else -683;records=([(10,sat),(4,c)] if order&1 else [(4,c),(10,sat)])+geometry((0,1,5,0)[order])
    elif case.startswith('ui-pipe-'):known=True;records=pipe(int(case.split('-')[2]),target>=2)
    source=1 if target<2 else 2;w,h=(31,47) if 'portrait' in case else (3,2)
    if 'portrait' in case:raw=bytes((x*31+y*79+c*53)&255 for y in range(h) for x in range(w) for c in range(1 if source==1 else 3))
    elif source==2:raw=RGB if known else bytes(range(97,115))
    elif target==0 and not case.startswith('ui-preview-'):raw=bytes((126,127,128,0,255,126))
    else:raw=bytes((0,126,128,255,129,254)) if known else b'abcdef'
    return dict(source=source,target=target,w=w,h=h,raw=raw,brightness=b,contrast=next((v for k,v in records if k==4 and v),0),invert=inv,channels=channels,records=records)
def main():
    start=time.monotonic();model=Reference();rows=[];wire=bytearray();cache={};cases=FITTED_UI_IMAGES
    for case in cases:
        c=configuration(case);key=c['raw'],c['w'],c['h'],c['source']
        if key not in cache:cache[key]=model.fitted(*key)
        fitted,w,h=cache[key];base,pixel,palette=model.prepass(fitted,w,h,c['source'],c['target'],2,c['brightness'],c['contrast'],c['invert'],c['channels']);out,ow,oh,colors,dpi,changed=model.apply(base,w,h,pixel,palette,c['target'],c['h'],c['records']);dw,dh,calls=model.zoom.fit(ow,oh,32,24);left,top,right,bottom=model.zoom.center(dw,dh,32,24);assert right-left==dw and bottom-top==dh;dib=bitmap(out,ow,oh,pixel,colors);args=(1+left,1+top,dw,dh,ow,oh);gold=struct.pack('<6I',*args)+dib
        rows.append(dict(case=case,mode='--dump-ui-layout',master_width=c['w'],master_height=c['h'],cache_width=w,cache_height=h,draw=list(args),records=c['records'],offset=len(wire),**pin(gold)));wire.extend(gold)
        if len(rows)%16==0:print(json.dumps(dict(cases=len(rows),total=len(cases),sharp_calls=model.operations.sharp_calls,seconds=round(time.monotonic()-start,2))),flush=True)
    (HERE/'UI-cases.json').write_text(json.dumps(rows,indent=2)+'\n');(HERE/'original-UI-vectors.bin').write_bytes(wire);(HERE/'UI-effective-levels.json').write_text(json.dumps(model.effective,indent=2)+'\n');result=dict(result='ACQUIRED-original-fit-before-edits-and-viewport-zoom',cases=len(rows),original_level_calls=model.branch.calls,SDK_sharp_calls=model.operations.sharp_calls,vectors=pin(wire),SDK_zoom_binary_sha256=model.zoom.sha,whole_original_Apply_executed=False,SDK_window_calls_use_OS_fixtures=True,GDI_resampling_pixels_verified=False,Windows_execution=False,USB_opened=False,driver_complete=False,seconds=time.monotonic()-start);(HERE/'UI-reference.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
