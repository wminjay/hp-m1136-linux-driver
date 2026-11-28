from pathlib import Path
import ast
import difflib
import hashlib
import json
import re
import zipfile
import pefile

ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
DOCS={'GOAL.md','driver_reimplementation/README.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md'}


def sha(data):return hashlib.sha256(data).hexdigest()
def read(name):return json.loads((HERE/name).read_text())


revision=read('revision-verification.json')
host=read(revision['host']+'/result.json');pi=read(revision['pi']+'/ssh.stdout');ssh=read(revision['pi']+'/ssh-result.json')
assert host['exit_code']==0 and host['python_tests']==2 and ssh['ssh_wait']==0
assert all(c['wait']==0 for c in pi['commands']) and pi['format_groups']==host['format_groups']==12 and pi['capability_groups']==host['capability_groups']==12 and pi['capability_allocation_faults']==host['capability_allocation_faults']==25 and pi['capability_release_faults']==host['capability_release_faults']==25
assert pi['pointer_bytes']==4 and not pi['usb_opened'] and not pi['services_modified'] and pi['root_invocations']==0
for key in ('property_groups','property_requests','method_routes','concurrent_reference_cycles'):assert host[key]==pi[key]
for pins in (host['sources'],pi['source_pins']):
    for name,pin in pins.items():assert sha((ROOT/name).read_bytes())==pin,name
previous=read('previous-source-pins.json')
changed={name for name,pin in previous.items() if sha((ROOT/name).read_bytes())!=pin}
assert changed==set(revision['expected_changed_previous_inputs'])|DOCS,changed
diff=''
for name in sorted(changed):
    diff+=''.join(difflib.unified_diff((HERE/'before'/name).read_text().splitlines(keepends=True),(ROOT/name).read_text().splitlines(keepends=True),fromfile='before/'+name,tofile='current/'+name))
(HERE/'existing-source-changes.diff').write_text(diff)
historical={}
for source in ('wia-properties/previous-source-pins.json','wia-com/previous-source-pins.json'):
    for name,pin in json.loads((HERE.parent/source).read_text()).items():
        if name not in DOCS:historical[name]=pin
for name,pin in previous.items():
    if name not in changed:historical[name]=pin
for name,pin in historical.items():assert sha((ROOT/name).read_bytes())==pin,name
current={name:sha((ROOT/name).read_bytes()) for name in sorted(set(host['sources'])|DOCS)}
(HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
python_files=[ROOT/name for name in host['sources'] if name.endswith('.py')]+[HERE/name for name in ('validate_host.py','package_revision.py','validate_source_package.py','static_verify.py','verify_final.py')]
for path in python_files:ast.parse(path.read_text(),filename=str(path))
report=HERE/'REPORT.md';links=re.findall(r'\]\(([^)]+)\)',report.read_text());local=[x for x in links if '://' not in x]
for link in local:assert (report.parent/link).exists(),link
package=read('package-result.json');archive_path=ROOT/package['path'];assert sha(archive_path.read_bytes())==package['sha256'] and archive_path.stat().st_size==package['bytes']
independent=read('independent-source-validation/result.json');assert independent['archive_sha256']==package['sha256'] and all(c['wait']==0 for c in independent['commands'])
with zipfile.ZipFile(archive_path) as archive:
    manifest=json.loads(archive.read('manifest.json'));assert set(archive.namelist())==set(manifest['files'])|{'manifest.json'} and len(archive.namelist())==package['files']
    for name,pin in manifest['files'].items():
        data=archive.read(name);assert sha(data)==pin['sha256'] and len(data)==pin['bytes'],name
        if name.startswith('source/') and name not in ('source/BUILD.md','source/GPL-2.0.txt'):assert data==(ROOT/name[7:]).read_bytes(),name
    for name,pin in independent['binaries'].items():
        assert pin['byte_identical'] and sha(archive.read(name))==pin['sha256'],name
        assert (HERE/('windows-'+name.split('/')[0])/name.split('/')[1]).read_bytes()==archive.read(name),name
for arch in ('x86','x64'):
    build=read('windows-'+arch+'/build-result.json');static=read('windows-'+arch+'/static-verification.json')
    assert len(static['exports'])==5 and all(c['wait']==0 for c in build['commands'])
    for name,pin in build['sources'].items():
        path=ROOT/('test_wia_com_windows.c' if name=='test_wia_com_windows.c' else 'driver_reimplementation/native/'+name)
        assert sha(path.read_bytes())==pin,name
    for name,pin in static['artifacts'].items():assert sha((HERE/('windows-'+arch)/name).read_bytes())==pin['sha256'],name
assert all(r['wait']==0 and r['assertions']==18 for r in read('abi-layout-probe/result.json')['records'])
original=read('original-contract.json');verified=[]
patterns={'x86': {32461: '395f20', 32775: '83e001', 32780: 'f6c102', 32484: '68ca000000', 32489: '68c8000000', 32560: '68cd000000', 32565: '68cc000000', 32633: '68cb000000', 32638: '68c9000000', 32706: '68cf000000', 32711: '68ce000000', 16260: 'be04010000'}, 'x64': {39683: '395940', 39704: '41b9ca000000', 39792: '41b9cd000000', 39866: '41b9cb000000', 39940: '41b9cf000000', 40007: '83e001', 40012: '40f6c602', 19619: 'ba04010000'}}
for arch,pin in original['originals'].items():
    data=(ROOT/pin['path']).read_bytes();assert sha(data)==pin['sha256'];p=pefile.PE(data=data)
    for rva,expected in patterns[arch].items():
        raw=bytes.fromhex(expected);assert p.get_data(rva,len(raw))==raw
        verified.append(dict(arch=arch,rva=hex(rva),bytes=expected))
(HERE/'original-instruction-verification.json').write_text(json.dumps(dict(result='two-original-branch-and-constant-byte-checks-passed',checks=verified,original_executions=0),indent=2)+'\n')
resources=read('resource-verification.json')
for arch,facts in resources.items():
    assert facts['original_string_table_byte_identical'] and facts['string_ids']==list(range(200,208)) and facts['language']==1033
    assert facts['string_tables']==original['originals'][arch]['string_tables']
result=dict(result='wia-capabilities-increment-final-checks-passed',report_links_valid=True,report_local_links=len(local),python_syntax_valid=True,python_files=len(python_files),current_inputs_pinned=len(current),expected_existing_inputs_changed=len(changed),historical_product_inputs_unchanged=len(historical),host_and_pi_current_sources_match=True,source_package_four_pe_rebuild_verified=True,source_package_sha256=package['sha256'],original_instruction_checks=len(verified),x86_x64_com_modules_built=True,com_interfaces=True,format_enumeration=True,capability_enumeration=True,capability_commands_connected=False,hardware_initialization_connected=False,wia_device_tree=False,acquisition_connected=False,full_com_lifecycle_verified=False,pe_executions=0,windows_service_executions=0,physical_scan_executed=False,driver_complete=False)
(HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
