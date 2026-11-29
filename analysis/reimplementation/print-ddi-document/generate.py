"""Generate deterministic original SD32+GC32 document/raster observations."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
from original_document import OriginalDocument,devmode


def mode(index,width,height,dpi):
    dm=bytearray(devmode(index,dpi,0,(1,0,0)))
    struct.pack_into('<II',dm,220+0x200+0x104,width,height);return bytes(dm)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output.resolve();out.mkdir(exist_ok=False)
    definitions=[(7,3,0,0,None),(13,5,1,0,None),(64,48,2,0,None),(17,9,3,1,None),
        (13,5,20,0,None),(257,89,2,1,None),(640,480,1,0,None),
        (7,3,2,0,0),(17,9,3,1,1),(13,5,12,0,1)]
    wire=bytearray(b'PDDOC01\0'+struct.pack('<I',len(definitions)));records=[]
    for index,(width,height,pages,negative,reset_after) in enumerate(definitions):
        m=OriginalDocument();dm1=mode(index,width,height,600);dm2=mode(index+1,width+4,height+2,300) if reset_after is not None else b''
        title=(None if index%3==0 else '' if index%3==1 else 'synthetic-\u6587\u6863')
        title_bytes=b'' if title is None else (title+'\0').encode('utf-16le');m.mu.mem_write(0x200d0000,title_bytes or bytes(4))
        device,surface=m.enable(0,dm1);assert m.call(0x14c40,surface,0x200d0000 if title_bytes else 0,37)
        reset_return=None
        for page in range(pages):
            if reset_after==page:
                next_device,next_surface=m.enable(1,dm2);reset_return=m.call(0x15580,device,next_device)
                assert reset_return==(0 if not page else 1);m.call(0x154e0,device);device,surface=next_device,next_surface
                assert m.call(0x14c40,surface,0,0);width+=4;height+=2
            assert m.call(0x14b90,surface)
            stride=(width*3+3)&~3;n=stride*height;base=0x20100000;source=0x200e0000
            m.mu.mem_write(base,bytes((i*37+page*19+index*11)&255 for i in range(n)))
            m.mu.mem_write(source,bytes(64));m.mu.mem_write(source+16,struct.pack('<iiIIIiIIHH',width,height,n,base,base+stride*(height-1) if negative else base,-stride if negative else stride,1,5,0,1))
            m.mu.mem_write(0x200f0000,struct.pack('<4i',0,0,width,height));m.mu.mem_write(0x200f0100,bytes(8))
            assert m.call(0x13680,surface,source,0,0,0x200f0000,0x200f0100)
            assert m.call(0x14bd0,surface)
        assert m.call(0x14d50,surface,0);m.call(0x154e0,device);assert not m.live
        expected=b''.join(m.writes);(out/f'case-{index:02d}.zimf').write_bytes(expected)
        wire.extend(struct.pack('<8I',index,pages,negative,UINT if reset_after is None else reset_after,len(title_bytes),len(dm1),len(dm2),len(expected)))
        wire.extend(title_bytes+dm1+dm2+expected)
        records.append(dict(index=index,pages=pages,negative_stride=bool(negative),reset_after=reset_after,original_reset_return=reset_return,
            bytes=len(expected),sha256=hashlib.sha256(expected).hexdigest(),calls=m.calls,write_lengths=list(map(len,m.writes))))
    (out/'cases.bin').write_bytes(wire)
    result=dict(method='bounded-original-SD32-and-GC32-tag-instructions-with-explicit-heap-output-fixtures',images=m.images,cases=len(records),pages=sum(r['pages'] for r in records),bytes=len(wire),sha256=hashlib.sha256(wire).hexdigest(),records=records)
    (out/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='records'}))


UINT=0xffffffff
if __name__=='__main__':main()
