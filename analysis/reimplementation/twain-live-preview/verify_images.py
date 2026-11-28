"""Compare current preview images to acquired component and resize kernels."""
from pathlib import Path
import hashlib,importlib.util,io,json,runpy,struct,subprocess,time
from PIL import Image
from verify_original import brightness,contrast
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
resize_module=module('live_preview_original_resize',HERE.parent/'scan-shrink-preview/original_model.py')
orientation_module=module('live_preview_original_orientation',HERE.parent/'twain-orientation/original_pixels.py')
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def dib(raw):
 count=struct.unpack_from('<I',raw,32)[0];return Image.open(io.BytesIO(b'BM'+struct.pack('<IHHI',14+len(raw),0,0,54+4*count)+raw)).convert('RGB')
def main():
 start=time.monotonic();host=json.loads((HERE/'host/result.json').read_bytes());binary=HERE/'host/bound-O2';assert pin(binary.read_bytes())==host['binary'];work=HERE/'images';work.mkdir(mode=0o700);test=runpy.run_path(str(ROOT/'test_capture_win32.py'));resize=resize_module.Shrink();orient=orientation_module.Original();contrast.mp.mp.dps=100;curve=contrast.Original()
 sdk=brightness.Arithmetic('extracted/support/Ltimgutl15u.dll',[(0x1000ee40,0x1000ef19)]);ds=brightness.Arithmetic('extracted/catalog/English/ScanDriver/M1130.ds',[(0x100233e0,0x1002342c),(0x1003a920,0x1003a9cb)])
 values=(37,-37,1000,0);levels=(683,-683,0,0);luts={b:sdk.lut(b) for b in values};memory={b:ds.interpolate(b,-128,128,0x27f) for b in values};threshold={b:255-ds.interpolate(b,0,255,0x27f) for b in values};tables={c:struct.unpack('<256I',curve.table(c,256)) for c in levels};rows=[];gold_wire=bytearray()
 def run(name,args):
  r=subprocess.run([str(binary),*args],capture_output=True,timeout=30)
  for ext in ('stdout','stderr'):(work/(name+'.'+ext)).write_bytes(getattr(r,ext))
  assert not r.returncode and not r.stderr,(name,r.returncode,r.stderr.decode());return r.stdout
 def expected(target,flag,b,c,old_bw=False):
  source=(b'abcdef' if old_bw else b'\x7e\x7f\x80\0\xff\x7e') if target==0 else b'abcdef' if target==1 else b'abcdefghijklmnopqr';palette=None
  if target>=2:pixel=2;pixels=bytes(tables[c][luts[b][v]] for v in source)
  else:
   pixel=3 if target==0 or c else 1;pixels=bytes(max(0,min(255,v+memory[b])) for v in source) if target==1 else source;palette=bytearray()
   for i in range(256):
    v=tables[c][255 if i>=threshold[b] else 0] if target==0 else tables[c][i];palette.extend(bytes([v,v,v,0]))
  transformed=orient.frame(pixels,3,2,pixel,flag);w,h=(2,3) if flag&1 else (3,2);dw,dh=(16,24) if flag&1 else (32,21);out=resize.frame(transformed,w,h,dw,dh,pixel,bytes(palette) if pixel==3 else None,shrink=False);image=Image.frombytes('RGB' if pixel==2 else 'L' if pixel==1 else 'P',(dw,dh),out)
  if pixel==3:image.putpalette(bytes(v for i in range(256) for v in palette[4*i:4*i+3][::-1]))
  return image.convert('RGB')
 def compare(name,raw,target,flag,b,c,old_bw=False):
  actual=dib(raw);gold=expected(target,flag,b,c,old_bw);assert actual.size==gold.size and actual.tobytes()==gold.tobytes(),(name,pin(actual.tobytes()),pin(gold.tobytes()));actual.save(work/(name+'.png'));rows.append(dict(name=name,target_pixel=target,flag=flag,brightness=b,contrast=c,w=actual.width,h=actual.height,**pin(raw),RGB_sha256=pin(actual.tobytes())['sha256'],offset=len(gold_wire),RGB_bytes=len(gold.tobytes())));gold_wire.extend(gold.tobytes())
 names=('bw','gray','rgb','indexed')
 for target,name in enumerate(names):
  raw=run('ui-preview-'+name,['ui-preview-'+name,'--dump-ui']);compare('ui-preview-'+name,raw,target,0,0,0,True)
  for flag in range(8):
   key=f'ui-{target}-{flag}';raw=run(key,[f'ui-orientation-{flag}-preview-'+name,'--dump-ui']);compare(key,raw,target,flag,0,0)
   for level in range(4):
    case=f'ui-live-{flag}-{level}-{name}';raw=(HERE/'host'/('image-'+case+'.stdout')).read_bytes();(work/(case+'.stdout')).write_bytes(raw);compare(case,raw,target,flag,values[level],levels[level])
 for case in test['ORIENTATION_CASES']:
  raw=run(case,[case,'--dump-orientation']);assert raw==(HERE.parent/'twain-orientation/orientation-images'/(case+'.stdout')).read_bytes(),case
 for name,h in host['source_pins'].items():assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==h,name
 (work/'original-UI-RGB.bin').write_bytes(gold_wire);result=dict(result='PASS-current-previews-vs-acquired-components-and-resize',source_pins=host['source_pins'],preview_images=len(rows),live_images=128,orientation_images=32,old_preview_images=4,unchanged_transfer_images=192,rows=rows,expected_RGB=pin(gold_wire),whole_original_Apply_executed=False,original_CRT_bitmap_storage_and_OS_are_fixtures=True,Windows_execution=False,USB_opened=False,seconds=time.monotonic()-start,driver_complete=False);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('rows','source_pins')},indent=2))
if __name__=='__main__':main()
