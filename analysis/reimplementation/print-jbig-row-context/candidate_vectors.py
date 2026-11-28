"""Independently decode the exact portable-core candidates used in WinPE."""
import argparse
import ctypes as C
import hashlib
import json
from pathlib import Path
import struct
import subprocess

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
class Bitmap(C.Structure):
    _fields_=[('data',C.c_void_p),('bytes',C.c_uint32),('width',C.c_uint32),('height',C.c_uint32),('stripe',C.c_uint32),('codec',C.c_uint32)]
class State(C.Structure):
    _fields_=[('states',C.c_ubyte*1024),('ltp',C.c_uint32),('tx',C.c_uint32),('two',C.c_uint32),('tp',C.c_uint32)]


def definitions():
    yield 256,9,4,92,0,0
    for options in (0,64,92):
        for w in (32,64,128,256):yield w,9,4,options,0,0
    for ex in (0,1):
        yield 128,9,4,92,8,ex;yield 128,9,4,92,-8,ex
        yield 256,9,4,92,8,ex;yield 7,9,4,92,0,ex
    yield 512,80,80,92,0,0
    for w in (64,128,256):yield w,9,4,64,0,0
    yield 32,9,4,92,0,0


def pixels(index,w,h):
    random=1136+(index-16 if index>=22 else index);stride=(w+7)//8;raw=bytearray(stride*h)
    for y in range(h):
        for x in range(stride):
            random=(random*1664525+1013904223)&0xffffffff;b=random>>24
            if x+1==stride and w%8:b&=255<<(8-w%8)&255
            raw[y*stride+x]=b
    if index>=22:raw[0]&=127
    return bytes(raw)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve();out.mkdir(exist_ok=False);commands=[]
    def run(label,cmd):
        cmd=list(map(str,cmd));r=subprocess.run(cmd,capture_output=True,timeout=90)
        (out/(label+'.stdout')).write_bytes(r.stdout);(out/(label+'.stderr')).write_bytes(r.stderr)
        commands.append(dict(label=label,argv=cmd,exit=r.returncode));(out/'commands.json').write_text(json.dumps(commands,indent=2)+'\n')
        assert not r.returncode,(label,r.stderr.decode(errors='replace'));return r.stdout
    core=out/'candidate-core.dylib'
    run('build-core',['cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-fno-builtin','-fPIC','-shared',ROOT/'driver_reimplementation/native/print_job.c','-o',core])
    ref=ROOT/'analysis/reference-source/jbigkit-2.2/jbigkit-2.2/libjbig';patched=ROOT/'analysis/reimplementation/print-atmove/reference-patched/jbig.c'
    assert hashlib.sha256(patched.read_bytes()).hexdigest()=='07bad9f69b0a3a656d0ba55869fe06e6aa4a6c9b279d2ed6ad12ebce6f53ece8'
    decoder=out/'public-decoder';run('build-decoder',['cc','-std=c11','-O2','-I'+str(ref),ROOT/'tools/print_jbig_decode_reference.c',patched,ref/'jbig_ar.c','-o',decoder])
    library=C.CDLL(str(core));fn=library.pj_encode_stripe
    fn.argtypes=[C.POINTER(Bitmap),C.c_void_p,C.c_uint32,C.c_uint32,C.POINTER(State),C.c_uint32,C.c_void_p,C.c_uint32,C.POINTER(C.c_uint32)];fn.restype=C.c_uint32
    records=[]
    for index,(w,h,l,opts,tx,ex) in enumerate(definitions()):
        raw=pixels(index,w,h);data=C.create_string_buffer(raw);b=Bitmap(C.addressof(data),len(raw),w,h,l,0);s=State();s.two=int(bool(opts&64));s.tp=int(bool(opts&8))
        header=struct.pack('>4B3I4B',0,0,1,0,w,h,l,16,0,3,opts);stream=bytearray(header);events=[dict(stage=0,bytes=20)]
        for first in range(0,h,l):
            rows=min(l,h-first);stage=1 if first+rows<=1 else 2
            if first==0 and tx<0:
                s.tx=-tx;stream.extend(struct.pack('>2BIBB',255,6,0,-tx,0));events.append(dict(stage=stage,bytes=8))
            encoded=C.create_string_buffer(65536);n=C.c_uint32()
            assert fn(C.byref(b),C.addressof(data)+first*((w+7)//8),first,rows,C.byref(s),0,encoded,65528,C.byref(n))==0
            body=encoded.raw[:n.value]
            if first==0 and tx>0:s.tx=tx;body+=struct.pack('>2BIBB',255,6,0,tx,0)
            stream.extend(body)
            events.extend(dict(stage=stage,bytes=len(body[i:i+4075])) for i in range(0,len(body),4075))
        events.append(dict(stage=3,bytes=0));wire=bytes(stream)
        result=subprocess.run([decoder],input=wire,capture_output=True,timeout=60)
        assert result.returncode==0 and not result.stderr and result.stdout==raw,(index,result.returncode,result.stderr)
        (out/f'case-{index:02d}.jbg').write_bytes(wire)
        records.append(dict(index=index,width=w,height=h,stripe=l,options=opts,tx=tx,extended=ex,bytes=len(wire),
                            SHA256=hashlib.sha256(wire).hexdigest(),pixel_SHA256=hashlib.sha256(raw).hexdigest(),events=events,decoded=True))
    result=dict(result='passed-independent-candidate-decode',cases=len(records),records=records)
    (out/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(result=result['result'],cases=len(records))))


if __name__=='__main__':main()
