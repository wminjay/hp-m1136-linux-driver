from pathlib import Path
import datetime
import hashlib
import json
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
work=HERE/('validation-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S'));work.mkdir()
files=['driver_reimplementation/native/wia_properties.h','driver_reimplementation/native/wia_properties.c','driver_reimplementation/native/wia_services_win32.h','driver_reimplementation/native/wia_services_win32.c','test_wia_properties.c','test_wia_properties.py','test_wia_windows.c','tools/build_wia_properties_win32.py','tools/wia_properties_pi_validate.py','tools/wia_properties_pi_validate_remote.py']
pins={}
for name in files:
    data=(ROOT/name).read_bytes();target=work/'sources'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data);pins[name]=hashlib.sha256(data).hexdigest()
argv=[sys.executable,'-B','-m','unittest','-v','test_wia_properties']
r=subprocess.run(argv,capture_output=True,timeout=90,cwd=ROOT);(work/'stdout').write_bytes(r.stdout);(work/'stderr').write_bytes(r.stderr)
result=dict(exit_code=r.returncode,argv=argv,python_tests=2,groups_per_native_fixture=12,requests_per_native_fixture=180,sources=pins,pe_executions=0,physical_scan_executed=False,driver_complete=False)
(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');(HERE/'latest-host.json').write_text(json.dumps({'directory':work.name},indent=2)+'\n');print(work);print(r.stderr.decode());assert r.returncode==0
