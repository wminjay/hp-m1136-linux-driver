"""Snapshot current sources, run all bound cases and retain live preview DIBs."""
from pathlib import Path
import hashlib,json,runpy,shutil,subprocess,time
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
 work=HERE/'host';work.mkdir(mode=0o700);test=runpy.run_path(str(ROOT/'test_capture_win32.py'));native=ROOT/'driver_reimplementation/native';names=['driver_reimplementation/native/'+n for n in runpy.run_path(str(ROOT/'tools/build_capture_win32.py'))['SOURCES']]+['test_capture_win32.c','test_capture_high_dpi_vectors.h','test_capture_contrast_vectors.h','test_capture_indexed_vectors.h'];pins={}
 for n in names:
  raw=(ROOT/n).read_bytes();pins[n]=pin(raw)['sha256'];p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
 rows=[]
 def run(label,args):
  start=time.monotonic();r=subprocess.run(args,capture_output=True,timeout=60);row=dict(label=label,argv=args,wait=r.returncode,seconds=time.monotonic()-start)
  for key in ('stdout','stderr'):
   raw=getattr(r,key);(work/(label+'.'+key)).write_bytes(raw);row[key]=pin(raw)
  rows.append(row);(work/'commands.json').write_text(json.dumps(rows,indent=2)+'\n');assert not r.returncode and not r.stderr,(label,r.returncode,r.stderr.decode());return r.stdout
 binary=work/'bound-O2';run('compile',[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-DSW_TEST_API','-I'+str(native),*[str(native/(s+'.c')) for s in test['STEMS']],str(ROOT/'test_capture_win32.c'),'-o',str(binary)])
 for name in test['CASES']:assert run(name,[str(binary),name])==(name+' bound capture passed; synthetic API only\n').encode()
 for name in test['UI_LIVE_IMAGES']:run('image-'+name,[str(binary),name,'--dump-ui'])
 for n,h in pins.items():assert hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==h,n
 result=dict(result='PASS-current-bound-and-live-UI-synthetic',source_pins=pins,binary=pin(binary.read_bytes()),bound_cases=len(test['CASES']),UI_cases=len(test['UI_CASES']),live_images=len(test['UI_LIVE_IMAGES']),commands=rows,Windows_execution=False,USB_opened=False,driver_complete=False);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('commands','source_pins')},indent=2))
if __name__=='__main__':main()
