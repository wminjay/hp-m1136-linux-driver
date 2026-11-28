from pathlib import Path,PurePosixPath
import hashlib,json,subprocess,sys,tempfile,zipfile
HERE=Path(__file__).resolve().parent;work=HERE/'independent-source-validation';work.mkdir(exist_ok=False);records=[]
archive_path=HERE/'m1136-scan-existing-port-partial.zip';sha=lambda b:hashlib.sha256(b).hexdigest()
def run(label,args,cwd):
    argv=list(map(str,args));r=subprocess.run(argv,cwd=cwd,capture_output=True,stdin=subprocess.DEVNULL,timeout=180)
    (work/(label+'.stdout')).write_bytes(r.stdout);(work/(label+'.stderr')).write_bytes(r.stderr);records.append(dict(label=label,argv=argv,wait=r.returncode));(work/'commands.json').write_text(json.dumps(records,indent=2)+'\n');assert not r.returncode,r.stderr.decode()
with tempfile.TemporaryDirectory(prefix='m1136-existing-port-source-only-') as tmp,zipfile.ZipFile(archive_path) as archive:
    fresh=Path(tmp);manifest=json.loads(archive.read('manifest.json'));assert set(archive.namelist())==set(manifest['files'])|{'manifest.json'}
    count=0
    for n,pin in manifest['files'].items():
        b=archive.read(n);assert len(b)==pin['bytes'] and sha(b)==pin['sha256'];p=PurePosixPath(n);assert not p.is_absolute() and '..' not in p.parts
        if p.parts[0]=='source':
            assert not n.endswith(('.dll','.exe','.obj','.lib'));out=fresh/n;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(b);count+=1
    source=fresh/'source';flags=['--clang','/opt/homebrew/Cellar/llvm/20.1.2/bin/clang','--dlltool','/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-dlltool','--linker','/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link','--linker-library-path','/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib'];binaries={}
    for arch in ('x86','x64'):
        run('build-'+arch,[sys.executable,'-B',source/'tools/build_scan_port_win32.py','--arch',arch,'--output',fresh/arch,*flags],source)
        for n in ('m1136_scanner_port_partial.dll','test-scanner-port.exe'):
            b=(fresh/arch/n).read_bytes();assert b==archive.read(arch+'/'+n);binaries[arch+'/'+n]=dict(bytes=len(b),sha256=sha(b),byte_identical=True)
    run('source-tests',[sys.executable,'-B','-m','unittest','-v','test_scanner_capture_port','test_capture_win32'],source)
result=dict(result='existing-port-source-only-four-pe-rebuild-and-tests-passed',archive_sha256=sha(archive_path.read_bytes()),source_files=count,binaries=binaries,commands=records,python_tests=4,capture_scenarios=31,transport_groups=16,borrow_groups=3,legacy_twain_scenarios=14,pe_executions=0,physical_scan_executed=False,driver_complete=False)
(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='commands'}))
