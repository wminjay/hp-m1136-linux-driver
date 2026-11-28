"""Observe original GC streaming calls and validate the independent C exports."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import struct
import subprocess
import sys

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
sys.path.insert(0,str(HERE));sys.path.insert(0,str(ROOT))
from original_codec import Original,SHA


def pin(data):return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())


def pixels(w,h,pattern,seed):
    stride=((w+7)//8+3)&~3;compact=(w+7)//8;r=random.Random(seed);raw=bytearray(stride*h)
    for y in range(h):
        row=r.randbytes(compact) if pattern=='random' else bytes([0x55 if y%3 else 0xaa])*compact if pattern=='repeated' else bytes(compact)
        raw[y*stride:y*stride+compact]=row
        if w%8:raw[y*stride+compact-1]&=255<<(8-w%8)&255
    return bytes(raw),stride


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve();out.mkdir(exist_ok=False);commands=[]
    def run(label,cmd):
        cmd=list(map(str,cmd));r=subprocess.run(cmd,capture_output=True,timeout=180)
        (out/(label+'.stdout')).write_bytes(r.stdout);(out/(label+'.stderr')).write_bytes(r.stderr)
        commands.append(dict(label=label,argv=cmd,exit=r.returncode));(out/'commands.json').write_text(json.dumps(commands,indent=2)+'\n')
        assert not r.returncode,(label,r.returncode,r.stderr.decode(errors='replace')[:2000]);return r.stdout
    ref=ROOT/'analysis/reference-source/jbigkit-2.2/jbigkit-2.2/libjbig'
    patched=ROOT/'analysis/reimplementation/print-atmove/reference-patched/jbig.c'
    assert hashlib.sha256(patched.read_bytes()).hexdigest()=='07bad9f69b0a3a656d0ba55869fe06e6aa4a6c9b279d2ed6ad12ebce6f53ece8'
    decoder=out/'public-decoder'
    run('build-public-decoder',['cc','-std=c11','-O2','-I'+str(ref),ROOT/'tools/print_jbig_decode_reference.c',patched,ref/'jbig_ar.c','-o',decoder])
    cases=[];records=[];decoded=0
    def add(label,w=32,h=9,l=4,options=0x5c,mx=16,tx=0,pattern='random',batches=None,ex=False,simd=False,
            order=3,first=(0,0,1,0),my=0,raw_rows=None,accepted=True):
        nonlocal decoded
        if batches is None:batches=(1,2,h-3) if h>3 else (h,)
        rows=sum(n for n in batches if n<0x80000000)
        raw,stride=pixels(w,rows if raw_rows is None else raw_rows,pattern,len(cases)+1136) if w and w<=65535 else (b'',4)
        bih=struct.pack('>4B3I4BI',*first,w,h,l,mx,my,order,options,1)
        events=[];returns=[];calls=[];decode=None
        if accepted:
            original=Original(simd=simd);r=original.encode(bih if ex else bih[:20],raw,stride,batches,tx=tx,extended=ex)
            events=[dict(stage=0 if e['stage']=='start' else 0xffffffff if e['stage']=='end' else int(e['stage'].split('-')[1])+1,
                         is_null=int(e['null']),data=e['data']) for e in r['events']]
            returns=r['returns'][:-1];assert all(v==1 for v in returns) and r['returns'][-1]==0
            calls=original.calls
            # Complete images should decode; GC's positive-TX one-stripe
            # trailing ATMOVE is retained as an observed incomplete edge.
            result=subprocess.run([decoder],input=r['stream'],capture_output=True,timeout=60)
            compact=b''.join(raw[y*stride:y*stride+(w+7)//8] for y in range(rows))
            complete=rows==h and not (tx>0 and (l==0 or h<=l))
            if complete and result.returncode==0 and not result.stderr and result.stdout==compact:
                decoded+=1
            decode=dict(exit=result.returncode,complete_image=complete,pixels_equal=result.stdout==compact,stderr=result.stderr.decode(errors='replace'))
        cases.append((int(ex),tx&0xffffffff,stride,raw,batches,events,int(accepted),bih,returns))
        records.append(dict(index=len(cases)-1,label=label,original=accepted,MMX_feature_fixture=simd,
            width=w,height=h,stripe=l,options=options,mx=mx,tx=tx,writes=list(batches),extended=ex,
            input_pin=pin(raw),BIH_hex=bih.hex(),callbacks=[dict(stage=e['stage'],is_null=e['is_null'],**pin(e['data'])) for e in events],
            original_calls=calls,public_decode=decode))
    for w,h in ((32,1),(32,9),(64,9),(128,17),(256,33)):
        for options in (0x40,0x5c):
            for l in (1,7):add(f'geometry-{w}-{h}-{options}-{l}',w=w,h=h,l=l,options=options)
    for tx in (0,5,-5,8,-8,16,-16,23,-23):
        for options in (0x40,0x5c):add(f'fixed-TX-{tx}-{options}',w=256,h=33,l=16,tx=tx,mx=24,options=options)
    for simd in (False,True):
        for ex in (False,True):
            add(f'typical-{simd}-{ex}',w=128,h=33,l=7,pattern='white',simd=simd,ex=ex)
            add(f'repeated-{simd}-{ex}',w=128,h=33,l=7,pattern='repeated',simd=simd,ex=ex)
    for mx in (0,2,4,5,23,24,127,128,255):add(f'MX-normalization-{mx}',mx=mx,ex=True)
    for w in (256,512):
        for ex in (False,True):add(f'MMX-random-{w}-{ex}',w=w,h=33,l=7,simd=True,ex=ex)
    add('header-normalization',first=(9,8,7,6),my=255,order=255,options=0xdc,l=0,ex=True)
    add('default-stripe-large',w=64,h=130,l=0,batches=(2,125,3))
    add('4075-byte-callback-split',w=512,h=80,l=80,batches=(40,40))
    add('empty-writes',batches=(0,0xffffffff,1,0,8))
    add('end-with-no-rows',batches=())
    add('end-in-partial-first-stripe',batches=(1,2))
    add('end-in-partial-next-stripe',batches=(6,))
    add('positive-TX-trailing-marker',w=256,h=1,l=1,tx=8,batches=(1,))
    for label,kw in (('unsupported-three-line',dict(options=0)),('unsupported-SDRST',dict(options=0x60)),
                     ('invalid-TX-small',dict(tx=4)),('invalid-TX-over-MX',dict(tx=17)),
                     ('invalid-TX-intmin',dict(tx=-2147483648)),('invalid-width',dict(w=0)),
                     ('non-DWORD-width',dict(w=7)),('narrow-nonzero-TX',dict(w=128,tx=8))):
        add(label,accepted=False,**kw)
    fixture=out/'cases.bin'
    with fixture.open('wb') as f:
        f.write(b'JBA1'+struct.pack('>I',len(cases)))
        for ex,tx,stride,raw,batches,events,accepted,bih,returns in cases:
            f.write(struct.pack('>7I',ex,tx,stride,len(raw),len(batches),len(events),accepted));f.write(bih);f.write(raw)
            for i,rows in enumerate(batches):f.write(struct.pack('>2I',rows,returns[i] if accepted else 0))
            for e in events:f.write(struct.pack('>3I',e['stage'],e['is_null'],len(e['data'])));f.write(e['data'])
    (out/'original-observations.json').write_text(json.dumps(records,indent=2)+'\n')
    sources=[ROOT/'driver_reimplementation/native'/n for n in ('print_job.c','print_jbig_abi.c')]
    sources.extend(ROOT/n for n in ('test_print_jbig_cases.c','test_print_jbig_memory.c','test_print_jbig_native.c'))
    flags=['-std=c11','-Wall','-Wextra','-Werror','-fno-builtin','-I'+str(ROOT/'driver_reimplementation/native')]
    native={}
    for name,opt in (('optimized',['-O2']),('sanitized',['-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer'])):
        exe=out/('native-'+name);run('build-'+name,['cc',*flags,*opt,*sources,'-o',exe])
        native[name]=json.loads(run('run-'+name,[exe,fixture]))
    result=dict(result='passed',cases=len(cases),original_cases=sum(r['original'] for r in records),
        public_decoded_images=decoded,original_sha256=SHA,fixture_pin=pin(fixture.read_bytes()),native=native,
        source_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
        Windows_execution=False,real_USB=False,driver_complete=False)
    (out/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))


if __name__=='__main__':main()
