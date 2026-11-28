"""Current parser O2/sanitizers and x86/x64 standalone/fixture PE builds."""
from pathlib import Path
import datetime,hashlib,json,secrets,subprocess,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
LIBS='/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib'
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    work=HERE/('host-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    names=json.loads((HERE/'baseline.json').read_bytes())['new_sources']+['driver_reimplementation/native/twain_core.h'];pins={n:pin((ROOT/n).read_bytes()) for n in names};commands=[];builds=[]
    for n in names:p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((ROOT/n).read_bytes())
    def run(label,args):
        r=subprocess.run(list(map(str,args)),cwd=ROOT,capture_output=True,timeout=120)
        for n in ('stdout','stderr'):(work/(label+'.'+n)).write_bytes(getattr(r,n))
        commands.append(dict(label=label,argv=list(map(str,args)),wait=r.returncode));assert not r.returncode,(label,r.stderr.decode());return r
    r=run('tests',[sys.executable,'-m','unittest','-v','test_twain_number']);assert b'Ran 2 tests' in r.stderr and b'\nOK\n' in r.stderr
    for arch in ('x86','x64'):
        for fixture in (False,True):
            label=arch+('-fixture' if fixture else '-standalone');output=work/label
            args=[sys.executable,ROOT/'tools/build_twain_number_win32.py','--output',output,'--arch',arch,'--clang','/opt/homebrew/Cellar/llvm/20.1.2/bin/clang','--linker','/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link','--linker-library-path',LIBS]+(['--test-fixture'] if fixture else [])
            r=run(label,args);assert not r.stderr;info=json.loads((output/'build-result.json').read_bytes());builds.append(dict(label=label,argv=list(map(str,args)),**info))
    assert all(pin((ROOT/n).read_bytes())==v for n,v in pins.items())
    result=dict(result='PASS-legacy-UTF16-parser-host-and-four-cross-builds',source_pins=pins,commands=commands,builds=builds,methods=2,original_number_cases=9202,integer_implementation=True,Windows_execution=False,USB_opened=False,driver_complete=False);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','builds')},indent=2));print(str(work))
if __name__=='__main__':main()
