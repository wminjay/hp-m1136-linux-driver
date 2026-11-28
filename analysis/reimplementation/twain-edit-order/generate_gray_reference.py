"""Freeze Gray8 transfer bytes from actual palette/resize/rotation kernels.
Unchanged BW/RGB/MEMORY regressions retain their earlier acquired vectors.
Manual DIB/BMP packaging follows the existing bounded encoder contract;
whole original Apply and Windows execution are not claimed.
"""
from pathlib import Path
import hashlib,itertools,json,re,struct,time
from verify_colors import module,old,pin
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
frame=module('gray_reference_frame',HERE.parent/'indexed-frame/original_frame.py')
orientation=module('gray_reference_orientation',HERE.parent/'twain-orientation/original_pixels.py')
def fnv(raw):
    h=14695981039346656037
    for v in raw:h=((h^v)*1099511628211)&0xffffffffffffffff
    return h
def flat(values,shape):
    if len(shape)==1:return list(values)
    n=1
    for x in shape[1:]:n*=x
    return [flat(values[i*n:(i+1)*n],shape[1:]) for i in range(shape[0])]
def initializer(value):return '{'+','.join(initializer(v) if isinstance(v,list) else 'UINT64_C(0x%016x)'%v for v in value)+'}'
def main():
    start=time.monotonic();meta=json.loads((HERE/'original-gray-bitmap-results.json').read_bytes());bank=(HERE/'original-gray-bitmap-palettes.bin').read_bytes();assert pin(bank)==dict(bytes=meta['bytes'],sha256=meta['sha256']) and meta['cases']==4002
    luts=(HERE.parent/'twain-brightness/original-sdk-luts.bin').read_bytes();assert hashlib.sha256(luts).hexdigest()=='41c7e5a6e4f228088b59cb63700fd60a6767ec55359b814a93d424d336a86bbe'
    def palette(b,inv):offset=(inv*2001+b+1000)*1024;return bank[offset:offset+1024]
    lut_meta=json.loads((HERE.parent/'scan-contrast/lut-cases.json').read_bytes());lut_raw=(HERE.parent/'scan-contrast/original-luts.bin').read_bytes();curves={}
    for c in (1000,-683):
        row=lut_meta[c+1000];assert row['contrast']==c and row['entries']==256;curves[c]=struct.unpack('<256I',lut_raw[row['offset']:row['offset']+1024])
    resize=frame.Resizer();turn=orientation.Original();ds=old.brightness.Arithmetic('extracted/catalog/English/ScanDriver/M1130.ds',[(0x100233e0,0x1002342c),(0x1003a920,0x1003a9cb)])
    def prepare(raw,b,inv,xfer,factor,c):
        pal=palette(0 if xfer==2 else b,inv)
        if xfer==2:
            offset=ds.interpolate(b,-128,128,0x27f);raw=bytes(max(0,min(255,v+offset)) for v in raw)
        if factor!=1:raw=resize.frame(raw,3,2,3*factor,2*factor,pal)
        if c:pal=bytes(curves[c][v] if i%4<3 else v for i,v in enumerate(pal))
        return raw,pal
    def rgb(data,pal):return bytes(v for index in data for v in pal[4*index:4*index+3][::-1])
    before=HERE/'gray-palette-before';high_flat=[int(x,16) for x in re.findall(r'UINT64_C\(0x([0-9a-f]{16})\)',(before/'test_capture_high_dpi_vectors.h').read_text())];contrast_flat=[int(x,16) for x in re.findall(r'UINT64_C\(0x([0-9a-f]{16})\)',(before/'test_capture_contrast_vectors.h').read_text())];assert len(high_flat)==108 and len(contrast_flat)==270;high=flat(high_flat,[3,4,3,3]);contrast=flat(contrast_flat,[3,5,3,3,2]);changed=[]
    for index,dpi in enumerate((150,2400,4800,9600,19200)):
        factor=1 if dpi==150 else dpi//1200
        for xfer,bi in itertools.product((0,1),range(3)):
            brightness=(0,500,-1000)[bi];data,pal=prepare(b'abcdef',brightness,0,xfer,factor,0);canonical=rgb(data,pal)
            if index:
                previous=high[1][index-1][xfer][bi];high[1][index-1][xfer][bi]=fnv(canonical)
                if previous!=fnv(canonical):changed.append(dict(kind='high',dpi=dpi,xfer=xfer,brightness=brightness))
            for ci,c in enumerate((1000,-683)):
                mapped=bytes(curves[c][v] for v in canonical);previous=contrast[1][index][xfer][bi][ci];contrast[1][index][xfer][bi][ci]=fnv(mapped)
                if previous!=fnv(mapped):changed.append(dict(kind='contrast',dpi=dpi,xfer=xfer,brightness=brightness,contrast=c))
    headers=['/* Acquired resize vectors; Gray Native/FILE uses actual SDK palette remap. */','#ifndef M1136_CAPTURE_HIGH_DPI_VECTORS_H','#define M1136_CAPTURE_HIGH_DPI_VECTORS_H','static const unsigned char gray_brightness_levels[3][256]={']
    for b in (0,500,-1000):headers.append(' {'+','.join(map(str,luts[(b+1000)*256:(b+1001)*256]))+'},')
    headers+=['};','static const uint64_t high_vectors[3][4][3][3]=\n'+initializer(high)+';','#endif',''];(ROOT/'test_capture_high_dpi_vectors.h').write_text('\n'.join(headers))
    text=(before/'test_capture_contrast_vectors.h').read_text();prefix=text[:text.index('static const uint64_t contrast_vectors')];prefix=prefix.replace('Frozen post-scale contrast composition; see twain-edit-palette evidence.','Acquired post-scale contrast; Gray Native/FILE brightness uses palette remap.');(ROOT/'test_capture_contrast_vectors.h').write_text(prefix+'static const uint64_t contrast_vectors[3][5][3][3][2]=\n'+initializer(contrast)+';\n#endif\n')
    records=[];wire=bytearray();source=bytes([0,126,128,255,129,254]);cache=bytes(v for i in range(256) for v in (i,)*3)
    for xfer,high,inv,level in itertools.product(range(3),range(2),range(2),range(6)):
        b=(0,-1000,-37,1,500,1000)[level];c=-683 if level in (2,4) else 0;flag=(0,1,5)[level%3];factor=16 if high else 1;data,pal=prepare(source,b,inv,xfer,factor,c);data=turn.frame(data,3*factor,2*factor,3,flag);w,h=(2*factor,3*factor) if flag&1 else (3*factor,2*factor);dpi=19200 if high else 150;ppm=(dpi*10000+127)//254
        if xfer==2:
            stride=(w+3)&~3;payload=b''.join(data[y*w:y*w+w]+b'\xa5'*(stride-w) for y in range(h))
        else:
            stride=((w if xfer==0 else 3*w)+3)&~3;pixels=data if xfer==0 else bytes(v for index in data for v in pal[4*index:4*index+3]);logical=w if xfer==0 else w*3;rows=b''.join(pixels[y*logical:y*logical+logical]+bytes(stride-logical) for y in range(h-1,-1,-1));header=struct.pack('<IiiHHIIiiII',40,w,h,1,8 if xfer==0 else 24,0,len(rows),ppm,ppm,256 if xfer==0 else 0,0);payload=header+(pal if xfer==0 else b'')+rows
            if xfer==1:payload=b'BM'+struct.pack('<IHHI',len(payload)+14,0,0,54)+payload
        gold=struct.pack('<8I',0x3144524f,w,h,1,flag,xfer,stride,len(payload))+cache+payload;records.append(dict(case=f'graypal-{xfer}-{high}-{inv}-{level}',brightness=b,contrast=c,invert=inv,xfer=xfer,high=high,orientation=flag,width=w,height=h,input=source.hex(),offset=len(wire),**pin(gold),private_indices=pin(data),private_palette=pin(pal),display_RGB=pin(rgb(data,pal))));wire.extend(gold)
    (HERE/'gray-palette-cases.json').write_text(json.dumps(records,indent=2)+'\n');(HERE/'original-gray-palette-vectors.bin').write_bytes(wire);result=dict(result='PASS-gray-palette-original-components-and-transfer-byte-reference',cases=len(records),vectors=pin(wire),changed_prior_RGB_vectors=changed,all_BW_RGB_and_MEMORY_vectors_retained=True,raw_indices_and_palettes_checked=True,actual_bitmap_palette_resize_and_orientation_instructions=True,DIB_BMP_packaging='existing encoder contract, not whole original native transfer',whole_original_Apply_executed=False,Windows_execution=False,USB_opened=False,driver_complete=False,seconds=time.monotonic()-start);(HERE/'gray-reference-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
