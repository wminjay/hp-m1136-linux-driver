from pathlib import Path
import ast
import difflib
import hashlib
import json
import re
import runpy
import zipfile
import pefile

ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
DOCS={'GOAL.md','driver_reimplementation/README.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md'}


def sha(data):return hashlib.sha256(data).hexdigest()
def read(name):return json.loads((HERE/name).read_text())


revision=read('revision-verification.json')
host=read(revision['host']+'/result.json');pi=read(revision['pi']+'/ssh.stdout');ssh=read(revision['pi']+'/ssh-result.json')
assert host['hardware_groups']==pi['hardware_groups']==12
assert host['initialization_groups']==pi['initialization_groups']==12
assert host['exit_code']==0 and host['python_tests']==8 and host['item_action_scenarios']==pi['item_action_scenarios']==25 and host['real_file_deletions']==pi['real_file_deletions']==0 and host['stream_scenarios']==pi['stream_scenarios']==88 and len(pi['independent_image_decodes'])==39 and len(pi['independent_bmp_decodes'])==20 and len(pi['independent_raw_decodes'])==19 and ssh['ssh_wait']==0
suite=runpy.run_path(str(ROOT/'test_wia_acquire.py'));assert len(suite['CASES'])==88 and len(suite['OUTPUTS'])==39 and pi['independent_image_decodes']==list(suite['OUTPUTS'])
assert all(c['wait']==0 for c in pi['commands']) and pi['tree_groups']==host['tree_groups']==12 and pi['tree_string_faults']==host['tree_string_faults']==9 and pi['format_groups']==host['format_groups']==12 and pi['capability_groups']==host['capability_groups']==12 and pi['capability_allocation_faults']==host['capability_allocation_faults']==25 and pi['capability_release_faults']==host['capability_release_faults']==25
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
        if name not in DOCS and name not in changed:historical[name]=pin
for name,pin in previous.items():
    if name not in changed:historical[name]=pin
