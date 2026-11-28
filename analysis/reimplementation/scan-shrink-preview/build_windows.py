from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib,json,subprocess,sys,time
import pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def main():
 work=HERE/'windows';work.mkdir(mode=0o700);rows=json.loads((HERE.parent/'twain-progress-window/windows-results.json').read_bytes())

 for arch in ('x86','x64'):
  rows.append(dict(kind='preview',arch=arch,argv=[sys.executable,str(ROOT/'tools/build_preview_win32.py'),'--arch',arch,'--output','pending','--clang','/opt/homebrew/Cellar/llvm/20.1.2/bin/clang','--linker','/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link','--linker-library-path','/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib']))
 def build(row):
  label=row['kind']+'-'+row['arch'];args=row['argv'][:];args[0]=sys.executable;args[args.index('--output')+1]=str(work/label);start=time.monotonic();r=subprocess.run(args,capture_output=True,timeout=90)
  for n in ('stdout','stderr'):(work/(label+'.'+n)).write_bytes(getattr(r,n))
  assert not r.returncode and not r.stderr,(label,r.stderr.decode());b=json.loads((work/label/'build-result.json').read_bytes());assert all(not c['returncode'] for c in b['commands']);artifacts={}
  for path in (work/label).iterdir():
   if path.suffix.lower() not in ('.dll','.ds','.exe'):continue
   raw=path.read_bytes();p=pefile.PE(data=raw);imports={g.dll.decode():[i.name.decode() if i.name else i.ordinal for i in g.imports] for g in getattr(p,'DIRECTORY_ENTRY_IMPORT',[])};assert set(imports)<={'KERNEL32.dll','USER32.dll','SETUPAPI.dll','GDI32.dll','COMCTL32.dll'}
   artifacts[path.name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),machine=hex(p.FILE_HEADER.Machine),imports=imports,unwind_records=len(getattr(p,'DIRECTORY_ENTRY_EXCEPTION',[])))
  return dict(kind=row['kind'],arch=row['arch'],argv=args,wait=r.returncode,seconds=time.monotonic()-start,artifacts=artifacts,Windows_execution=False)
 with ThreadPoolExecutor(max_workers=2) as pool:out=list(pool.map(build,rows))

 previous=json.loads((HERE.parent/'twain-progress-window/windows-results.json').read_bytes())
 for before in previous:
  now=next(r for r in out if (r['kind'],r['arch'])==(before['kind'],before['arch']))
  assert now['artifacts']==before['artifacts']
 for row in out:
  if row['kind']=='preview':assert all(not item['imports'] for item in row['artifacts'].values())
 (HERE/'windows-results.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(dict(builds=len(out),PE_files=sum(len(r['artifacts']) for r in out),Windows_execution=False)))
if __name__=='__main__':main()
