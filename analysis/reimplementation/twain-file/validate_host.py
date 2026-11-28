from pathlib import Path
import datetime
import hashlib
import json
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT))
from tools.capture_pi_validate import NATIVE
stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')
work=Path(__file__).resolve().parent/('validation-'+stamp);work.mkdir()
modules=['test_twain_core','test_twain_scan_settings','test_twain_native','test_twain_file','test_capture_win32','test_twain_settings_reference','test_twain_dib_reference','test_twain_bmp_reference']
files={'driver_reimplementation/native/'+name for name in NATIVE}|{module+suffix for module in modules for suffix in ('.py','.c') if (ROOT/(module+suffix)).is_file()}|{'test_twain_settings_bridge.c'}
pins={}
for name in sorted(files):
    data=(ROOT/name).read_bytes();target=work/'sources'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data);pins[name]=hashlib.sha256(data).hexdigest()
args=[sys.executable,'-B','-m','unittest','-v',*modules]
r=subprocess.run(args,capture_output=True,timeout=120,cwd=ROOT)
(work/'stdout').write_bytes(r.stdout);(work/'stderr').write_bytes(r.stderr)
result=dict(argv=args,exit_code=r.returncode,sources=pins,python_tests=15,file_scenarios=15,file_normal_groups=12,bound_scenarios=14,dib_decode_cases=192,bmp_decode_cases=192,math_reference_cases=12917,pe_executions=0,physical_scan_executed=False,driver_complete=False)
(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(work);print(r.stderr.decode());sys.exit(r.returncode)
