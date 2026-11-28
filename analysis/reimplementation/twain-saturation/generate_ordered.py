"""Ordered original saturation and independently frozen contrast components."""
from pathlib import Path
import itertools,json,random,struct,time
from verify_original import Original,pin
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def main():
    start=time.monotonic();model=Original();rng=random.Random(0x1136e4);curves={0:bytes(range(256))};old=ROOT/'analysis/reimplementation/scan-contrast';meta=json.loads((old/'lut-cases.json').read_bytes());wire=(old/'original-luts.bin').read_bytes()
    for c in (1000,-683):
        row=meta[c+1000];assert row['entries']==256 and row['contrast']==c;curves[c]=bytes(struct.unpack('<256I',wire[row['offset']:row['offset']+1024]))
    profiles=[]
    for w,h in ((1,1),(3,2),(7,3)):
        stride=3*w+2;raw=bytes(rng.randrange(256) for _ in range(stride*h));profiles.append(dict(mode='rgb',w=w,h=h,stride=stride,count=0,input=raw.hex()))
    for count in (16,64,256):profiles.append(dict(mode='palette',w=0,h=0,stride=0,count=count,input=bytes(rng.randrange(256) for _ in range(4*count)).hex()))
    cases=[];vectors=bytearray();cache={};outputs={}
    def saturation(data,value,mode):
        key=data,value,mode
        if key not in cache:cache[key]=model.apply(data,value,mode)
        return cache[key]
    for profile,c,s,which in itertools.product(profiles,(0,1000,-683),(-1000,-37,0,683,1000),range(7)):
        sequences=[[(4,c),(10,s)],[(10,s),(4,c)],[(4,c),(10,s),(4,-683),(10,-37)],[(10,0),(4,c)],[(4,0),(10,s)],[(1,1),(10,s),(5,9000),(4,c)],[(4,-683),(10,s)]];records=sequences[which];scalar=next((v for k,v in records if k==4 and v),0);normalized=records[:]
        if which==6:
            scalar=c
            if next((v for k,v in normalized if k==4 and v),0)!=scalar:normalized=[(k,v) for k,v in normalized if k!=4]+([(4,scalar)] if scalar else [])
        raw=bytes.fromhex(profile['input']);data=raw if profile['mode']=='palette' else b''.join(raw[y*profile['stride']:y*profile['stride']+3*profile['w']] for y in range(profile['h']))
        for kind,value in normalized:
            if kind==4 and value:
                table=curves[value];data=bytes(table[v] if profile['mode']=='rgb' or i%4<3 else v for i,v in enumerate(data))
            elif kind==10:data=saturation(data,value,profile['mode'])
        if profile['mode']=='rgb':data=b''.join(data[y*3*profile['w']:(y+1)*3*profile['w']]+raw[y*profile['stride']+3*profile['w']:(y+1)*profile['stride']] for y in range(profile['h']))
        gold=struct.pack('<I',len(normalized))+b''.join(struct.pack('<Ii',k,v) for k,v in normalized)+struct.pack('<I',len(data))+data;cases.append(dict(**profile,records=records,scalar_contrast=scalar,normalized=normalized,sequence=which,contrast=c,saturation=s,offset=len(vectors),**pin(gold)));vectors.extend(gold)
        if which in (0,1):outputs[profile['input'],c,s,which]=data
    counterexamples=sum(data!=outputs[key[:-1]+(1,)] for key,data in outputs.items() if key[-1]==0);assert counterexamples>0
    (HERE/'ordered-cases.json').write_text(json.dumps(cases,indent=2)+'\n');(HERE/'original-ordered-vectors.bin').write_bytes(vectors);result=dict(result='PASS-original-components-in-record-order',cases=len(cases),vectors=pin(vectors),order_counterexamples=counterexamples,actual_saturation_calls=model.calls,contrast='frozen acquired LUTs and prior documented CRT fixtures',whole_original_Apply_executed=False,Windows_execution=False,USB_opened=False,driver_complete=False,seconds=time.monotonic()-start);(HERE/'ordered-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
