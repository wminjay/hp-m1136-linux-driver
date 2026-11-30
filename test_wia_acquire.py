"""Actual WIA/service/stream and USB/ASP chain; independent synthetic decoding."""
from pathlib import Path
import shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent

def spec(fmt='bmp',mode='gray',rotation=0,width=3,height=2,x=0,y=0,extent=None,dpi=150,threshold=100):
    return dict(format=fmt,mode=mode,rotation=rotation,width=width,height=height,x=x,y=y,extent=extent or (width,height),dpi=dpi,threshold=threshold)

OUTPUTS=dict(gray=spec(),color=spec(mode='color'),mono=spec(mode='mono'),crop=spec(x=1,extent=(2,2)),depth=spec())
OUTPUTS['cancel-active-rescan']=spec()
OUTPUTS['skip-item-rescan']=spec()
for fmt,modes in (('bmp',('gray','color','mono')),('raw',('gray','color','bgr','mono'))):
    for mode in modes:
        for rotation in range(4):OUTPUTS[f'{fmt}-{mode}-r{rotation}']=spec(fmt,mode,rotation)
for fmt in ('bmp','raw'):
    OUTPUTS[fmt+'-crop-rotate']=spec(fmt,rotation=1,x=1,y=1,extent=(2,1))
    OUTPUTS[fmt+'-tall-rotate']=spec(fmt,'color',1,1,6000,dpi=600)
    OUTPUTS[fmt+'-mono9']=spec(fmt,'mono',width=9,threshold=105)
for case in ('brightness','contrast','tone-limits','tone-limits-reverse','tone-int32'):OUTPUTS[case]=spec()
OUTPUTS['tone-raw-color']=spec('raw','color',rotation=1)
OUTPUTS['tone-bmp-mono']=spec('bmp','mono',width=9,threshold=105)
OUTPUTS['bmp-edge-75']=spec(width=1,height=3,y=2,extent=(1,1),dpi=75)
OUTPUTS['raw-edge-150']=spec('raw',width=3,height=1,x=2,extent=(1,1))
OUTPUTS['bmp-axis-75x150']=dict(spec(width=6,height=3,extent=(2,2)),
                               resolutions=(75,150),columns=(3,5),lines=(1,2))
OUTPUTS['raw-axis-300x200-rotate']=dict(spec('raw','color',rotation=1,width=6,height=3,extent=(3,2)),
                                       resolutions=(200,300),columns=(2,3,4),lines=(0,2))
OUTPUTS['raw-item-depth-one']=spec('raw','mono')
OUTPUTS['raw-item-depth-eight']=spec('raw')
FAULTS=('rotation','negative-rotation','compression','raw-color-type','bmp-raw-type','threshold','resolution','invalid-roi','format','feeder','bad-variant','brightness-variant','contrast-variant','read-false','next-false','next-fail','busy','query-fail','clear-fail','dirty-query','dirty-stream','cancel','callback-fail','cancel-output','output-callback-fail','short-write','write-fail','pending','missing-row','upload','uninitialized','invalid',*[f'alloc-{i}' for i in range(1,7)],*[f'free-{i}' for i in range(1,7)],*[f'service-{i}' for i in range(1,8)])
CASES=(*OUTPUTS,'crop-short-cover','axis-short-cover','abort-racing-cancel','abort-racing-callback-failure',
       'cancel-after-scan-end','cancel-reply-pending','next-unknown','query-unknown','callback-unknown',
       'dirty-skip','dirty-query-unknown','raw-item-depth-invalid','raw-item-depth-error',
       'raw-item-depth-unavailable',*FAULTS)
STEMS=('wia_properties','wia_acquire','wia_acquire_win32','scanner_acquire','scanner_usb_win32','scanner_capture_port_win32')

