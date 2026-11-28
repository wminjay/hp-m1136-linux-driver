from pathlib import Path
import hashlib
import json
import zipfile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
payload={}
for name in ('wia_properties.h','wia_properties.c','wia_services_win32.h','wia_services_win32.c','wia_formats.h','wia_formats.c','wia_capabilities.h','wia_capabilities.c','wia_capabilities.rc','wia_tree.h','wia_tree.c','wia_tree_win32.h','wia_tree_win32.c','wia_init.h','wia_init.c','wia_init_win32.h','wia_init_win32.c','wia_hardware.h','wia_hardware.c','wia_hardware_win32.h','wia_hardware_win32.c','wia_com.h','wia_com.c','wia_com_win32.h','wia_com_win32.c'):
    payload['source/driver_reimplementation/native/'+name]=(ROOT/'driver_reimplementation/native'/name).read_bytes()
for name in ('test_wia_properties.c','test_wia_hardware.c','test_wia_init.c','test_wia_tree.c','test_wia_capabilities.c','test_wia_formats.c','test_wia_com.c','test_wia_com.py','test_wia_com_windows.c','tools/build_wia_com_win32.py'):
    payload['source/'+name]=(ROOT/name).read_bytes()
for prefix in ('','source/'):
    payload[prefix+'BUILD.md']=(HERE/'package/BUILD.md').read_bytes()
    with zipfile.ZipFile(ROOT/'analysis/reimplementation/wia-properties/m1136-wia-properties-partial.zip') as old:
        payload[prefix+'GPL-2.0.txt']=old.read('GPL-2.0.txt')
for arch in ('x86','x64'):
    directory=HERE/('windows-'+arch)
    for name in ('m1136_wia2_com_partial.dll','test-wia-com.exe'):payload[arch+'/'+name]=(directory/name).read_bytes()
    for name in ('build-result.json','static-verification.json','DllGetClassObject.asm'):payload['evidence/'+arch+'-'+name]=(directory/name).read_bytes()
revision=json.loads((HERE/'revision-verification.json').read_text())
for label,path in [('host-result.json',HERE/revision['host']/'result.json'),('pi-result.json',HERE/revision['pi']/'ssh.stdout'),('abi-layout-probe.json',HERE/'abi-layout-probe/result.json'),('original-contract.json',HERE/'original-contract.json'),('revision-verification.json',HERE/'revision-verification.json'),('resource-verification.json',HERE/'resource-verification.json')]:payload['evidence/'+label]=path.read_bytes()
manifest=dict(result='partial-wia-com-source-package',files={n:dict(bytes=len(d),sha256=hashlib.sha256(d).hexdigest()) for n,d in sorted(payload.items())},com_interfaces=True,format_enumeration=True,capability_enumeration=True,capability_commands_connected=True,software_tree_connected=True,tree_properties_initialized=True,hardware_initialization_connected=True,wia_device_tree=True,acquisition_connected=False,pe_executions=0,physical_scan_executed=False,driver_complete=False)
payload['manifest.json']=(json.dumps(manifest,indent=2)+'\n').encode();path=HERE/'m1136-wia-hardware-partial.zip'
with zipfile.ZipFile(path,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
    for name,data in sorted(payload.items()):
        info=zipfile.ZipInfo(name,date_time=(2026,11,26,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o100644<<16;archive.writestr(info,data)
r=dict(path=str(path.relative_to(ROOT)),bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),files=len(payload),source_files=sum(n.startswith('source/') for n in payload),com_interfaces=True,format_enumeration=True,capability_enumeration=True,capability_commands_connected=True,software_tree_connected=True,tree_properties_initialized=True,hardware_initialization_connected=True,wia_device_tree=True,acquisition_connected=False,pe_executions=0,physical_scan_executed=False,driver_complete=False)
(HERE/'package-result.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r))
