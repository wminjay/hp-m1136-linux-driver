"""Cross-build current own TWAIN and numeric artifacts; never execute them."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib,json,subprocess,sys,time
import pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def main():
 work=HERE/'windows';work.mkdir(mode=0o700)
 rows=json.loads((ROOT/'analysis/reimplementation/twain-cap-negotiation/windows-results.json').read_text())
 rows += [dict(kind='numeric',**r) for r in json.loads((ROOT/'analysis/reimplementation/twain-resample-color/windows-results.json').read_text())]
 def build(row):
  label=row['kind']+'-'+row['arch'];args=row['argv'][:];args[0]=sys.executable;output=work/label;args[args.index('--output')+1]=str(output);begin=time.monotonic()
  r=subprocess.run(args,capture_output=True,timeout=90)
  for n in ('stdout','stderr'):(work/(label+'.'+n)).write_bytes(getattr(r,n))
  assert not r.returncode and not r.stderr,(label,r.stderr.decode());result=json.loads((output/'build-result.json').read_bytes())
  assert all(not c['returncode'] for c in result['commands'])
  artifacts={}
  for p in output.iterdir():
   if p.suffix.lower() not in ('.ds','.dll','.exe'):continue
   raw=p.read_bytes();pe=pefile.PE(data=raw);imports={g.dll.decode():[i.name.decode() if i.name else i.ordinal for i in g.imports] for g in getattr(pe,'DIRECTORY_ENTRY_IMPORT',[])}
   assert set(imports)<={'KERNEL32.dll','USER32.dll','SETUPAPI.dll'},imports
   artifacts[p.name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),machine=hex(pe.FILE_HEADER.Machine),imports=imports,unwind_records=len(getattr(pe,'DIRECTORY_ENTRY_EXCEPTION',[])))
  if row['kind']=='capture':assert set(result['sources'])==set(__import__('runpy').run_path(str(ROOT/'tools/build_capture_win32.py'))['SOURCES'])
  return dict(kind=row['kind'],arch=row['arch'],argv=args,wait=r.returncode,seconds=time.monotonic()-begin,artifacts=artifacts,Windows_execution=False)
 with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(build,rows))
 (HERE/'windows-results.json').write_text(json.dumps(results,indent=2)+'\n');print(json.dumps(dict(builds=len(results),PE_files=sum(len(r['artifacts']) for r in results),Windows_execution=False)))
if __name__=='__main__':main()
