"""Audit current async production inputs, ownership tests, PE and ARM evidence."""
from pathlib import Path
import base64,hashlib,json,struct,subprocess,zipfile
from capture_wire import verify
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(path):return json.loads(path.read_bytes())
def sha(raw):return hashlib.sha256(raw).hexdigest()
def pin(raw):return dict(bytes=len(raw),sha256=sha(raw))
def check(path,item):assert pin(path.read_bytes())=={k:item[k] for k in ('bytes','sha256')},str(path)
def receipt(directory):
 result=read(directory/'ssh-result.json');assert result['ssh_wait']==0 and not result['ssh.stderr']['bytes']
 for name in ('stdout','stderr'):check(directory/('ssh.'+name),result['ssh.'+name])
 wire=read(directory/'ssh.stdout');result=read(directory/'result.json');assert result['uid']==1000 and not result['root_invocations'];assert all(not c['wait'] and not c['stderr']['bytes'] for c in result['commands'])
 for name in ('USB_opened','services_modified','documents_accessed','Windows_execution','VM_mutations','driver_complete'):assert result[name] is False
 for name,item in result['artifacts'].items():
  raw=(directory/'binaries'/name).read_bytes();assert pin(raw)=={k:item[k] for k in ('bytes','sha256')} and raw==base64.b64decode(wire['artifacts'][name]['data'],validate=True) and raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40
  command=subprocess.run(['/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-readelf','-d',str(directory/'binaries'/name)],capture_output=True,timeout=20);assert not command.returncode and not command.stderr;needed=[line.split('[')[1].split(']')[0] for line in command.stdout.decode().splitlines() if '(NEEDED)' in line];assert set(needed)<={'libc.so.6','libgcc_s.so.1','libpthread.so.0'};item['needed']=needed
 assert result['source_pins']==wire['source_pins']==read(directory/'source-pins.json')
 for name,h in result['source_pins'].items():assert sha((directory/'sources'/name).read_bytes())==h,name
 return result,wire
