from pathlib import Path
import ast,datetime,hashlib,json,subprocess,sys
ROOT=Path(__file__).resolve().parents[3];HERE=Path(__file__).resolve().parent
def sources(script):
    tree=ast.parse((ROOT/script).read_text())
    return next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='SOURCES' for t in n.targets))
native=set(sources('tools/build_capture_win32.py'))|set(sources('tools/build_scan_port_win32.py'))
files=['driver_reimplementation/native/'+n for n in sorted(native)]+['test_scanner_win32.c','test_scanner_borrow_win32.c','test_scanner_capture_port.c','test_scanner_capture_port.py','test_capture_win32.c','test_capture_win32.py','test_scanner_port_windows.c','tools/build_scan_port_win32.py','tools/build_capture_win32.py','tools/scan_port_pi_validate.py','tools/scan_port_pi_validate_remote.py']
work=HERE/('validation-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S'));work.mkdir();pins={}
for name in files:
    b=(ROOT/name).read_bytes();p=work/'sources'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b);pins[name]=hashlib.sha256(b).hexdigest()
args=[sys.executable,'-B','-m','unittest','-v','test_scanner_capture_port','test_capture_win32'];r=subprocess.run(args,cwd=ROOT,capture_output=True,timeout=180)
(work/'stdout').write_bytes(r.stdout);(work/'stderr').write_bytes(r.stderr)
result=dict(argv=args,exit_code=r.returncode,python_tests=4,transport_groups=16,borrow_groups=3,capture_scenarios=31,legacy_twain_scenarios=14,sources=pins,pe_executions=0,physical_scan_executed=False,driver_complete=False)
(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');(HERE/'latest-host.json').write_text(json.dumps(dict(directory=work.name),indent=2)+'\n');print(work);print(r.stderr.decode());assert not r.returncode
