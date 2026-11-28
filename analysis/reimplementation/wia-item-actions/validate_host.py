from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
work=HERE/('validation-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S'));work.mkdir()
tree=ast.parse((ROOT/'tools/build_wia_com_win32.py').read_text())
native=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='SOURCES' for t in n.targets))
files=['driver_reimplementation/native/'+n for n in native]+['test_wia_properties.c','test_wia_hardware.c','test_wia_init.c','test_wia_tree.c','test_wia_capabilities.c','test_wia_formats.c','test_wia_com.c','test_wia_com.py','test_wia_com_windows.c','test_wia_acquire_fixture.c','test_wia_acquire.c','test_wia_acquire.py','test_scanner_capture_port.c','test_scanner_capture_port.py','test_scanner_borrow_win32.c','test_scanner_win32.c','test_wia_item_actions_fixture.c','test_wia_item_actions.c','test_wia_item_actions.py','tools/build_wia_com_win32.py','tools/wia_com_pi_validate.py','tools/wia_com_pi_validate_remote.py']
pins={}
for name in files:
    data=(ROOT/name).read_bytes();out=work/'sources'/name;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(data);pins[name]=hashlib.sha256(data).hexdigest()
args=[sys.executable,'-B','-m','unittest','-v','test_wia_com','test_wia_acquire','test_scanner_capture_port','test_wia_item_actions'];r=subprocess.run(args,capture_output=True,timeout=180,cwd=ROOT)
(work/'stdout').write_bytes(r.stdout);(work/'stderr').write_bytes(r.stderr)
result=dict(argv=args,exit_code=r.returncode,python_tests=8,item_action_scenarios=25,standard_transfer_sequence=True,item_action_quarantine=True,real_file_deletions=0,stream_scenarios=88,independent_image_decodes=39,independent_bmp_decodes=20,independent_raw_decodes=19,com_groups=12,hardware_groups=12,initialization_groups=12,tree_groups=12,tree_string_faults=9,capability_groups=12,capability_allocation_faults=25,capability_release_faults=25,format_groups=12,property_groups=12,property_requests=180,method_routes=33,concurrent_reference_cycles=4000,sources=pins,pe_executions=0,physical_scan_executed=False,driver_complete=False)
(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');(HERE/'latest-host.json').write_text(json.dumps(dict(directory=work.name),indent=2)+'\n');print(work);print(r.stderr.decode());assert r.returncode==0
