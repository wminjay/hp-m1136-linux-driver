"""Vary only synthetic allocator fill and observe reads before codec writes."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
from candidate_vectors import definitions,pixels
from original64 import Original64


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve();out.mkdir(exist_ok=False);definitions_=list(definitions());records=[]
    for index in (1,5,6,9,14,16,18,20,22,23,24,25):
        w,h,l,opts,tx,ex=definitions_[index];compact=(w+7)//8;stride=(compact+3)&~3;raw=pixels(index,w,h)
        source=b''.join(raw[y*compact:(y+1)*compact]+bytes(stride-compact) for y in range(h))
        header=struct.pack('>4B3I4B',0,0,1,0,w,h,l,16,0,3,opts)+b'\1\0\0\0';variants=[]
        for fill in (0xcd,0):
            model=Original64(True,fill,True);r=model.encode(header,source,stride,(1,h-1),tx,ex)
            variants.append(dict(fill=fill,bytes=len(r['stream']),SHA256=hashlib.sha256(r['stream']).hexdigest(),
                heap_read_before_write_count=len(model.unwritten_reads),heap_read_before_write_first=model.unwritten_reads[:12],
                input_overread_count=len(model.input_overreads),input_overread_first=model.input_overreads[:12],
                first_arithmetic=model.arithmetic))
        row=dict(index=index,pixel_SHA256=hashlib.sha256(raw).hexdigest(),allocator_fill_changes_stream=variants[0]['SHA256']!=variants[1]['SHA256'],variants=variants)
        records.append(row);print(json.dumps(dict(index=index,fill_sensitive=row['allocator_fill_changes_stream'],unwritten_reads=variants[0]['heap_read_before_write_count'],input_overreads=variants[0]['input_overread_count'])),flush=True)
    (out/'validation.json').write_text(json.dumps(dict(records=records,original_code_patched=False),indent=2)+'\n')


if __name__=='__main__':main()
