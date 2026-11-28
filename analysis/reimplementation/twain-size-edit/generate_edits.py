"""Acquire actual DDX-dispatched selection-size commits; no OS/USB execution."""
from pathlib import Path
import collections,hashlib,json,math,random,struct,time
from original_size import Original
HERE=Path(__file__).resolve().parent
INPUT=struct.Struct('<4I4i4H3d');OUTPUT=struct.Struct('<4d4i4I')
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def convert(inches,unit,dpi):return (inches,inches*2.54,inches*72,inches*dpi)[unit]
def main():
    start=time.monotonic();o=Original();rows=[];wire=bytearray();inputs=[];counts=collections.Counter();rng=random.Random(1136007)
    geometries=((638,877,75,75),(1275,1754,150,150),(2550,3507,300,1200),(10200,14028,1200,19200))
    regions=((0,0,8500,11690),(1000,2000,5000,8000),(7500,10000,8500,11690))
    for sw,sh,sd,dpi in geometries:
        for rect in regions:
            for unit in range(4):
                minimum=(1.0,2.54,72.0,float(dpi))[unit]-(0.01 if unit<2 else 1.0)
                maxw=convert(sw/sd,unit,dpi)+(1.5 if unit==2 else 0.01 if unit<2 else 1.0)
                maxh=convert(sh/sd,unit,dpi)+(1.5 if unit==2 else 0.01 if unit<2 else 1.0)
                patterns=((convert(2,unit,dpi),convert(3,unit,dpi)),(minimum,minimum),(math.nextafter(minimum,-math.inf),convert(3,unit,dpi)),(math.nextafter(minimum,math.inf),convert(3,unit,dpi)),(maxw,maxh),(maxw+0.02,maxh+0.02),(convert(8.51,unit,dpi),convert(11.70,unit,dpi)))
                for orientation in range(8):
                    for axis in range(2):
                        for constrain in range(2):
                            for index,(w,h) in enumerate(patterns):
                                if orientation&1:w,h=h,w
                                ratio=(2/3,1.0,1.5)[index%3]
                                inputs.append((sw,sh,sd,dpi,*rect,unit,orientation,axis,constrain,ratio,w,h))
    for _ in range(2048):
        sw,sh,sd,dpi=rng.choice(geometries);unit=rng.randrange(4);ori=rng.randrange(8);rect=rng.choice(regions)
        w=convert(rng.uniform(-1,12),unit,dpi);h=convert(rng.uniform(-1,14),unit,dpi)
        inputs.append((sw,sh,sd,dpi,*rect,unit,ori,rng.randrange(2),rng.randrange(2),rng.choice((0.01,0.5,2/3,1.0,1.5,100.0)),w,h))
    # Height-only slack and signed mirrored anchors, very small sources, large
    # geometry and half-mil rounding are independent regression cases.
    for geom in ((1275,1754,150,150),(1,1,75,75),(65535,65535,1,32767)):
        for ori in range(8):
            for unit in range(4):
                for size in ((1.0005,1.2345),(8.51,11.70),(2,11.709),(2,11.71),(2,11.711)):
                    w,h=(convert(v,unit,geom[3]) for v in size)
                    if ori&1:w,h=h,w
                    inputs.append((*geom,0,0,8500,11690,unit,ori,0,0,2/3,w,h))
    for ori in range(8):
        for axis in range(2):
            for constrain in range(2):
                for special in (float('nan'),float('inf'),-float('inf'),-0.0):
                    inputs.append((1275,1754,150,150,0,0,8500,11690,0,ori,axis,constrain,2/3,special,3.0))
    for index,values in enumerate(inputs):
        sw,sh,sd,dpi,*rest=values;rect=tuple(rest[:4]);unit,ori,axis,constrain=rest[4:8];ratio,w,h=rest[8:]
        result=o.edit(sw,sh,sd,dpi,rect,unit,ori,axis,constrain,ratio,w,h)
        raw=OUTPUT.pack(*result['physical'],*result['factors'],*result['rect'],int(result['accepted']),result['decision'],*result['valid'])
        counts[str(result['decision'])]+=1
        rows.append(dict(input=INPUT.pack(*values).hex(),offset=len(wire),decision=result['decision'],**pin(raw)));wire.extend(raw)
    (HERE/'edit-cases.json').write_text(json.dumps(rows,indent=2)+'\n');(HERE/'original-edit-vectors.bin').write_bytes(wire)
    report=dict(result='ACQUIRED-actual-original-selection-size-focus-dispatch',original_sha256=o.sha,cases=len(rows),decisions=counts,vectors=pin(wire),bindings={str(k):hex(v) for k,v in o.bindings.items()},events={str(k):hex(v) for k,v in o.events.items()},rotation_entry_executed=True,actual_validators_and_conversions_executed=True,actual_oriented_ROI_commit_executed=True,x87_control_word='0x027f',fixtures=['observed selected bitmap geometry/resolution getters','IsWindow/IsWindowVisible/UpdateData success','numeric field getters supply binary64 values; original _wtof parsing remains open','SetWidthAndHeight captures two factors; actual tracker pixel resize remains open','refresh after successful ROI commit; error UI stops before resource allocation','explicit fresh SEH head and existing CRT/TLS/last-error fixture'],Windows_execution=False,USB_opened=False,full_Size_UI_complete=False,driver_complete=False,seconds=time.monotonic()-start)
    (HERE/'edit-reference.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
if __name__=='__main__':main()
