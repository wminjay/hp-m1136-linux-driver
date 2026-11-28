"""Rebuild the current eighteen PEs without closing preview/full-driver gates."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import argparse,hashlib,json,subprocess,sys,time
import pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--source-root',type=Path,default=ROOT);source_root=parser.parse_args().source_root.resolve()
    work=HERE/'windows-final';work.mkdir(mode=0o700);rows=json.loads((HERE.parent/'scan-live-provider/windows-results.json').read_bytes())
    def build(row):
        label=row['kind']+'-'+row['arch'];args=row['argv'][:];args[0]=sys.executable;args[1]=str(source_root/'tools'/Path(args[1]).name);args[args.index('--output')+1]=str(work/label);start=time.monotonic();r=subprocess.run(args,capture_output=True,timeout=120)
        for n in ('stdout','stderr'):(work/(label+'.'+n)).write_bytes(getattr(r,n))
        assert not r.returncode and not r.stderr,(label,r.stderr.decode());b=json.loads((work/label/'build-result.json').read_bytes());assert all(not c['returncode'] for c in b['commands']);artifacts={}
        for path in (work/label).iterdir():
            if path.suffix.lower() not in ('.dll','.ds','.exe'):continue
            raw=path.read_bytes();p=pefile.PE(data=raw);imports={g.dll.decode():[i.name.decode() if i.name else i.ordinal for i in g.imports] for g in getattr(p,'DIRECTORY_ENTRY_IMPORT',[])};assert set(imports)<={'KERNEL32.dll','USER32.dll','SETUPAPI.dll','GDI32.dll','COMCTL32.dll'}
            artifacts[path.name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),machine=hex(p.FILE_HEADER.Machine),imports=imports,unwind_records=len(getattr(p,'DIRECTORY_ENTRY_EXCEPTION',[])))
        return dict(kind=row['kind'],arch=row['arch'],argv=args,wait=r.returncode,seconds=time.monotonic()-start,artifacts=artifacts,Windows_execution=False)
    with ThreadPoolExecutor(max_workers=2) as pool:out=list(pool.map(build,rows))
    old={(r['kind'],r['arch'],n):p['sha256'] for r in rows for n,p in r['artifacts'].items()};changed=[];unchanged=[]
    for r in out:
        for n,p in r['artifacts'].items():(changed if p['sha256']!=old[r['kind'],r['arch'],n] else unchanged).append(dict(kind=r['kind'],arch=r['arch'],name=n,sha256=p['sha256']))
    assert len(changed)+len(unchanged)==18;(HERE/'windows-results.json').write_text(json.dumps(out,indent=2)+'\n');result=dict(result='PASS-current-eighteen-PE-cross-build-progress',builds=len(out),PE_files=sum(len(r['artifacts']) for r in out),changed=changed,unchanged=unchanged,Windows_execution=False,preview_complete=False,output_scale_wired=True,dimension_display_wired=True,source_archive_rebuild=False,driver_complete=False);(HERE/'windows-checkpoint.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('changed','unchanged')}))
if __name__=='__main__':main()
