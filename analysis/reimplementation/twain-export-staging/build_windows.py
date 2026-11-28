"""Cross-build both TWAIN frontends and clients for x86/x64; never load them."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib,json,subprocess,sys,time
import pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def main():
    work=HERE/'windows-final';work.mkdir(mode=0o700)
    rows=[r for r in json.loads((HERE.parent/'twain-setting-transitions/windows-results.json').read_bytes()) if r['kind'] in ('unbound','capture')]
    assert len(rows)==4
    def build(row):
        label=row['kind']+'-'+row['arch'];args=row['argv'][:]
        args[0]=sys.executable;args[1]=str(ROOT/'tools'/Path(args[1]).name)
        args[args.index('--output')+1]=str(work/label)
        started=time.monotonic();r=subprocess.run(args,capture_output=True,timeout=120)
        for n in ('stdout','stderr'):(work/(label+'.'+n)).write_bytes(getattr(r,n))
        assert not r.returncode and not r.stderr,(label,r.stderr.decode())
        result=json.loads((work/label/'build-result.json').read_bytes())
        assert all(not c['returncode'] for c in result['commands']);artifacts={}
        for p in (work/label).iterdir():
            if p.suffix.lower() not in ('.ds','.exe'):continue
            b=p.read_bytes();pe=pefile.PE(data=b)
            artifacts[p.name]=dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest(),machine=hex(pe.FILE_HEADER.Machine))
        return dict(kind=row['kind'],arch=row['arch'],argv=args,wait=r.returncode,seconds=time.monotonic()-started,artifacts=artifacts)
    with ThreadPoolExecutor(max_workers=2) as pool:out=list(pool.map(build,rows))
    assert sum(len(r['artifacts']) for r in out)==6
    (HERE/'windows-results.json').write_text(json.dumps(out,indent=2)+'\n')
    print(json.dumps(dict(result='PASS-six-current-TWAIN-PEs',builds=4,PE_files=6,Windows_execution=False)))
if __name__=='__main__':main()
