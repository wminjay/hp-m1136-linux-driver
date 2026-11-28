from pathlib import Path
import hashlib
import json
import zipfile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
payload={}
host_directory=json.loads((HERE/'latest-host.json').read_text())['directory']
host=json.loads((HERE/host_directory/'result.json').read_text())
for name in host['sources']:
    if name in ('tools/wia_com_pi_validate.py','tools/wia_com_pi_validate_remote.py'):continue
    payload['source/'+name]=(ROOT/name).read_bytes()
for prefix in ('','source/'):
    payload[prefix+'BUILD.md']=(HERE/'package/BUILD.md').read_bytes()
    with zipfile.ZipFile(ROOT/'analysis/reimplementation/wia-properties/m1136-wia-properties-partial.zip') as old:
        payload[prefix+'GPL-2.0.txt']=old.read('GPL-2.0.txt')
for arch in ('x86','x64'):
    directory=HERE/('windows-'+arch+'-current')
    for name in ('m1136_wia2_com_partial.dll','test-wia-com.exe'):payload[arch+'/'+name]=(directory/name).read_bytes()
    for name in ('build-result.json','static-verification.json','DllGetClassObject.asm'):payload['evidence/'+arch+'-'+name]=(directory/name).read_bytes()
revision=json.loads((HERE/'revision-verification.json').read_text())
for label,path in [('host-result.json',HERE/revision['host']/'result.json'),('pi-result.json',HERE/revision['pi']/'ssh.stdout'),('abi-layout-probe.json',HERE/'abi-layout-probe-final/result.json'),('original-contract.json',HERE/'original-contract.json'),('revision-verification.json',HERE/'revision-verification.json'),('resource-verification.json',HERE/'resource-verification.json')]:payload['evidence/'+label]=path.read_bytes()
manifest=dict(result='partial-wia-com-source-package',files={n:dict(bytes=len(d),sha256=hashlib.sha256(d).hexdigest()) for n,d in sorted(payload.items())},com_interfaces=True,format_enumeration=True,capability_enumeration=True,capability_commands_connected=True,software_tree_connected=True,tree_properties_initialized=True,hardware_initialization_connected=True,wia_device_tree=True,acquisition_connected=True,item_property_writes_connected=True,item_deletion_connected=True,raw_stream_output=True,output_rotation=True,raw_format_advertised=False,pe_executions=0,physical_scan_executed=False,driver_complete=False)
payload['manifest.json']=(json.dumps(manifest,indent=2)+'\n').encode();path=HERE/'m1136-wia-item-actions-partial.zip'
with zipfile.ZipFile(path,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
    for name,data in sorted(payload.items()):
        info=zipfile.ZipInfo(name,date_time=(2026,11,26,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o100644<<16;archive.writestr(info,data)
r=dict(path=str(path.relative_to(ROOT)),bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),files=len(payload),source_files=sum(n.startswith('source/') for n in payload),com_interfaces=True,format_enumeration=True,capability_enumeration=True,capability_commands_connected=True,software_tree_connected=True,tree_properties_initialized=True,hardware_initialization_connected=True,wia_device_tree=True,acquisition_connected=True,item_property_writes_connected=True,item_deletion_connected=True,raw_stream_output=True,output_rotation=True,raw_format_advertised=False,pe_executions=0,physical_scan_executed=False,driver_complete=False)
(HERE/'package-result.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r))
