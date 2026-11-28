"""Compose original SDK geometry, full sharpening and acquired color math.

This deliberately does not claim execution of CImageEdits::Apply or Windows.
Geometry uses the acquired SDK buffer kernels. Sharpening uses the actual
ImageProcess conversion/filter/dither path. Saturation uses the acquired export
with row/clip/palette fixtures. Contrast uses the frozen acquired SDK LUTs.
Padding and canonical metadata follow the independent buffer API contract.
"""
from pathlib import Path
import datetime,gc,hashlib,importlib.util,json,random,secrets,struct,sys,time
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
SHARP=ROOT/'analysis/reimplementation/twain-sharpen'
sys.path.insert(0,str(SHARP))
from probe_image_process import Probe
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
SAT=module('pipeline_original_saturation',ROOT/'analysis/reimplementation/twain-saturation/verify_original.py')
GEO=module('pipeline_original_geometry',ROOT/'analysis/reimplementation/twain-orientation/original_pixels.py')
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
class Sharp(Probe):
    def __init__(self):super().__init__();self.arena=0x20100000
    def allocate(self,n,zero=False,runtime=False):
        assert 0<n<=0x80000;address=self.arena;self.arena+=(n+32+4095)&~4095;assert self.arena<0x201f0000
        (self.runtime_allocations if runtime else self.allocations)[address]=n;self.mu.mem_write(address,(bytes(n) if zero else b'\xa5'*n)+b'\xa5'*32);return address
