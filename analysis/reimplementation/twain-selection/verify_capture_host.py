"""Current bound C driver with synthetic APIs; retrieve complete transfers."""
from pathlib import Path
import hashlib,importlib.util,json,runpy,subprocess,time
from capture_wire import verify
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
STEMS=runpy.run_path(str(ROOT/'test_capture_win32.py'))['STEMS']
def main():
 start=time.monotonic();work=HERE/'capture-host';work.mkdir(mode=0o700);native=ROOT/'driver_reimplementation/native';names=['driver_reimplementation/native/'+n for n in runpy.run_path(str(ROOT/'tools/build_capture_win32.py'))['SOURCES']]+['test_capture_win32.c','test_capture_high_dpi_vectors.h','test_capture_contrast_vectors.h','test_capture_indexed_vectors.h'];pins={}
 for name in names:
  raw=(ROOT/name).read_bytes();p=work/'sources'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);pins[name]=hashlib.sha256(raw).hexdigest()
 (work/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n');args=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-DSW_TEST_API','-I'+str(native),*[str(native/(s+'.c')) for s in STEMS],str(ROOT/'test_capture_win32.c'),'-o',str(work/'bound-O2')];r=subprocess.run(args,capture_output=True,timeout=90)
 for name in ('stdout','stderr'):(work/('compile.'+name)).write_bytes(getattr(r,name))
 assert not r.returncode and not r.stderr,r.stderr.decode();cases=json.loads((HERE.parent/'twain-indexed-capture/capture-cases.json').read_bytes());reference=(HERE.parent/'twain-indexed-capture/original-capture-vectors.bin').read_bytes();rows=[]
 for i,c in enumerate(cases):
  for xfer,handle in ((0,False),(1,False),(2,False),(2,True)):
   name=('handle-' if handle else '')+'indexed-'+str(i)+'-'+str(xfer);r=subprocess.run([str(work/'bound-O2'),name,'--dump-indexed'],capture_output=True,timeout=60)
   for label in ('stdout','stderr'):(work/(name+'.'+label)).write_bytes(getattr(r,label))
   assert not r.returncode and not r.stderr,(name,r.stderr.decode());rows.append(dict(name=name,wait=r.returncode,**verify(r.stdout,c,xfer,reference)))
 ui_rows=[]
 for pixel in ('rgb','gray','bw','indexed'):
  r=subprocess.run([str(work/'bound-O2'),'ui-preview-'+pixel,'--dump-ui'],capture_output=True,timeout=30)
  for label in ('stdout','stderr'):(work/('ui-'+pixel+'.'+label)).write_bytes(getattr(r,label))
  assert not r.returncode and not r.stderr
  ui_rows.append(dict(pixel=pixel,bytes=len(r.stdout),sha256=hashlib.sha256(r.stdout).hexdigest()))
 assert all(hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==h for n,h in pins.items());result=dict(result='PASS-current-bound-indexed-actual-transfer-bytes-and-independent-decoding',configs=len(cases),commands=len(rows),frames=sum(r['frames'] for r in rows),independent_images_decoded=sum(r['independent_images_decoded'] for r in rows),bytes=sum(r['bytes'] for r in rows),rows=rows,ui_rows=ui_rows,source_pins=pins,seconds=time.monotonic()-start,Windows_execution=False,physical_scan=False,USB_opened=False,GDI_executed=False,driver_complete=False);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('rows','source_pins')},indent=2))
if __name__=='__main__':main()
