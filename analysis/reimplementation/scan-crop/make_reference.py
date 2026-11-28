"""Original packed/gray/RGB/index crop pixels and receiver rectangle vectors."""
from pathlib import Path
import hashlib,importlib.util,json,random,struct,time
from original_pixels import Crop
from original_receiver import Receiver
HERE=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('crop_DS_base',HERE.parent/'twain-layout-roi/original_roi.py');ds=importlib.util.module_from_spec(s);s.loader.exec_module(ds)
from unicorn import x86_const as X
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def source(w,h,pixel,seed):
    row=(w*(1,8,24,8)[pixel]+7)//8
    return bytes((x*37+y*79+seed*13+11)&255 for y in range(h) for x in range(row))
class DSCrop(ds.Original):
    def __init__(self):self.sdk=Crop();self.sdk_result=None;super().__init__()
    def hook(self,m,a,n,context):
        if self.mode=='crop' and a==0x30000900:
            sp=m.reg_read(X.UC_X86_REG_ESP);p=struct.unpack('<I',m.mem_read(sp+4,4))[0];self.trim=tuple(struct.unpack('<4i',m.mem_read(p,16)))
            self.sdk_result=self.sdk.trim(self.source,self.width,self.height,self.pixel,self.trim);self.returned(self.sdk_result[0]['result'],4);return
        super().hook(m,a,n,context)
def main():
    start=time.monotonic();o=Crop();rows=[];data=bytearray();rng=random.Random(0x1136c0);events={}
    def crop(w,h,pixel,rect,seed,mode=0,dpi=150):
        raw=source(w,h,pixel,seed);result,out,shape,counts=o.trim(raw,w,h,pixel,rect)
        sdk=result['result'];cc=0 if sdk==1 else 2 if sdk==-1 else 1
        if not cc:
            cw,ch,_,_=shape;stride=((cw+7)//8+3)&~3 if pixel==0 else cw*(3 if pixel==2 else 1)
            x,y,clipw,cliph=result['copy_rectangle'];clipped=(x,y,x+clipw,y+cliph)
            plan=struct.pack('<8i5I',*rect,*clipped,cw,ch,stride,stride*ch,int(tuple(rect)!=(0,0,w,h)))
        else:plan=b'\xa5'*52;out=b''
        expected=struct.pack('<I',cc)+plan+out
        rows.append(dict(width=w,height=h,pixel=pixel,rect=rect,seed=seed,mode=mode,dpi=dpi,sdk_result=sdk,offset=len(data),**pin(expected)));data.extend(expected)
        for key,value in counts.items():events[key]=events.get(key,0)+value
    for pixel in range(4):
        for w in (1,7,8,9,15,16,17,31,32,33,67):
            for h in (1,3,7):
                rects=((0,0,w,h),(0,0,w+3,h+3),(1,0,w,h),(max(0,w-7),0,w,h),(0,1,w,h),(1,1,min(w,9),min(h,5)),(-1,0,w,h),(0,-1,w,h),(w,0,w+1,h),(0,h,w,h+1),(2,1,1,2),(0,0,0,h),(0,0,w,0))
                for rect in rects:crop(w,h,pixel,rect,len(rows))
        for i in range(128):
            w,h=rng.randrange(1,68),rng.randrange(1,24);l,t=rng.randrange(-2,w+2),rng.randrange(-2,h+2);r,b=rng.randrange(l,w+4),rng.randrange(t,h+4);crop(w,h,pixel,(l,t,r,b),i+900)
        crop(1296,9,pixel,(11,0,1286,9),1136)
        crop(5,1760,pixel,(0,0,5,1754),1137)
        crop(1296,1754,pixel,(11,0,1286,1754),1138)
    (HERE/'pixel-cases.json').write_text(json.dumps(rows,separators=(',',':'))+'\n');(HERE/'original-pixel-vectors.bin').write_bytes(data)
    receiver=Receiver();rrows=[];rdata=bytearray()
    defaults=((0,0,8500,11690),(1000,2000,3000,5000),(0,0,1000,1000),(-9,-1,8509,11700),(1,2,0,1))
    for w in (1,3,5,17,1275,1296,2550,2592,5100,65535):
        for h in (1,2,7,1754,1760,3507,65535):
            for dpi in (75,150,300,1200,19200):
                for default in defaults:
                    allocated=h+5 if h<65530 and len(rrows)%2 else h
                    result=receiver.end_page(w,allocated,h,dpi,default);raw=struct.pack('<4i',*result['region']);rrows.append(dict(width=w,height=allocated,rows=h,dpi=dpi,default=default,height_trim=result['height_trim'],offset=len(rdata),**pin(raw)));rdata.extend(raw)
    (HERE/'receiver-cases.json').write_text(json.dumps(rrows,separators=(',',':'))+'\n');(HERE/'original-receiver-vectors.bin').write_bytes(rdata)
    linked=DSCrop();mrows=[];mdata=bytearray()
    for pixel in range(4):
        for dpi in (75,150,300,1200,19200):
            for w,h in ((7,5),(17,9)):
                mw,mh=w*1000/dpi,h*1000/dpi
                rects=((0,0,int(mw),int(mh)),(-1,0,int(mw)+10,int(mh)+10),(0,-9,int(mw),int(mh)),(1,1,int(mw)+5,int(mh)+5),(0,0,0,10),(0,0,10,0),(-10,-11,100,200),(10,20,100,200),(0,0,8500,11690))
                for rect in rects:
                    linked.source=source(w,h,pixel,len(mrows));linked.pixel=pixel;linked.sdk_result=None;linked.sdk.pixels.dpi=dpi
                    result=linked.crop(rect,w,h,dpi);cc=result['condition'] if not result['accepted'] else 0;out=b''
                    if not cc:
                        if linked.sdk_result is None:cw,ch=w,h;out=linked.source;clip=(0,0,w,h)
                        else:
                            sdk,out,shape,counts=linked.sdk_result;cw,ch=shape[:2];x,y,clipw,cliph=sdk['copy_rectangle'];clip=(x,y,x+clipw,y+cliph)
                        stride=((cw+7)//8+3)&~3 if pixel==0 else cw*(3 if pixel==2 else 1)
                        plan=struct.pack('<8i5I',*result['rect'],*clip,cw,ch,stride,stride*ch,int(tuple(result['rect'])!=(0,0,w,h)))
                    else:plan=b'\xa5'*52
                    raw=struct.pack('<I',cc)+plan+out;mrows.append(dict(width=w,height=h,pixel=pixel,rect=rect,seed=len(mrows),mode=1,dpi=dpi,DS_result=result,offset=len(mdata),**pin(raw)));mdata.extend(raw)
    (HERE/'mils-cases.json').write_text(json.dumps(mrows,separators=(',',':'))+'\n');(HERE/'original-mils-vectors.bin').write_bytes(mdata)
    result=dict(result='PASS-original-crop-pixels-and-receiver-selection-lifecycle',pixel_cases=len(rows),receiver_cases=len(rrows),mils_cases=len(mrows),pixel=pin(data),receiver=pin(rdata),mils=pin(mdata),instruction_events=events,kernel_sha256=o.pixels.sha,wrapper_sha256=o.wrapper.sha,DS_sha256=linked.sha,original_row_address_copy_loop_and_packed_bit_shift_executed=True,resident_allocation_release_CRT_memory_TLS_and_dictionary_are_fixtures=True,original_full_SDK_allocator_and_ABI_verified=False,Windows_execution=False,USB_opened=False,seconds=time.monotonic()-start,driver_complete=False)
    (HERE/'reference.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2),flush=True)
if __name__=='__main__':main()
