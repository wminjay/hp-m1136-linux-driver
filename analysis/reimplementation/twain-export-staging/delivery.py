"""Source-only archive, isolated regressions, and six reproducible TWAIN PEs."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import argparse,ast,datetime,hashlib,json,re,secrets,subprocess,sys,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def pin(b):return dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
def main():
    work=HERE/('source-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    previous=HERE.parent/'twain-pending-compat';old=json.loads((previous/'checkpoint.json').read_bytes())['source_package']
    with zipfile.ZipFile(ROOT/old['archive']) as z:names=set(json.loads(z.read('SOURCE-PINS.json')))-{'COPYING','BUILD.md','README.md'}
    names.update(('test_twain_export_staging.c','test_twain_export_staging.py','analysis/reimplementation/twain-export-staging/original-export.json'))
    files={n:(ROOT/n).read_bytes() for n in sorted(names)}
    files['COPYING']=(ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt').read_bytes()
    files['BUILD.md']=(HERE/'BUILD.md').read_bytes()
    files['README.md']=b'Independent partial driver source. INFO queue peek, preflight and export staging increment. Native Windows, actual scanning, full SDK/UI and the entire driver remain incomplete. Read BUILD.md.\n'
    files['SOURCE-PINS.json']=(json.dumps({n:pin(b) for n,b in files.items()},indent=2)+'\n').encode()
    archive=work/'m1136-export-staging-source.zip'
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
    tree=ast.parse((HERE.parent/'twain-setting-transitions/delivery.py').read_text())
    tests=next(ast.literal_eval(n.value) for n in ast.walk(tree) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='tests' for t in n.targets))
    tests[:0]=['test_twain_export_staging','test_twain_pending_compat'];fresh=155
    def test_group(index):
        selected=tests[index::2];argv=[sys.executable,'-s','-E','-B','-m','unittest','-v',*selected]
        r=subprocess.run(argv,cwd=source,capture_output=True,timeout=600)
        for n in ('stdout','stderr'):(work/('tests-'+str(index)+'.'+n)).write_bytes(getattr(r,n))
        assert not r.returncode and not r.stdout and r.stderr.endswith(b'\nOK\n'),r.stderr[-5000:].decode()
        methods=int(re.search(rb'Ran (\d+) tests',r.stderr).group(1))
        return dict(index=index,argv=argv,wait=r.returncode,methods=methods,stderr=r.stderr)
    with ThreadPoolExecutor(max_workers=2) as pool:groups=list(pool.map(test_group,range(2)))
    assert sum(g['methods'] for g in groups)==155
    (work/'tests.stderr').write_bytes(b''.join(g.pop('stderr') for g in groups));(work/'tests.stdout').write_bytes(b'')
    for n,b in files.items():
        assert (source/n).read_bytes()==b
        if n not in ('COPYING','BUILD.md','README.md','SOURCE-PINS.json'):assert (ROOT/n).read_bytes()==b,n
    result=dict(result='PASS-155-fresh-isolated-methods-and-six-identical-TWAIN-PEs',archive=str(archive.relative_to(ROOT)),archive_pin=pin(archive.read_bytes()),files=len(files),tests=155,fresh_test_methods=155,reused_test_methods=0,test_groups=groups,builds=built,Windows_execution=False,USB_opened=False,driver_complete=False)
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