class Acquire(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-wia-stream-') as tmp:
            native=ROOT/'driver_reimplementation/native';binary=Path(tmp)/'test'
            args=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DWA_TEST_API','-DSW_TEST_API','-I'+str(native),*flags,*[str(native/(s+'.c')) for s in STEMS],str(ROOT/'test_wia_acquire.c'),'-o',str(binary)]
            r=subprocess.run(args,capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode())
            exported={}
            for case in CASES:
                with self.subTest(case=case):
                    output=Path(tmp)/(case+'.bin');args=[str(binary),case,*([str(output)] if case in OUTPUTS else [])]
                    r=subprocess.run(args,capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertEqual(r.stdout,(case+' WIA stream acquisition passed; synthetic API only\n').encode());self.assertFalse(r.stderr)
                    if case in OUTPUTS:
                        data=output.read_bytes();self.decode(data,case);exported[case]=data
            for case in ('brightness','contrast','tone-limits','tone-limits-reverse','tone-int32'):
                self.assertEqual(exported[case],exported['gray'])
            self.assertEqual(exported['tone-raw-color'],exported['raw-color-r1'])
            self.assertEqual(exported['tone-bmp-mono'],exported['bmp-mono9'])
            self.assertEqual(exported['raw-item-depth-one'],exported['raw-mono-r0'])
            self.assertEqual(exported['raw-item-depth-eight'],exported['raw-gray-r0'])

    def decode(self,b,case):
        s=OUTPUTS[case];raw=s['format']=='raw';color=s['mode'] in ('color','bgr');bits=24 if color else 1 if s['mode']=='mono' else 8
        channels=3 if color else 1
        resolution=s.get('resolutions',(s['dpi'],s['dpi']))
        if raw:
            tag,version,header,xres,yres,width,height,stride,depth,nchannels,datatype,channel_bits,compression,photo,order,offset,size,palette_offset,palette_size=struct.unpack_from('<4s10I8s7I',b)
            self.assertEqual((tag,version,header),(b'WRAW',0x10000,80));self.assertEqual((xres,yres),resolution)
            self.assertEqual((depth,nchannels,datatype),(bits,channels,{'gray':2,'mono':2,'color':6,'bgr':7}[s['mode']]))
            self.assertEqual(channel_bits,bytes([bits//channels]*channels+[0]*(8-channels)))
            self.assertEqual((compression,photo,order,offset,palette_offset,palette_size),(0,0,1,80,0,0));self.assertEqual(size,len(b)-offset)
        else:
            self.assertEqual(b[:2],b'BM');size,=struct.unpack_from('<I',b,2);offset,=struct.unpack_from('<I',b,10)
            dib,width,height,planes,depth,compression,pixel_size,xppm,yppm,colors,important=struct.unpack_from('<IiiHHIIiiII',b,14)
            stride=((width*depth+31)//32)*4
            self.assertEqual(size,len(b));self.assertEqual(b[6:10],bytes(4));self.assertEqual((dib,planes,depth,compression,important),(40,1,bits,0,0))
            self.assertEqual((xppm,yppm),tuple((dpi*10000+127)//254 for dpi in resolution));self.assertEqual(pixel_size,stride*height)
            count=256 if bits==8 else 2 if bits==1 else 0
            self.assertEqual((colors,offset),(count,54+4*count))
            for i in range(count):
                value=i if bits==8 else i*255;self.assertEqual(b[54+4*i:58+4*i],bytes((value,value,value,0)))
        expected_width,expected_height=s['extent']
        if s['rotation']%2:expected_width,expected_height=expected_height,expected_width
        self.assertEqual((width,height),(expected_width,expected_height));self.assertEqual(stride,((width*bits+31)//32)*4);self.assertEqual(len(b),offset+stride*height)
        pixels=[]
        for y in range(height):
            line=y if raw else height-1-y;row=b[offset+line*stride:offset+(line+1)*stride];decoded=[]
            for x in range(width):
                if bits==24:
                    rgb=tuple(row[3*x:3*x+3]);decoded.append(rgb if raw and s['mode']=='color' else rgb[::-1])
                else:
                    value=row[x] if bits==8 else 255*((row[x//8]>>(7-x%8))&1);decoded.append((value,)*3)
            used=(width*bits+7)//8;self.assertEqual(row[used:],bytes(stride-used))
            if bits==1 and width%8:self.assertEqual(row[used-1]&((1<<(8-width%8))-1),0)
            pixels.append(decoded)
        # Build source rows, then select and transpose/reverse whole lists.
        # This does not use the C encoder's inverse-coordinate map.
        source=[]
        for y in range(s['height']):
            row=[]
            for x in range(s['width']):
                base=97+(y*s['width']+x)*channels
                rgb=tuple((base+c)%251 for c in range(channels)) if color else ((base%251),)*3
                if bits==1:rgb=(255 if rgb[0]>=s['threshold'] else 0,)*3
                row.append(rgb)
            source.append(row)
        w,h=s['extent']
        if 'columns' in s:
            expected=[[source[row][column] for column in s['columns']] for row in s['lines']]
        else:
            expected=[row[s['x']:s['x']+w] for row in source[s['y']:s['y']+h]]
        for _ in range(s['rotation']):expected=[list(row) for row in zip(*expected)][::-1]
        self.assertEqual(pixels,expected)

    def test_optimized(self):self.check(['-O2'])
    def test_asan_ubsan(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