class Components:
    def __init__(self):
        self.saturation=SAT.Original();self.geometry=GEO.Original();self.cache={};self.sharp_calls=0;self.geo_calls=0
        folder=ROOT/'analysis/reimplementation/scan-contrast';meta=json.loads((folder/'lut-cases.json').read_bytes());raw=(folder/'original-luts.bin').read_bytes();self.curves={0:bytes(range(256))}
        for value in (-1000,-683,683,1000):
            row=meta[value+1000];assert row['contrast']==value and row['entries']==256;self.curves[value]=bytes(struct.unpack('<256I',raw[row['offset']:row['offset']+1024]))
    def sharp(self,raw,w,h,bits,palette,value):
        key=raw,w,h,bits,palette,value
        if key not in self.cache:
            m=Sharp();source=raw if bits!=24 else b''.join(raw[i:i+3][::-1] for i in range(0,len(raw),3))
            observed=m.frame(source,w,h,bits,palette,value,1);gold=bytes.fromhex(observed['pixels']);self.cache[key]=gold if bits!=24 else b''.join(gold[i:i+3][::-1] for i in range(0,len(gold),3));self.sharp_calls+=1
        return self.cache[key]
    def apply(self,raw,w,h,pixel,palette,records):
        bits=1 if pixel==0 else 24 if pixel==2 else 8;dpi=[150,300];geometry=False
        for kind,value in records:
            if kind==1 or (kind==5 and value):
                turn=4 if kind==1 else (value//9000)%4
                raw=self.geometry.frame(raw,w,h,pixel,turn);self.geo_calls+=1;geometry=True
                if turn&1:w,h=h,w;dpi.reverse()
            elif kind==3 and value:raw=self.sharp(raw,w,h,bits,palette,value)
            elif kind==4 and value:
                table=self.curves[value]
                if pixel==2:raw=bytes(table[v] for v in raw)
                else:palette=bytes(table[v] if i%4<3 else v for i,v in enumerate(palette))
            elif kind==10:
                if pixel==2:raw=self.saturation.apply(raw,value,'rgb')
                else:palette=self.saturation.apply(palette,value,'palette')
        return raw,w,h,palette,dpi,geometry
def main():
    start=time.monotonic();work=HERE/('reference-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    dependencies=[Path(__file__),SHARP/'probe_image_process.py',SHARP/'verify_image.py',ROOT/'analysis/reimplementation/twain-saturation/verify_original.py',ROOT/'analysis/reimplementation/twain-orientation/original_pixels.py',ROOT/'analysis/reimplementation/scan-contrast/lut-cases.json',ROOT/'analysis/reimplementation/scan-contrast/original-luts.bin',SHARP/'indexed-cases.json']
    dependencies += [ROOT/('extracted/support/'+name) for name in ('ltimgefx15u.dll','Ltimgutl15u.dll','Ltkrn15u.dll','ltimgclr15u.dll')]
    pins={str(p.relative_to(ROOT)):pin(p.read_bytes()) for p in dependencies};model=Components();rng=random.Random(0x1136e50)
    old=json.loads((SHARP/'indexed-cases.json').read_bytes());families={r['family']:(r['pixel'],bytes.fromhex(r['palette'])) for r in old};families['rgb']=(2,b'')
    sequences=[[],[(1,0)],[(5,9000),(3,683)],[(3,683),(5,9000)],[(4,683),(3,-683),(10,0)],[(10,683),(1,1),(3,1000),(4,-683),(5,-9000)],[(3,-1000),(1,1),(10,-37),(3,683)],[(5,-18000),(3,683),(5,9000),(3,-1000),(5,9000)],[(5,18000),(5,-18000),(1,1),(1,0)],[(4,1000),(10,-1000),(3,1000)],[(3,0),(4,0),(5,0),(10,0)],[(0,1),(2,683),(7,-683),(8,1000),(9,-1000),(6,100),(1,1),(3,-683),(4,-683)]]
    cases=[];vectors=bytearray();completed=0;planned=len(families)*2*len(sequences)
    try:
        for family,(pixel,palette) in families.items():
            bits=1 if pixel==0 else 24 if pixel==2 else 8
            for w,h in ((1,4),(9,4)):
                packed=(w*bits+7)//8
                source=bytes(rng.randrange(256) if pixel in (0,2) else rng.randrange(len(palette)//4) for _ in range(packed*h))
                for sequence,records in enumerate(sequences):
                    out,ow,oh,colors,dpi,geometry=model.apply(source,w,h,pixel,palette,records);line=(ow*bits+7)//8
                    for padding in (0,1,3):
                        stride=packed+padding;raw=b''.join(source[y*packed:(y+1)*packed]+bytes((0xe7+y+j)&255 for j in range(padding)) for y in range(h))
                        os=((line+3)&~3) if pixel==0 and geometry else line if geometry else stride
                        result=b''.join(out[y*line:(y+1)*line]+(bytes(os-line) if geometry else raw[y*stride+packed:(y+1)*stride]) for y in range(oh))
                        gold=struct.pack('<8I',ow,oh,pixel,os,*dpi,len(colors)//4,len(result))+colors+result
                        cases.append(dict(family=family,sequence=sequence,w=w,h=h,pixel=pixel,stride=stride,x_dpi=150,y_dpi=300,input=raw.hex(),palette=palette.hex(),records=records,offset=len(vectors),**pin(gold)));vectors.extend(gold)
                    completed+=1
                    if completed%24==0:gc.collect();print(json.dumps(dict(completed=completed,total=planned,sharp_calls=model.sharp_calls,seconds=round(time.monotonic()-start,2))),flush=True)
        assert all(pin((ROOT/n).read_bytes())==p for n,p in pins.items())
        (HERE/'pipeline-cases.json').write_text(json.dumps(cases,indent=2)+'\n');(HERE/'original-pipeline-vectors.bin').write_bytes(vectors)
        result=dict(result='ACQUIRED-original-components-ordered-gold',families=len(families),profiles=completed,cases=len(cases),sharp_calls=model.sharp_calls,geometry_calls=model.geo_calls,saturation_calls=model.saturation.calls,vectors=pin(vectors),source_pins=pins,whole_original_Apply_executed=False,whole_SDK_ABI_verified=False,Windows_execution=False,USB_opened=False,driver_complete=False,seconds=time.monotonic()-start)
        (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='source_pins'},indent=2));print(str(work))
    except Exception as e:
        (work/'failure.json').write_text(json.dumps(dict(result='FAIL-reference',completed=completed,planned=planned,exception=str(e)),indent=2)+'\n');raise
if __name__=='__main__':main()
