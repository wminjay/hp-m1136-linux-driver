from pathlib import Path
import ast,difflib,hashlib,json,re,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];DOCS={'GOAL.md','driver_reimplementation/README.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md'}
def sha(b):return hashlib.sha256(b).hexdigest()
def read(n):return json.loads((HERE/n).read_text())
revision=read('revision-verification.json');host=read(revision['host']+'/result.json');pi=read(revision['pi']+'/ssh.stdout');ssh=read(revision['pi']+'/ssh-result.json')
assert host['exit_code']==0 and host['python_tests']==4 and ssh['ssh_wait']==0
for k in ('transport_groups','borrow_groups','capture_scenarios'):assert host[k]==pi[k]
assert pi['capture_scenarios']==31 and all(c['wait']==0 for c in pi['commands']) and pi['pointer_bytes']==4 and not pi['usb_opened'] and not pi['services_modified'] and pi['root_invocations']==0
for pins in (host['sources'],pi['source_pins']):
    for n,pin in pins.items():assert sha((ROOT/n).read_bytes())==pin,n
previous=read('previous-source-pins.json');changed={n for n,pin in previous.items() if sha((ROOT/n).read_bytes())!=pin}
assert changed==set(revision['expected_changed_previous_inputs'])|DOCS,changed
diff=''
for n in sorted(changed):
    assert sha((HERE/'before'/n).read_bytes())==previous[n]
    diff+=''.join(difflib.unified_diff((HERE/'before'/n).read_text().splitlines(keepends=True),(ROOT/n).read_text().splitlines(keepends=True),fromfile='before/'+n,tofile='current/'+n))
(HERE/'existing-source-changes.diff').write_text(diff)
current={n:sha((ROOT/n).read_bytes()) for n in sorted(set(previous)|set(host['sources'])|DOCS)}
(HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
for arch in ('x86','x64'):
    b=read('windows-'+arch+'-current/build-result.json');v=read('windows-'+arch+'-current/static-verification.json');assert all(c['wait']==0 for c in b['commands']) and v['exports']==[['cp_acquire',1],['cp_release',2]]
    for n,pin in b['sources'].items():
        p=ROOT/n if n=='test_scanner_port_windows.c' else ROOT/'driver_reimplementation/native'/n;assert sha(p.read_bytes())==pin
    for n,pin in b['artifacts'].items():assert sha((HERE/('windows-'+arch+'-current')/n).read_bytes())==pin['sha256']
assert all(r['wait']==0 and r['assertions']==15 for r in read('abi-layout-probe-current/result.json')['records'])
package=read('package-result.json');path=ROOT/package['path'];assert path.stat().st_size==package['bytes'] and sha(path.read_bytes())==package['sha256']
independent=read('independent-source-validation/result.json');assert independent['archive_sha256']==package['sha256'] and independent['python_tests']==4 and all(c['wait']==0 for c in independent['commands'])
with zipfile.ZipFile(path) as archive:
    manifest=json.loads(archive.read('manifest.json'));assert set(archive.namelist())==set(manifest['files'])|{'manifest.json'}
    for n,pin in manifest['files'].items():
        b=archive.read(n);assert sha(b)==pin['sha256'] and len(b)==pin['bytes']
        if n.startswith('source/') and n not in ('source/BUILD.md','source/GPL-2.0.txt'):assert b==(ROOT/n[7:]).read_bytes(),n
    for n,pin in independent['binaries'].items():assert pin['byte_identical'] and sha(archive.read(n))==pin['sha256']
py=[ROOT/n for n in host['sources'] if n.endswith('.py')]+[HERE/n for n in ('validate_host.py','static_verify.py','package_revision.py','validate_source_package.py','verify_final.py')]
for p in py:ast.parse(p.read_text(),filename=str(p))
links=[n for n in re.findall(r'\]\(([^)]+)\)',(HERE/'REPORT.md').read_text()) if '://' not in n]
for n in links:
    if n!='final-check.json':assert (HERE/n).exists(),n
result=dict(result='existing-port-capture-final-checks-passed',current_inputs_pinned=len(current),expected_existing_inputs_changed=len(changed),previous_inputs_unchanged=len(previous)-len(changed),host_and_pi_current_sources_match=True,source_package_four_pe_rebuild_verified=True,source_package_sha256=package['sha256'],report_links_valid=True,report_local_links=len(links),python_syntax_valid=True,existing_port_capture=True,wia_stream_connected=False,windows_service_executions=0,pe_executions=0,physical_scan_executed=False,driver_complete=False)
(HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n')
for n in links:assert (HERE/n).exists(),n
print(json.dumps(result))