for name,pin in historical.items():assert sha((ROOT/name).read_bytes())==pin,name
current={name:sha((ROOT/name).read_bytes()) for name in sorted(set(previous)|set(host['sources'])|DOCS)}
(HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
python_files=[ROOT/name for name in host['sources'] if name.endswith('.py')]+[HERE/name for name in ('validate_host.py','package_revision.py','validate_source_package.py','static_verify.py','verify_final.py','extract_original.py')]
for path in python_files:ast.parse(path.read_text(),filename=str(path))
actions=runpy.run_path(str(ROOT/'test_wia_item_actions.py'));assert len(actions['CASES'])==25
correction=read('report-correction.json');assert sha((HERE/correction['before_copy']).read_bytes())==correction['before_sha256'] and sha((ROOT/correction['report']).read_bytes())==correction['corrected_sha256']
assert sha((ROOT/correction['product_source']).read_bytes())==correction['product_sha256'] and correction['actual_raw_extension']=='RAW' and not correction['product_behavior_changed']
report=HERE/'REPORT.md';links=re.findall(r'\]\(([^)]+)\)',report.read_text());local=[x for x in links if '://' not in x]
# This script creates its own result after all other checks; validate that
# self-reference after writing it rather than requiring a fabricated seed file.
for link in local:
    if link!='final-check.json':assert (report.parent/link).exists(),link
package=read('package-result.json');archive_path=ROOT/package['path'];assert sha(archive_path.read_bytes())==package['sha256'] and archive_path.stat().st_size==package['bytes']
independent=read('independent-source-validation/result.json');assert independent['archive_sha256']==package['sha256'] and all(c['wait']==0 for c in independent['commands'])
with zipfile.ZipFile(archive_path) as archive:
    manifest=json.loads(archive.read('manifest.json'));assert set(archive.namelist())==set(manifest['files'])|{'manifest.json'} and len(archive.namelist())==package['files']
    for name,pin in manifest['files'].items():
        data=archive.read(name);assert sha(data)==pin['sha256'] and len(data)==pin['bytes'],name
        if name.startswith('source/') and name not in ('source/BUILD.md','source/GPL-2.0.txt'):assert data==(ROOT/name[7:]).read_bytes(),name
    for name,pin in independent['binaries'].items():
        assert pin['byte_identical'] and sha(archive.read(name))==pin['sha256'],name
        assert (HERE/('windows-'+name.split('/')[0]+'-current')/name.split('/')[1]).read_bytes()==archive.read(name),name
for arch in ('x86','x64'):
    build=read('windows-'+arch+'-current/build-result.json');static=read('windows-'+arch+'-current/static-verification.json')
    assert len(static['exports'])==5 and all(c['wait']==0 for c in build['commands'])
    for name,pin in build['sources'].items():
        path=ROOT/('test_wia_com_windows.c' if name=='test_wia_com_windows.c' else 'driver_reimplementation/native/'+name)
        assert sha(path.read_bytes())==pin,name
    for name,pin in static['artifacts'].items():assert sha((HERE/('windows-'+arch+'-current')/name).read_bytes())==pin['sha256'],name
assert all(r['wait']==0 and r['assertions']==58 for r in read('abi-layout-probe-final/result.json')['records'])
original=read('original-contract.json');verified=[];data_checks=0;regions=0
source=(ROOT/'driver_reimplementation/native/wia_acquire.c').read_text()
ids=re.search(r'const uint32_t ids\[\]=\{([^}]+)\}',source).group(1)
assert [int(n,0) for n in ids.split(',')]==original['read_multiple_ids']
for arch in ('x86','x64'):
    for fact in original['originals'][arch]['guid_data'].values():
        expected=bytes.fromhex(fact['bytes']);assert expected in (HERE/('windows-'+arch+'-current')/'m1136_wia2_com_partial.dll').read_bytes()
patterns={arch:{int(c['rva'],16):c['bytes'] for c in facts['instruction_checks']} for arch,facts in original['originals'].items()}
for arch,pin in original['originals'].items():
    data=(ROOT/pin['path']).read_bytes();assert sha(data)==pin['sha256'];p=pefile.PE(data=data)
    for text,rva in pin['functional_strings'].items():
        raw=text.encode('utf-16le')+b'\0\0';assert p.get_data(int(rva,16),len(raw))==raw;data_checks+=1
    for fact in list(pin.get('guid_data',{}).values())+([pin['raw_tag']] if 'raw_tag' in pin else []):
        raw=bytes.fromhex(fact['bytes']);assert p.get_data(int(fact['rva'],16),len(raw))==raw;data_checks+=1
    for fact in pin['functions']:
        raw=p.get_data(int(fact['rva'],16),fact['bytes']);assert sha(raw)==fact['code_sha256'] and (HERE/fact['path']).is_file();regions+=1
    for rva,expected in patterns[arch].items():
        raw=bytes.fromhex(expected);assert p.get_data(rva,len(raw))==raw
        verified.append(dict(arch=arch,rva=hex(rva),bytes=expected))
(HERE/'original-instruction-verification.json').write_text(json.dumps(dict(result='two-original-branch-and-constant-byte-checks-passed',checks=verified,function_regions=regions,data_checks=data_checks,original_executions=0),indent=2)+'\n')
resources=read('resource-verification.json')
for arch,facts in resources.items():
    assert facts['original_string_table_byte_identical'] and facts['string_ids']==list(range(200,208)) and facts['language']==1033
    assert facts['string_tables']==original['originals'][arch]['string_tables']
result=dict(result='wia-item-actions-increment-final-checks-passed',report_links_valid=True,report_local_links=len(local),python_syntax_valid=True,python_files=len(python_files),current_inputs_pinned=len(current),expected_existing_inputs_changed=len(changed),historical_product_inputs_unchanged=len(historical),host_and_pi_current_sources_match=True,source_package_four_pe_rebuild_verified=True,source_package_sha256=package['sha256'],original_instruction_checks=len(verified),x86_x64_com_modules_built=True,com_interfaces=True,format_enumeration=True,capability_enumeration=True,capability_commands_connected=True,software_tree_connected=True,tree_properties_initialized=True,hardware_initialization_connected=True,wia_device_tree=True,acquisition_connected=True,item_property_writes_connected=True,item_deletion_connected=True,raw_stream_output=True,output_rotation=True,raw_format_advertised=False,full_com_lifecycle_verified=False,pe_executions=0,windows_service_executions=0,physical_scan_executed=False,driver_complete=False)
(HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n')
for link in local:assert (report.parent/link).exists(),link
print(json.dumps(result))
