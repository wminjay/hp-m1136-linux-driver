"""Package source only; rebuild two new numeric DLLs and six existing PEs."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib,json,subprocess,sys,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    previous=json.loads((ROOT/'analysis/reimplementation/twain-cap-negotiation/source-rebuild-result.json').read_text())
    with zipfile.ZipFile(ROOT/previous['path']) as z:names=set(json.loads(z.read('SOURCE-PINS.json')))-{'COPYING','BUILD.md','README.md'}
    names.update(('driver_reimplementation/native/twain_resample.h','driver_reimplementation/native/twain_resample.c','test_twain_resample.c','test_twain_resample.py','tools/build_twain_resample_win32.py'))
    files={n:(ROOT/n).read_bytes() for n in sorted(names)};files['COPYING']=(ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt').read_bytes();files['BUILD.md']=(HERE/'BUILD.md').read_bytes();files['README.md']=b'Independent cubic RGB enlargement kernel and unchanged partial TWAIN source baseline. Read BUILD.md. Kernel is not yet connected to capture. This is not the complete SDK or driver.\n';files['SOURCE-PINS.json']=(json.dumps({n:pin(b) for n,b in files.items()},indent=2)+'\n').encode()
    delivery=HERE/'delivery';delivery.mkdir(mode=0o700);archive=delivery/'m1136-cubic-kernel-source.zip'
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for name,raw in sorted(files.items()):
            item=zipfile.ZipInfo(name,(2026,11,27,0,0,0));item.compress_type=zipfile.ZIP_DEFLATED;item.external_attr=0o100644<<16;z.writestr(item,raw)
    archive.chmod(0o600);source=HERE/'source-only-rebuild';source.mkdir(mode=0o700)
    with zipfile.ZipFile(archive) as z:
        assert set(z.namelist())==set(files)
        assert not any(n.lower().endswith(('.dll','.exe','.ds','.sys','.lib','.so','.dylib','.iso')) for n in z.namelist())
        for name in z.namelist():
            raw=z.read(name);assert raw==files[name];p=source/name;assert p.resolve().is_relative_to(source.resolve());p.parent.mkdir(parents=True,exist_ok=True)
            with p.open('xb') as f:f.write(raw)
    builds=HERE/'source-rebuild-builds';builds.mkdir(mode=0o700);rows=[]
    for row in json.loads((HERE/'windows-results.json').read_text()):rows.append(dict(kind='numeric',**row))
    for row in json.loads((ROOT/'analysis/reimplementation/twain-cap-negotiation/windows-results.json').read_text()):rows.append(row)
    def rebuild(row):
        label=row['kind']+'-'+row['arch'];args=list(row['argv']);args[0]=sys.executable;args[1]=str(source/'tools'/Path(args[1]).name);work=builds/label;args[args.index('--output')+1]=str(work)
        r=subprocess.run(args,capture_output=True,timeout=90)
        for n in ('stdout','stderr'):(builds/(label+'.'+n)).write_bytes(getattr(r,n))
        assert not r.returncode and not r.stderr,(label,r.stderr.decode());built=json.loads((work/'build-result.json').read_text())
        original=HERE/'windows'/row['arch'] if row['kind']=='numeric' else ROOT/'analysis/reimplementation/twain-cap-negotiation/windows'/label
        before=json.loads((original/'build-result.json').read_text());assert built['sources']==before['sources']
        names=['m1136_resample_partial.dll'] if row['kind']=='numeric' else ['m1136_twain_partial.ds'] if row['kind']=='unbound' else ['m1136_twain_capture_partial.ds']
        if row['kind']=='unbound':names.append('test-twain-'+row['arch']+'.exe')
        artifacts={}
        for name in names:
            raw=(work/name).read_bytes();assert raw==(original/name).read_bytes(),(label,name);artifacts[name]=pin(raw)
        return dict(kind=row['kind'],arch=row['arch'],argv=args,wait=r.returncode,source_pins_match=True,PE_byte_identical=True,artifacts=artifacts)
    with ThreadPoolExecutor(max_workers=2) as pool:built=list(pool.map(rebuild,rows))
    tests=['test_twain_resample','test_twain_cap_negotiation','test_twain_cap_units','test_twain_brightness','test_twain_bw','test_capture_win32','test_twain_core','test_twain_scan_settings','test_twain_native','test_twain_file','test_twain_units','test_twain_settings_reference','test_twain_dib_reference','test_twain_bmp_reference']
    args=[sys.executable,'-s','-E','-B','-m','unittest','-v',*tests];r=subprocess.run(args,cwd=source,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},capture_output=True,timeout=90)
    for n in ('stdout','stderr'):(HERE/('source-tests.'+n)).write_bytes(getattr(r,n))
    assert not r.returncode and b'Ran 31 tests' in r.stderr and b'\nOK\n' in r.stderr,r.stderr.decode()
    record=dict(result='PASS-source-only-eight-PE-rebuild-and-31-isolated-tests',path=str(archive.relative_to(ROOT)),archive=pin(archive.read_bytes()),files=len(files),builds=built,isolated_test_argv=args,isolated_tests=31,new_numeric_DLLs=2,prior_PE_files_unchanged=6,capture_connected=False,Windows_executions=0,physical_scans=0,driver_complete=False)
    (HERE/'source-rebuild-result.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps({k:v for k,v in record.items() if k not in ('builds','isolated_test_argv')}))
if __name__=='__main__':main()
