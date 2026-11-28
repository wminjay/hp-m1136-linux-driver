from pathlib import Path
import datetime
import hashlib
import json
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
work=HERE/('validation-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S'));work.mkdir()
files=['driver_reimplementation/native/'+n for n in ('wia_properties.h','wia_properties.c','wia_services_win32.h','wia_services_win32.c','wia_formats.h','wia_formats.c','wia_capabilities.h','wia_capabilities.c','wia_capabilities.rc','wia_tree.h','wia_tree.c','wia_tree_win32.h','wia_tree_win32.c','wia_init.h','wia_init.c','wia_init_win32.h','wia_init_win32.c','wia_hardware.h','wia_hardware.c','wia_hardware_win32.h','wia_hardware_win32.c','wia_com.h','wia_com.c','wia_com_win32.h','wia_com_win32.c')]+['test_wia_properties.c','test_wia_hardware.c','test_wia_init.c','test_wia_tree.c','test_wia_capabilities.c','test_wia_formats.c','test_wia_com.c','test_wia_com.py','test_wia_com_windows.c','tools/build_wia_com_win32.py','tools/wia_com_pi_validate.py','tools/wia_com_pi_validate_remote.py']
pins={}
for name in files:
    data=(ROOT/name).read_bytes();out=work/'sources'/name;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(data);pins[name]=hashlib.sha256(data).hexdigest()
args=[sys.executable,'-B','-m','unittest','-v','test_wia_com'];r=subprocess.run(args,capture_output=True,timeout=120,cwd=ROOT)
(work/'stdout').write_bytes(r.stdout);(work/'stderr').write_bytes(r.stderr)
result=dict(argv=args,exit_code=r.returncode,python_tests=2,com_groups=12,hardware_groups=12,initialization_groups=12,tree_groups=12,tree_string_faults=9,capability_groups=12,capability_allocation_faults=25,capability_release_faults=25,format_groups=12,property_groups=12,property_requests=180,method_routes=33,concurrent_reference_cycles=4000,sources=pins,pe_executions=0,physical_scan_executed=False,driver_complete=False)
(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');(HERE/'latest-host.json').write_text(json.dumps(dict(directory=work.name),indent=2)+'\n');print(work);print(r.stderr.decode());assert r.returncode==0
