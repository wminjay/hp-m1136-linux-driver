"""Compare actual new UI/transfer bytes to acquired orientation+resize kernels."""
from pathlib import Path
import hashlib,importlib.util,io,json,struct,subprocess,time
from PIL import Image
from original_pixels import Original as Orient
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
spec=importlib.util.spec_from_file_location('orientation_preview_reference',HERE.parent/'scan-shrink-preview/original_model.py');model=importlib.util.module_from_spec(spec);spec.loader.exec_module(model)
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def dib(raw):
 count=struct.unpack_from('<I',raw,32)[0];offset=40+4*count;return Image.open(io.BytesIO(b'BM'+struct.pack('<IHHI',14+len(raw),0,0,14+offset)+raw)).convert('RGB')
def image(raw,w,h,pixel,palette):
 p=Image.frombytes(('1','L','RGB','P')[pixel],(w,h),raw)
 if pixel==3:p.putpalette(bytes(palette[i+c] for i in range(0,len(palette),4) for c in (2,1,0)))
 return p.convert('RGB')
def main():
 start=time.monotonic();work=HERE/'orientation-images';work.mkdir(mode=0o700);binary=HERE/'capture-host/bound-O2';source_pins=json.loads((HERE/'capture-host/source-pins.json').read_bytes())
 for n,h in source_pins.items():assert hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==h,n
 resize=model.Shrink();orient=Orient();palette=b''.join(bytes([99+3*i,98+3*i,97+3*i,0]) for i in range(6));sources=(b'\x60\x40',b'abcdef',b'abcdefghijklmnopqr',bytes(range(6)));ui=[];transfers=[];expected_wire=bytearray();expected_rows=[]
 def run(name,args):
  r=subprocess.run([str(binary),*args],capture_output=True,timeout=30)
  for ext in ('stdout','stderr'):(work/(name+'.'+ext)).write_bytes(getattr(r,ext))
  assert not r.returncode and not r.stderr,(name,r.returncode,r.stderr.decode());return r.stdout
 high_base={}
 for pixel in range(4):
  high=resize.frame(sources[pixel],3,2,48,32,pixel,palette if pixel==3 else None,shrink=False);high_base[pixel]=image(high,48,32,pixel,palette)
  for flag in range(8):
   name=f'ui-{pixel}-{flag}';raw=run(name,[f'ui-orientation-{flag}-preview-'+('bw','gray','rgb','indexed')[pixel],'--dump-ui']);actual=dib(raw);sw,sh=(2,3) if flag&1 else (3,2);dw,dh=(16,24) if flag&1 else (32,21)
   transformed=orient.frame(sources[pixel],3,2,pixel,flag);prepared=resize.frame(transformed,sw,sh,dw,dh,pixel,palette if pixel==3 else None,shrink=False);gold=image(prepared,dw,dh,pixel,palette)
   assert actual.size==gold.size and actual.tobytes()==gold.tobytes(),('UI',pixel,flag,actual.size,gold.size,hashlib.sha256(actual.tobytes()).hexdigest(),hashlib.sha256(gold.tobytes()).hexdigest())
   actual.save(work/(name+'.png'));out=gold.tobytes();expected_rows.append(dict(name=name,w=dw,h=dh,offset=len(expected_wire),**pin(out)));expected_wire.extend(out);ui.append(dict(name=name,pixel=pixel,flag=flag,w=dw,h=dh,**pin(raw),RGB_sha256=hashlib.sha256(actual.tobytes()).hexdigest()))
   for xfer in range(3):
    for high in range(2):
     name=f'orient-{pixel}-{flag}-{xfer}-{high}';wire=run(name,[name,'--dump-orientation']);magic,w,h,pt,f,xf,stride,n=struct.unpack_from('<8I',wire);assert (magic,pt,f,xf)==(0x3144524f,pixel,flag,xfer);pal=wire[32:800];payload=wire[800:];assert len(payload)==n
     if xfer==0:actual=dib(payload)
     elif xfer==1:actual=Image.open(io.BytesIO(payload)).convert('RGB')
     else:
      mode=('1','L','RGB','P')[pixel];actual=Image.frombytes(mode,(w,h),payload,'raw',mode,stride,1)
      if pixel==3:actual.putpalette(pal)
      actual=actual.convert('RGB')
     gold=high_base[pixel].copy() if high else image(sources[pixel],3,2,pixel,palette)
     if flag&4:gold=gold.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
     for _ in range(flag&3):gold=gold.transpose(Image.Transpose.ROTATE_270)
     assert actual.size==gold.size==(w,h) and actual.tobytes()==gold.tobytes(),('transfer',name,actual.size,gold.size)
     transfers.append(dict(name=name,pixel=pixel,flag=flag,xfer=xfer,high=high,w=w,h=h,**pin(wire),RGB_sha256=hashlib.sha256(actual.tobytes()).hexdigest()))
 (work/'original-UI-RGB.bin').write_bytes(expected_wire);(work/'original-UI-cases.json').write_text(json.dumps(expected_rows,indent=2)+'\n')
 for n,h in source_pins.items():assert hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==h,n
 result=dict(result='PASS-acquired-SDK-orientation-resize-vs-native-UI-and-all-transfers',ui_images=len(ui),transfer_images=len(transfers),ui=ui,transfers=transfers,UI_expected=pin(expected_wire),source_pins=source_pins,seconds=time.monotonic()-start,original_bitmap_CRT_and_OS_are_fixtures=True,Windows_execution=False,USB_opened=False,driver_complete=False);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('ui','transfers','source_pins')},indent=2))
if __name__=='__main__':main()
