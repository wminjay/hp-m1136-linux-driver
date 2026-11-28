"""Package current sources and isolate only the new parser delta checks/builds."""
from pathlib import Path
import argparse,hashlib,json,subprocess,sys,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    p=argparse.ArgumentParser();p.add_argument('--host',type=Path,required=True);a=p.parse_args();host=a.host.absolute();reference=json.loads((host/'result.json').read_bytes());assert reference['result'].startswith('PASS-')
    previous=json.loads((HERE.parent/'twain-size-edit/source-rebuild-result.json').read_bytes())
    with zipfile.ZipFile(ROOT/previous['path']) as z:
        old_pins=json.loads(z.read('SOURCE-PINS.json'));names=set(old_pins)-{'COPYING','BUILD.md','README.md'}
        for n in names:assert pin((ROOT/n).read_bytes())==old_pins[n],n
    names.update(json.loads((HERE/'baseline.json').read_bytes())['new_sources']);assert len(names)==247;files={n:(ROOT/n).read_bytes() for n in sorted(names)}
    files['COPYING']=(ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt').read_bytes();files['BUILD.md']=(HERE/'BUILD.md').read_bytes();files['README.md']=b'Independent partial driver sources plus the legacy UTF16 Size-field numeric parser. The parser is not wired into the current window yet. Read BUILD.md. Native Windows/GDI, actual image acquisition, full Size/UI/localization/multi-image/SDK/WIA/kernel/printing/installation/recovery and the whole driver remain open.\n';files['SOURCE-PINS.json']=(json.dumps({n:pin(raw) for n,raw in files.items()},indent=2)+'\n').encode()
    output=HERE/'delivery';output.mkdir(mode=0o700);archive=output/'m1136-twain-size-parser-source.zip'
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for n,raw in sorted(files.items()):
            entry=zipfile.ZipInfo(n,(2026,11,28,0,0,0));entry.compress_type=zipfile.ZIP_DEFLATED;entry.external_attr=0o100644<<16;z.writestr(entry,raw)
    archive.chmod(0o650);source=HERE/'source-only-rebuild';source.mkdir(mode=0o700)
    with zipfile.ZipFile(archive) as z:
        assert set(z.namelist())==set(files) and not any(n.lower().endswith(('.dll','.exe','.ds','.sys','.lib','.so','.dylib','.iso')) for n in z.namelist())
        for n in z.namelist():
            raw=z.read(n);assert raw==files[n];target=source/n;assert target.resolve().is_relative_to(source.resolve());target.parent.mkdir(parents=True,exist_ok=True)
            with target.open('xb') as f:f.write(raw)
    builds=HERE/'source-rebuild-builds';builds.mkdir(mode=0o700);rows=[]
    for info in reference['builds']:
        label=info['label'];args=next(r['argv'] for r in reference['commands'] if r['label']==label)[:];args[0]=sys.executable;args[1]=str(source/'tools/build_twain_number_win32.py');args[args.index('--output')+1]=str(builds/label)
        r=subprocess.run(args,capture_output=True,timeout=90)
        for name in ('stdout','stderr'):(builds/(label+'.'+name)).write_bytes(getattr(r,name))
        assert not r.returncode and not r.stderr,(label,r.stderr.decode());built=json.loads((builds/label/'build-result.json').read_bytes());assert built['sources']==info['sources']
        raw=(builds/label/'m1136_number_partial.dll').read_bytes();assert raw==(host/label/'m1136_number_partial.dll').read_bytes();rows.append(dict(label=label,arch=info['arch'],**pin(raw),PE_byte_identical=True,source_pins_match=True))
    args=[sys.executable,'-s','-E','-B','-m','unittest','-v','test_twain_number'];r=subprocess.run(args,cwd=source,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},capture_output=True,timeout=120)
    for n in ('stdout','stderr'):(HERE/('source-tests.'+n)).write_bytes(getattr(r,n))
    assert not r.returncode and b'Ran 2 tests' in r.stderr and b'\nOK\n' in r.stderr,r.stderr.decode()
    result=dict(result='PASS-source-only-parser-delta-and-four-byte-identical-PE-rebuilds',path=str(archive.relative_to(ROOT)),archive=pin(archive.read_bytes()),files=len(files),builds=rows,isolated_test_argv=args,isolated_methods=2,previous_source_files_unchanged=len(names)-9,previous_stage_110_tests_and_18_PEs_reused_by_unchanged_source_pins=True,previous_tests_rerun=False,Windows_execution=False,USB_opened=False,driver_complete=False);(HERE/'source-rebuild-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('builds','isolated_test_argv')},indent=2))
if __name__=='__main__':main()
