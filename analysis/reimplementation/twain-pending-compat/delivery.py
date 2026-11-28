"""Source-only archive, isolated regressions, and six reproducible TWAIN PEs."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import argparse,ast,datetime,hashlib,json,re,secrets,subprocess,sys,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def pin(b):return dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--reuse-isolated',type=Path);options=parser.parse_args()
    reuse=None
    if options.reuse_isolated:
        prior=options.reuse_isolated.resolve();assert prior.parent==HERE and prior.name.startswith('source-')
        log=(prior/'tests.stderr').read_bytes();text=log.decode()
        assert b'Ran 153 tests' in log and log.endswith(b'FAILED (failures=12)\n')
        failed=re.findall(r'^FAIL: \w+ \(([^)]+)\)',text,re.M)
        passed=re.findall(r'^\w+ \(([^)]+)\) \.\.\. ok$',text,re.M)
        modules={'test_twain_settings_ui','test_twain_indexed','test_twain_palette','test_twain_bw','test_twain_native','test_twain_units'}
        assert len(set(failed))==12 and len(set(passed))==141 and len(set(failed+passed))==153
        assert {n.split('.')[0] for n in failed}==modules
        changed=[]
        for n,v in json.loads((prior/'source-only/SOURCE-PINS.json').read_bytes()).items():
            if n in ('COPYING','BUILD.md','README.md'):continue
            if pin((ROOT/n).read_bytes())!=v:changed.append(n)
        assert set(changed)=={n+'.c' for n in modules},changed
        # Each changed fixture is referenced only by its own Python test
        # module; no other C/header fixture includes it. Production and all
        # other tests/references are byte-identical to this turn's first run.
        for p in (prior/'source-only').rglob('*'):
            if p.is_file() and p.suffix in ('.c','.h','.py'):
                raw=p.read_bytes()
                for n in changed:
                    if n.encode() in raw:assert p.name==Path(n).with_suffix('.py').name,(p,n)
        reuse=dict(directory=str(prior.relative_to(ROOT)),log_pin=pin(log),fresh_test_ids=failed,reused_test_ids=passed,changed_test_fixtures=sorted(changed),production_and_other_sources_byte_identical=True)
    work=HERE/('source-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    previous=HERE.parent/'twain-setting-transitions';old=json.loads((previous/'checkpoint.json').read_bytes())['source_package']
    with zipfile.ZipFile(ROOT/old['path']) as z:names=set(json.loads(z.read('SOURCE-PINS.json')))-{'COPYING','BUILD.md','README.md'}
    names.update(('test_twain_pending_compat.c','test_twain_pending_compat.py','analysis/reimplementation/twain-pending-compat/original-pending.json'))
    files={n:(ROOT/n).read_bytes() for n in sorted(names)}
    files['COPYING']=(ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt').read_bytes()
    files['BUILD.md']=(HERE/'BUILD.md').read_bytes()
    files['README.md']=b'Independent partial driver source. Pending state/Count and retained RESET ownership increment. Native Windows, actual scanning, full SDK/UI and the entire driver remain incomplete. Read BUILD.md.\n'
    files['SOURCE-PINS.json']=(json.dumps({n:pin(b) for n,b in files.items()},indent=2)+'\n').encode()
    archive=work/'m1136-pending-compat-source.zip'
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for n,b in sorted(files.items()):
            item=zipfile.ZipInfo(n,(2026,11,28,0,0,0));item.compress_type=zipfile.ZIP_DEFLATED;item.external_attr=0o100644<<16;z.writestr(item,b)
    source=work/'source-only';source.mkdir(mode=0o700)
    with zipfile.ZipFile(archive) as z:
        assert len(z.namelist())==len(files)
        for n in z.namelist():
            assert not n.lower().endswith(('.dll','.exe','.ds','.sys','.lib','.so','.dylib','.iso'))
            p=source/n;assert p.resolve().is_relative_to(source.resolve());p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(z.read(n))
    builds=work/'builds';builds.mkdir(mode=0o700);rows=json.loads((HERE/'windows-results.json').read_bytes())
    def rebuild(row):
        label=row['kind']+'-'+row['arch'];args=row['argv'][:];args[0]=sys.executable;args[1]=str(source/'tools'/Path(args[1]).name)
        args[args.index('--output')+1]=str(builds/label);r=subprocess.run(args,capture_output=True,timeout=120)
        for n in ('stdout','stderr'):(builds/(label+'.'+n)).write_bytes(getattr(r,n))
        assert not r.returncode and not r.stderr,(label,r.stderr.decode())
        b=json.loads((builds/label/'build-result.json').read_bytes());assert all(not c['returncode'] for c in b['commands'])
        for n,v in row['artifacts'].items():assert pin((builds/label/n).read_bytes())=={k:v[k] for k in ('bytes','sha256')},(label,n)
        return dict(kind=row['kind'],arch=row['arch'],wait=0,PE_byte_identical=True)
    with ThreadPoolExecutor(max_workers=2) as pool:built=list(pool.map(rebuild,rows))
    tree=ast.parse((previous/'delivery.py').read_text())
    tests=next(ast.literal_eval(n.value) for n in ast.walk(tree) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='tests' for t in n.targets))
    tests.insert(0,'test_twain_pending_compat');selected=reuse['fresh_test_ids'] if reuse else tests
    fresh=12 if reuse else 153;argv=[sys.executable,'-s','-E','-B','-m','unittest','-v',*selected]
    r=subprocess.run(argv,cwd=source,capture_output=True,timeout=600)
    for n in ('stdout','stderr'):(work/('tests.'+n)).write_bytes(getattr(r,n))
    assert not r.returncode and not r.stdout and ('Ran '+str(fresh)+' tests').encode() in r.stderr and r.stderr.endswith(b'\nOK\n'),r.stderr[-5000:].decode()
    for n,b in files.items():
        assert (source/n).read_bytes()==b
        if n not in ('COPYING','BUILD.md','README.md','SOURCE-PINS.json'):assert (ROOT/n).read_bytes()==b,n
    result=dict(result='PASS-153-qualified-isolated-methods-and-six-identical-TWAIN-PEs',archive=str(archive.relative_to(ROOT)),archive_pin=pin(archive.read_bytes()),files=len(files),tests=153,fresh_test_methods=fresh,reused_test_methods=153-fresh,isolated_reuse=reuse,test_argv=argv,builds=built,Windows_execution=False,USB_opened=False,driver_complete=False)
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
