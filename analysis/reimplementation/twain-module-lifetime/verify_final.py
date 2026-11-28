"""Audit module-reference implementation, frozen inputs and completed receipts."""
from pathlib import Path
import base64,hashlib,json,runpy,struct,subprocess,zipfile
import pefile
from capture_wire import verify
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(path):return json.loads(path.read_bytes())
def sha(raw):return hashlib.sha256(raw).hexdigest()
def pin(raw):return dict(bytes=len(raw),sha256=sha(raw))
def check(path,item):assert pin(path.read_bytes())=={k:item[k] for k in ('bytes','sha256')},str(path)
def receipt(directory):
 receipt=read(directory/'ssh-result.json');assert receipt['ssh_wait']==0 and not receipt['ssh.stderr']['bytes']
 for name in ('stdout','stderr'):check(directory/('ssh.'+name),receipt['ssh.'+name])
 wire=read(directory/'ssh.stdout');result=read(directory/'result.json');assert result['uid']==1000 and not result['root_invocations'];assert all(not c['wait'] and not c['stderr']['bytes'] for c in result['commands'])
 for name in ('USB_opened','services_modified','documents_accessed','Windows_execution','VM_mutations','Windows_GDI_executed','driver_complete'):assert result[name] is False
 for name,item in result['artifacts'].items():
  path=directory/'binaries'/name;raw=path.read_bytes();check(path,item)
  assert raw==base64.b64decode(wire['artifacts'][name]['data'],validate=True) and raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40
  command=subprocess.run(['/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-readelf','-d',str(path)],capture_output=True,timeout=20);assert not command.returncode and not command.stderr
  needed=[line.split('[')[1].split(']')[0] for line in command.stdout.decode().splitlines() if '(NEEDED)' in line];assert set(needed)<={'libc.so.6','libgcc_s.so.1','libpthread.so.0'};item['needed']=needed
 assert result['source_pins']==wire['source_pins']==read(directory/'source-pins.json')
 for name,h in result['source_pins'].items():assert sha((ROOT/name).read_bytes())==sha((directory/'sources'/name).read_bytes())==h,name
 return result,wire
