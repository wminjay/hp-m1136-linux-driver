"""Observe GC64 symbols and decode streams, preserving the nonvolatile failures."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
from candidate_vectors import definitions,pixels
from original64 import Original64

HERE=Path(__file__).resolve().parent


def contexts(index,definition):
    w,h,l,opts,tx,_=definition;raw=pixels(index,w,h);stride=(w+7)//8
    def bit(y,x):return raw[y*stride+x//8]>>(7-x%8)&1 if 0<=y<h and 0<=x<w else 0
    expected=[];ltp=0
    for y in range(h):
        typical=bool(opts&8) and all(bit(y,x)==bit(y-1,x) for x in range(w))
        if opts&8:expected.append((0x195 if opts&64 else 0xe5,int(typical==ltp)));ltp=int(typical)
        if typical:continue
        at=abs(tx) if tx<0 or tx>0 and y>=l else 0
        for x in range(w):
            if opts&64:
                c=sum(bit(y,x-1-i)<<i for i in range(4))|sum(bit(y-1,x+2-i)<<(4+i) for i in range(6))
                if at:c=c&~16|bit(y,x-at)<<4
            else:
                c=sum(bit(y,x-1-i)<<i for i in range(2))|sum(bit(y-1,x+2-i)<<(2+i) for i in range(5))|sum(bit(y-2,x+1-i)<<(7+i) for i in range(3))
                if at:c=c&~4|bit(y,x-at)<<2
            expected.append((c,bit(y,x)))
    return expected


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--candidates',type=Path,required=True);a=parser.parse_args();out=a.output.resolve();out.mkdir(exist_ok=False)
    records=[]
    for index,definition in enumerate(definitions()):
        w,h,l,opts,tx,ex=definition;raw=pixels(index,w,h);compact=(w+7)//8;stride=(compact+3)&~3
        source=b''.join(raw[y*compact:(y+1)*compact]+bytes(stride-compact) for y in range(h))
        bih=struct.pack('>4B3I4B',0,0,1,0,w,h,l,16,0,3,opts)+b'\1\0\0\0'
        model=Original64(True);r=model.encode(bih,source,stride,(1,h-1),tx,ex);stream=r['stream']
        decoded=subprocess.run([a.candidates/'public-decoder'],input=stream,capture_output=True,timeout=60)
        expected=contexts(index,definition);actual=[(s['context'],s['bit']) for s in model.symbols]
        first=next((i for i,(x,y) in enumerate(zip(actual,expected)) if x!=y),None)
        row=dict(index=index,width=w,height=h,stripe=l,options=opts,tx=tx,extended=ex,bytes=len(stream),
            SHA256=hashlib.sha256(stream).hexdigest(),pixel_SHA256=hashlib.sha256(raw).hexdigest(),
            candidate_equal=stream==(a.candidates/f'case-{index:02d}.jbg').read_bytes(),
            decode=dict(exit=decoded.returncode,stderr=decoded.stderr.decode(errors='replace'),bytes=len(decoded.stdout),pixels_equal=decoded.stdout==raw),
            symbols=len(actual),expected_symbols=len(expected),first_context_difference=first,
            first_actual=actual[first] if first is not None else None,first_expected=expected[first] if first is not None else None,
            calls=model.calls,returns=r['returns'],events=[dict(stage=e['stage'],bytes=len(e['data']),null=e['null']) for e in r['events']])
        (out/f'original-{index:02d}.jbg').write_bytes(stream)
        (out/f'trace-{index:02d}.json').write_text(json.dumps(model.symbols,indent=2)+'\n');records.append(row)
        print(json.dumps(dict(index=index,bytes=len(stream),decoded=row['decode']['pixels_equal'],first_context_difference=first)),flush=True)
    (out/'validation.json').write_text(json.dumps(dict(cases=len(records),fixture_heap_fill='cd',records=records),indent=2)+'\n')


if __name__=='__main__':main()