def main():
 old=HERE.parent/'twain-dsm-events';previous=read(HERE/'previous-source-pins.json');base=read(HERE/'baseline.json');assert len(previous)==565 and len(base['new_sources'])==4;changed=[]
 for name,h in previous.items():
  if sha((ROOT/name).read_bytes())!=h:assert name in base['planned_changes'] and sha((HERE/'before'/name).read_bytes())==h,name;changed.append(name)
 assert len(changed)==13 and set(changed)==set(base['planned_changes']);old_evidence=read(old/'evidence-pins.json')
 for name,item in old_evidence.items():check(old/name,item)
 review=read(HERE/'original-async-review.json');check(ROOT/review['source'],review);assert sha((HERE/'original-async-review.txt').read_bytes())==review['review_sha256'] and not review['original_thread_or_SDK_execution']
 timing_change=read(HERE/'timeout-test-timing-change.json');before=(HERE/'initial-timeout-test.c').read_text();current=(ROOT/'test_twain_async.c').read_text();assert current==before.replace(timing_change['replacement']['before'],timing_change['replacement']['after']) and sha(before.encode())==timing_change['before_sha256'] and sha(current.encode())==timing_change['after_sha256'] and not timing_change['production_sources_changed']
 main_pi,main_wire=receipt(HERE/'pi-native');unit_pi,unit_wire=receipt(HERE/'pi-unit-timing');assert (len(main_pi['commands']),main_pi['unit_cases'],main_pi['unit_builds'],main_pi['bound_cases'],main_pi['event_cases'],len(main_pi['artifacts']))==(518,22,2,450,{'32':620,'64':80},4);assert (len(unit_pi['commands']),unit_pi['unit_cases'],unit_pi['unit_builds'],len(unit_pi['artifacts']))==(46,22,2,2)
 assert main_pi['source_pins']['test_twain_async.c']==timing_change['before_sha256'] and unit_pi['source_pins']['test_twain_async.c']==timing_change['after_sha256']
 for name,h in main_pi['source_pins'].items():
  if name!='test_twain_async.c':assert sha((ROOT/name).read_bytes())==h,name
 for name,h in unit_pi['source_pins'].items():
  assert sha((ROOT/name).read_bytes())==h,name
  if name!='test_twain_async.c':assert main_pi['source_pins'][name]==h,name
 for bits in ('32','64'):assert (HERE/'pi-native'/('events-'+bits+'.output')).read_bytes()==base64.b64decode(main_wire['event_vectors'][bits],validate=True)==(old/('original-events-'+bits+'.bin')).read_bytes()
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
   if row['kind']=='capture':assert {'CreateThread','SetEvent'}<=set(item['imports']['KERNEL32.dll'])
 assert PEs==16 and all(not row['SSE_operands'] for row in audit['artifacts'] if row['arch']=='x86')
 abi=read(HERE/'PE-async-results.json');assert abi['total_calls']==42 and abi['worker_callbacks']==2 and len(abi['rows'])==6 and not abi['Windows_execution'];assert {(r['bits'],r['mode']) for r in abi['rows']}=={(b,m) for b in (32,64) for m in (0,1,2)}
 for row in abi['rows']:
  path=HERE/'windows'/('capture-x86' if row['bits']==32 else 'capture-x64')/'m1136_twain_capture_partial.ds';assert sha(path.read_bytes())==row['PE_sha256'] and not row['real_USB_imports_called'];assert all(row[k] for k in ('created_handles_closed_exactly_once','full_width_handles_and_pointer_arguments','volatile_import_registers_clobbered','callee_integer_and_x64_XMM_registers_preserved','stack_and_shadow_space_guards_passed'))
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
 for name in ('capture-run.stderr','windows-run.stderr','delivery-run.stderr','Pi-run.stderr','Pi-timing.stderr','PE-async.stderr'):assert not (HERE/name).read_bytes(),name
 for name in ('async-final-tests.stderr','bound-tests.stderr','adjacent.stderr'):assert b'\nOK\n' in (HERE/name).read_bytes(),name
 assert b'function run_indexed' in (HERE/'initial-bound.stderr').read_bytes() and b'AssertionError' in (HERE/'initial-PE-flag-width.stderr').read_bytes();vm=read(HERE/'windows-vm-status.json');assert vm['wait']==0 and vm['stdout']=='paused\n' and vm['read_only'] and not vm['VM_mutations']
 report=(HERE/'REPORT.md').read_text();assert delivery['archive']['sha256'] in report and '未完成' in report and '自持模块引用' in report and '22' in report
 source_pins={name:sha((ROOT/name).read_bytes()) for name in sorted(set(previous)|set(base['new_sources']))};assert len(source_pins)==569;(HERE/'current-source-pins.json').write_text(json.dumps(source_pins,indent=2)+'\n');evidence={str(path.relative_to(HERE)):pin(path.read_bytes()) for path in sorted(HERE.rglob('*')) if path.is_file() and path.name not in ('evidence-pins.json','final-check.json')};(HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
 result=dict(result='PASS-bound-asynchronous-worker-snapshot-cooperative-cancel-and-settled-publication-NOT-UI-full-SDK-Windows-scan-or-driver-acceptance',previous_inputs=565,modified_inputs=changed,new_sources=base['new_sources'],current_inputs=569,previous_evidence_unchanged=len(old_evidence),evidence_pins=len(evidence),current_real_thread_cases_per_build=22,current_O2_ASan_UBSan_passed=True,bound_synthetic_API_cases_per_build=450,host_transfer_commands=204,host_capture_frames=408,host_transfer_wire_bytes=3235060,host_independent_transfer_images=204,pixel_transfers_unchanged=True,own_bound_PE_calls=42,own_PE_worker_callbacks=2,original_full_worker_or_SDK_executed=False,source_archive=delivery['archive'],isolated_methods=65,source_PE_rebuilds=16,changed_DS_files=4,prior_PE_files_unchanged=12,Pi_main_commands=518,Pi_current_unit_commands=46,Pi_ssh_waits=[0,0],Pi_ELFs_main=main_pi['artifacts'],Pi_ELFs_current_unit=unit_pi['artifacts'],Pi_original_DSM_vectors_unchanged=True,production_sources_unchanged_between_Pi_phases=True,asynchronous_bound_acquisition_connected=True,GUI_thread_publication_and_notification=True,cooperative_cancel_without_TerminateThread=True,bounded_wait_difference_from_original=True,real_UI_connected=False,self_retained_DLL_lifetime=False,full_original_worker_online_error_and_multi_image_behavior=False,Windows_executions_this_stage=0,physical_scans_this_stage=0,USB_operations_this_stage=0,GDI_operations_this_stage=0,service_changes_this_stage=0,VM_mutations_this_stage=0,driver_complete=False);(HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('modified_inputs','Pi_ELFs_main','Pi_ELFs_current_unit')},indent=2))
if __name__=='__main__':main()