def main():
 old=HERE.parent/'twain-async-capture';previous=read(HERE/'previous-source-pins.json');base=read(HERE/'baseline.json');assert previous==read(old/'current-source-pins.json') and len(previous)==569 and base['new_sources']==[];changed=[]
 for name,h in previous.items():
  if sha((ROOT/name).read_bytes())!=h:assert name in base['planned_changes'] and sha((HERE/'before'/name).read_bytes())==h,name;changed.append(name)
 assert len(changed)==17 and set(changed)==set(base['planned_changes']);old_evidence=read(old/'evidence-pins.json')
 for name,item in old_evidence.items():check(old/name,item)
 pi,wire=receipt(HERE/'pi-native');assert (len(pi['commands']),pi['unit_cases'],pi['unit_builds'],pi['bound_cases'],pi['event_cases'],len(pi['artifacts']))==(538,32,2,450,{'32':620,'64':80},4)
 assert len(runpy.run_path(str(ROOT/'test_twain_async.py'))['CASES'])==32
 for bits in ('32','64'):assert (HERE/'pi-native'/('events-'+bits+'.output')).read_bytes()==base64.b64decode(wire['event_vectors'][bits],validate=True)==(HERE.parent/'twain-dsm-events'/('original-events-'+bits+'.bin')).read_bytes()
 host=read(HERE/'capture-host/result.json');assert (host['commands'],host['frames'],host['independent_images_decoded'],host['bytes'])==(204,408,204,3235060);frozen=HERE.parent/'twain-indexed-capture';cases=read(frozen/'capture-cases.json');pixels=(frozen/'original-capture-vectors.bin').read_bytes()
 for name,h in host['source_pins'].items():assert sha((ROOT/name).read_bytes())==sha((HERE/'capture-host/sources'/name).read_bytes())==h,name
 for row in host['rows']:
  path=HERE/'capture-host'/(row['name']+'.stdout');check(path,row);raw=path.read_bytes();assert raw==(old/'capture-host'/(row['name']+'.stdout')).read_bytes() and not path.with_suffix('.stderr').read_bytes();index,xfer=map(int,row['name'].removeprefix('handle-').split('-')[1:]);checked=verify(raw,cases[index],xfer,pixels);assert all(checked[k]==row[k] for k in checked)
 windows=read(HERE/'windows-results.json');audit=read(HERE/'instruction-audits.json');assert len(windows)==14 and len(audit['changed'])==4 and len(audit['unchanged'])==12;PEs=0
 for row in windows:
  assert not row['wait'] and not row['Windows_execution'];label=row['kind']+'-'+row['arch'];work=HERE/'windows'/label;build=read(work/'build-result.json');assert all(not c['returncode'] for c in build['commands'])
  for name,h in build['sources'].items():path=ROOT/name if (ROOT/name).is_file() else ROOT/'driver_reimplementation/native'/name;assert sha(path.read_bytes())==h,name
  for name,item in row['artifacts'].items():
   check(work/name,item);assert ((work/name).read_bytes()==(old/'windows'/label/name).read_bytes())==(not name.endswith('.ds'));PEs+=1
   if name.endswith('.ds'):
    pe=pefile.PE(str(work/name));assert [symbol.name for symbol in pe.DIRECTORY_ENTRY_EXPORT.symbols]==[b'DS_Entry'];pe.close()
   if row['kind']=='capture':assert {'GetModuleHandleExW','FreeLibrary','CreateThread','SetEvent'}<=set(item['imports']['KERNEL32.dll']) and 'TerminateThread' not in item['imports']['KERNEL32.dll']
 assert PEs==16 and all(not row['SSE_operands'] for row in audit['artifacts'] if row['arch']=='x86')
 abi=read(HERE/'PE-module-results.json');assert abi['total_calls']==74 and abi['worker_callbacks']==4 and len(abi['rows'])==10 and not abi['Windows_execution'];assert {(r['bits'],r['mode']) for r in abi['rows']}=={(b,m) for b in (32,64) for m in range(5)}
 for row in abi['rows']:
  path=HERE/'windows'/('capture-x86' if row['bits']==32 else 'capture-x64')/'m1136_twain_capture_partial.ds';assert sha(path.read_bytes())==row['PE_sha256'] and not row['real_USB_imports_called'];assert all(row[k] for k in ('created_handles_closed_exactly_once','full_width_handles_and_pointer_arguments','volatile_import_registers_clobbered','callee_integer_and_x64_XMM_registers_preserved','stack_and_shadow_space_guards_passed'))
  mode=row['mode'];assert row['module_gets']==1 and row['module_free_attempts']==(mode!=3) and row['counted_module_reference_retained']==(mode==4) and row['external_caller_reference_dropped_during_worker']==(mode in (0,4))
 delivery=read(HERE/'source-rebuild-result.json');check(ROOT/delivery['path'],delivery['archive']);assert (delivery['files'],delivery['isolated_tests'])==(116,65) and b'Ran 65 tests' in (HERE/'source-tests.stderr').read_bytes() and b'\nOK\n' in (HERE/'source-tests.stderr').read_bytes()
 with zipfile.ZipFile(ROOT/delivery['path']) as archive:
  assert len(archive.namelist())==116 and not any(name.lower().endswith(('.dll','.exe','.ds','.sys','.lib','.so','.dylib','.iso')) for name in archive.namelist())
  for name,item in json.loads(archive.read('SOURCE-PINS.json')).items():
   raw=archive.read(name);assert pin(raw)==item and raw==(HERE/'source-only-rebuild'/name).read_bytes()
   if name not in ('COPYING','BUILD.md','README.md'):assert raw==(ROOT/name).read_bytes(),name
  assert archive.read('BUILD.md')==(HERE/'BUILD.md').read_bytes()
 count=0
 for row in delivery['builds']:
  assert not row['wait'] and row['source_pins_match'] and row['PE_byte_identical']
  for name,item in row['artifacts'].items():check(HERE/'source-rebuild-builds'/(row['kind']+'-'+row['arch'])/name,item);count+=1
 assert count==16
 for name in ('capture-run.stderr','windows-run.stderr','delivery-run.stderr','Pi-run.stderr','PE-module.stderr'):assert not (HERE/name).read_bytes(),name
 assert b'Ran 4 tests' in (HERE/'current-tests.stderr').read_bytes() and b'\nOK\n' in (HERE/'current-tests.stderr').read_bytes()
 vm=read(HERE/'windows-vm-status.json');assert vm['wait']==0 and vm['stdout']=='paused\n' and vm['read_only'] and not vm['VM_mutations']
 report=(HERE/'REPORT.md').read_text();assert delivery['archive']['sha256'] in report and '未完成' in report and '32' in report and pi['directory'] in report
 sources={name:sha((ROOT/name).read_bytes()) for name in sorted(previous)};assert len(sources)==569;(HERE/'current-source-pins.json').write_text(json.dumps(sources,indent=2)+'\n')
 evidence={str(path.relative_to(HERE)):pin(path.read_bytes()) for path in sorted(HERE.rglob('*')) if path.is_file() and path.name not in ('evidence-pins.json','final-check.json')};(HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
 result=dict(result='PASS-counted-self-module-reference-through-async-worker-result-page-and-unknown-ownership-NOT-native-Windows-unload-or-driver-acceptance',previous_inputs=569,modified_inputs=changed,new_sources=[],current_inputs=569,previous_evidence_unchanged=len(old_evidence),evidence_pins=len(evidence),current_real_thread_cases_per_build=32,current_O2_ASan_UBSan_passed=True,bound_synthetic_API_cases_per_build=450,host_transfer_commands=204,host_capture_frames=408,host_transfer_wire_bytes=3235060,host_independent_transfer_images=204,pixel_transfers_unchanged=True,own_bound_PE_calls=74,own_PE_worker_callbacks=4,external_caller_reference_dropped_during_worker_model=True,counted_reference_retained_on_unknown_ownership=True,source_archive=delivery['archive'],isolated_methods=65,source_PE_rebuilds=16,changed_DS_files=4,prior_PE_files_unchanged=12,Pi_commands=538,Pi_ssh_wait=0,Pi_ELFs=pi['artifacts'],Pi_original_DSM_vectors_unchanged=True,self_retained_DLL_lifetime_implemented=True,native_DLL_unload_accepted=False,real_UI_connected=False,full_original_worker_online_error_and_multi_image_behavior=False,Windows_executions_this_stage=0,physical_scans_this_stage=0,USB_operations_this_stage=0,GDI_operations_this_stage=0,service_changes_this_stage=0,VM_mutations_this_stage=0,driver_complete=False)
 (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('modified_inputs','Pi_ELFs')},indent=2))
if __name__=='__main__':main()
