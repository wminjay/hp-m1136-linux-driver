from pathlib import Path
import ast,difflib,hashlib,json,re,zipfile
ROOT=Path(__file__).resolve().parents[3];HERE=Path(__file__).resolve().parent
DOCS={'GOAL.md','driver_reimplementation/README.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md'}
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
previous=read(HERE/'previous-source-pins.json');changed={n for n,pin in previous.items() if sha((ROOT/n).read_bytes())!=pin};assert changed==DOCS,changed
diff=''.join(''.join(difflib.unified_diff((HERE/'before'/n).read_text().splitlines(keepends=True),(ROOT/n).read_text().splitlines(keepends=True),fromfile='before/'+n,tofile='current/'+n)) for n in sorted(changed))
(HERE/'existing-source-changes.diff').write_text(diff)
hostdir=read(HERE/'latest-host.json')['directory'];host=read(HERE/hostdir/'result.json')
assert all(c['wait']==0 and 'Ran 323 tests' in c['stderr'] and c['stderr'].rstrip().endswith('OK') for c in host['commands'])
for n,pin in host['sources'].items():assert sha((ROOT/n).read_bytes())==pin,n
for part in ('preflight/20261126-181035-9ffe79','preparation/20261126-181836-b1f24f','execution/20261126-182039-5f9d65','collection/20261126-182314-5884c3','source-only-pi/20261126-182808-f84286'):
 p=HERE/part;receipt=read(p/'ssh-result.json');assert receipt['ssh_wait']==0 and not (p/'ssh.stderr').read_bytes()
 for name in ('ssh.stdout','ssh.stderr'):
  b=(p/name).read_bytes();assert receipt[name]==dict(bytes=len(b),sha256=sha(b))
preparation=HERE/'preparation/20261126-181836-b1f24f';rows=[json.loads(line) for line in (preparation/'ssh.stdout').read_bytes().splitlines()];assert rows[0]['returncode']==0 and rows[1]['model_tests']==dict(tests=36,success=True,skips=0)
ready=rows[1]
from tools.scan_configure_package import SOURCES
for name in SOURCES:assert (preparation/'package'/name).read_bytes()==(ROOT/name).read_bytes(),name
execution=HERE/'execution/20261126-182039-5f9d65';outer=read(execution/'ssh.stdout');assert outer['root_wait']==0 and not outer['root_stderr']
root=json.loads(outer['root_stdout']);assert root==read(execution/'root-result.json') and root['services_restored'] and root['child_wait']==130 and root['scan_started'] is False
assert root['verification']['classification']=='known-settings-acknowledged-released-without-start' and root['verification']['set_acknowledged'] and root['verification']['start_sent'] is False
assert all(r['ActiveState']=='active' and r['SubState']=='running' for r in root['units'].values())
from tools.scan_configure_verify import verify
import os
received=execution/'received';stdout=(received/'root/child.stdout').read_bytes();stderr=(received/'root/child.stderr').read_bytes();external=json.loads(stdout)
checked=verify(received/'output',stdout,stderr,root['child_wait'],external['plan'],expected_ids=(os.geteuid(),os.getegid()))
assert checked['manifest_sha256']==root['verification']['manifest_sha256'] and sha(stdout)==root['child_stdout_sha256']
assessment=read(execution/'assessment.json');assert assessment['native_calls']==14 and assessment['confirmed_out_bytes']==assessment['confirmed_in_bytes']==228 and not assessment['image_captured'] and not assessment['settings_readback_performed']
package=read(HERE/'package-result.json');archive=ROOT/package['path'];assert sha(archive.read_bytes())==package['sha256'] and archive.stat().st_size==package['bytes']
proof=read(HERE/'source-only-pi/20261126-182808-f84286/ssh.stdout');assert proof['archive_sha256']==package['sha256'] and proof['native_byte_identical'] and proof['model_tests']==36 and proof['source_files']==package['source_files']==51
assert all(c['wait']==0 for c in proof['commands']) and not proof['native_library_loaded'] and not proof['usb_opened'] and not proof['services_modified'] and proof['root_invocations']==0
with zipfile.ZipFile(archive) as z:
 manifest=json.loads(z.read('manifest.json'));assert set(z.namelist())==set(manifest['files'])|{'manifest.json'} and len(z.namelist())==package['files']
 for name,fact in manifest['files'].items():
  data=z.read(name);assert len(data)==fact['bytes'] and sha(data)==fact['sha256']
  if name.startswith('source/') and name not in ('source/BUILD.md','source/GPL-2.0.txt'):assert data==(ROOT/name[7:]).read_bytes(),name
 native=z.read('native/libscan_usb_linux.so');assert sha(native)==proof['native_sha256']==package['native_library_sha256'] and native==(received/'libscan_usb_linux.so').read_bytes()
# All old scanner capture inputs, including the already prepared image entry,
# remain byte-identical. This increment adds a separate guarded profile.
from tools.scan_capture_package import SOURCES as OLD_CAPTURE_SOURCES
old=ROOT/'analysis/reimplementation/scan-usb/capture-entry-prep/20261126-095913-20997b/package'
for name in OLD_CAPTURE_SOURCES:assert (ROOT/name).read_bytes()==(old/name).read_bytes(),name
current={n:sha((ROOT/n).read_bytes()) for n in sorted(set(previous)|set(host['sources'])|DOCS)}
(HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
for name in host['sources']:
 if name.endswith('.py'):ast.parse((ROOT/name).read_text())
for name in ('assess.py','verify_final.py'):ast.parse((HERE/name).read_text())
report=HERE/'REPORT.md';links=re.findall(r'\]\(([^)]+)\)',report.read_text());local=[s for s in links if '://' not in s]
for name in local:
 if name!='final-check.json':assert (HERE/name).exists(),name
result=dict(result='real-scan-configuration-increment-verified',current_inputs_pinned=len(current),previous_inputs=len(previous),previous_product_inputs_unchanged=len(previous)-len(DOCS),only_previous_documents_changed=True,old_capture_entry_inputs_unchanged=len(OLD_CAPTURE_SOURCES),local_checks_per_mode=323,pi_model_tests=36,pi_source_only_tests=36,archive_sha256=package['sha256'],native_source_only_rebuild_byte_identical=True,real_configuration_transaction=True,confirmed_out_bytes=228,confirmed_in_bytes=228,native_calls=14,child_wait=130,root_wait=0,ssh_wait=0,services_restored=True,start_sent=False,image_captured=False,settings_readback_performed=False,windows_executions=0,report_links_valid=True,report_local_links=len(local),driver_complete=False)
(HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n')
for name in local:assert (HERE/name).exists(),name
print(json.dumps(result))
