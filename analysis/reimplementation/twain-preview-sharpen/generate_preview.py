"""Original prepass plus per-record original height branch and SDK pixels."""
import itertools,json,random,struct,time
from reference_common import HERE,Reference,pin
def main():
    start=time.monotonic();model=Reference();rng=random.Random(0x1136f7);rows=[];wire=bytearray()
    sequences=[[(3,683),(5,9000),(3,-683)],[(5,9000),(3,1000),(4,-683),(10,0)],[(4,683),(3,-1000),(1,1),(5,-9000),(3,1000)],[(1,0),(3,65),(5,18000),(3,-65)],[(5,-9000),(5,9000),(3,1),(10,683)],[(3,0),(5,0),(10,0)]]
    for (w,h),source in itertools.product(((1,4),(2,3),(3,5),(13,17),(4,1)),(1,2)):
        line=w*(3 if source==2 else 1);packed=bytes(rng.randrange(256) for _ in range(line*h));stride=line+1;raw=b''.join(packed[y*line:(y+1)*line]+b'\xe7' for y in range(h))
        for target,xfer,master,sequence in itertools.product(range(4),(0,2),(0,h,7*h,4225),range(len(sequences))):
            records=sequences[sequence];c=next((v for k,v in records if k==4 and v),0);base,pixel,palette=model.prepass(packed,w,h,source,target,xfer,0,c);out,ow,oh,colors,dpi,geometry=model.apply(base,w,h,pixel,palette,target,master,records);os=ow*(3 if pixel==2 else 1);gold=struct.pack('<8I',ow,oh,pixel,os,*dpi,len(colors)//4,len(out))+colors+out
            rows.append(dict(w=w,h=h,stride=stride,source=source,target=target,xfer=xfer,brightness=0,contrast=c,master=master,input=raw.hex(),records=records,sequence=sequence,offset=len(wire),**pin(gold)));wire.extend(gold)
        print(json.dumps(dict(cases=len(rows),sharp_calls=model.operations.sharp_calls,seconds=round(time.monotonic()-start,2))),flush=True)
    (HERE/'preview-cases.json').write_text(json.dumps(rows,indent=2)+'\n');(HERE/'original-preview-vectors.bin').write_bytes(wire);(HERE/'preview-effective-levels.json').write_text(json.dumps(model.effective,indent=2)+'\n');result=dict(result='ACQUIRED-master-preview-order-and-original-compensation',cases=len(rows),original_level_calls=model.branch.calls,SDK_sharp_calls=model.operations.sharp_calls,vectors=pin(wire),whole_original_Apply_executed=False,Windows_execution=False,USB_opened=False,driver_complete=False,seconds=time.monotonic()-start);(HERE/'preview-reference.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
