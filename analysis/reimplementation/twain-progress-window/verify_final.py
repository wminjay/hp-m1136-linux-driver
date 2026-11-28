"""Audit current progress-window sources, original/PE/ARM receipts and package."""
from pathlib import Path
import base64,hashlib,json,runpy,struct,subprocess,zipfile
import pefile
from capture_wire import verify
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(b):return dict(bytes=len(b),sha256=sha(b))
def check(p,item):assert pin(p.read_bytes())=={k:item[k] for k in ('bytes','sha256')},str(p)
def receipt(directory,current):
 receipt=read(directory/'ssh-result.json');assert receipt['ssh_wait']==0 and not receipt['ssh.stderr']['bytes']
 for n in ('stdout','stderr'):check(directory/('ssh.'+n),receipt['ssh.'+n])
 wire=read(directory/'ssh.stdout');result=read(directory/'result.json');assert result['uid']==1000 and result['root_invocations']==0
 assert result['source_pins']==wire['source_pins']==read(directory/'source-pins.json')
 for n,h in result['source_pins'].items():
  assert sha((directory/'sources'/n).read_bytes())==h,n
  if current:assert sha((ROOT/n).read_bytes())==h,n
 assert all(not c['wait'] and not c['stderr']['bytes'] for c in result['commands'])
 for n in ('USB_opened','services_modified','documents_accessed','Windows_execution','VM_mutations','Windows_GDI_executed','driver_complete'):assert result[n] is False
 for n,item in result['artifacts'].items():
  p=directory/'binaries'/n;raw=p.read_bytes();check(p,item)
  assert raw==base64.b64decode(wire['artifacts'][n]['data'],validate=True) and raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40
  r=subprocess.run(['/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-readelf','-d',str(p)],capture_output=True,timeout=20);assert not r.returncode and not r.stderr
  needed=[line.split('[')[1].split(']')[0] for line in r.stdout.decode().splitlines() if '(NEEDED)' in line];assert set(needed)<={'libc.so.6','libgcc_s.so.1','libpthread.so.0'};item['needed']=needed
 for bits in ('32','64'):
  assert (directory/('events-'+bits+'.output')).read_bytes()==base64.b64decode(wire['event_vectors'][bits],validate=True)==(HERE.parent/'twain-dsm-events'/('original-events-'+bits+'.bin')).read_bytes()
 for key,n,original in [('progress_vectors','progress.output','original-progress-vectors.bin'),('indicator_vectors','indicators.output','original-indicator-vectors.bin')]:
  assert (directory/n).read_bytes()==base64.b64decode(wire[key],validate=True)==(HERE/original).read_bytes()
 return result
def main():
 old=HERE.parent/'twain-module-lifetime';previous=read(HERE/'previous-source-pins.json');base=read(HERE/'baseline.json');assert previous==read(old/'current-source-pins.json') and len(previous)==569 and len(base['new_sources'])==5;changed=[]
 for n,h in previous.items():
  if sha((ROOT/n).read_bytes())!=h:assert n in base['planned_changes'] and sha((HERE/'before'/n).read_bytes())==h,n;changed.append(n)
 assert len(changed)==18 and set(changed)==set(base['planned_changes'])
 old_evidence=read(old/'evidence-pins.json')
 for n,item in old_evidence.items():check(old/n,item)
 initial=HERE/'pi-initial';r=read(initial/'ssh-result.json');assert r['ssh_wait']==1 and b'misleading-indentation' in (initial/'ssh.stderr').read_bytes()
 for n in ('stdout','stderr'):check(initial/('ssh.'+n),r['ssh.'+n])
 before=receipt(HERE/'before-reentry/pi-native',False);pi=receipt(HERE/'pi-native',True)
 assert (len(before['commands']),before['unit_cases'],before['progress_unit_cases'],before['bound_cases'],len(before['artifacts']))==(612,32,33,453,8)
 assert (len(pi['commands']),pi['unit_cases'],pi['progress_unit_cases'],pi['bound_cases'],pi['unit_builds'],pi['progress_unit_builds'],len(pi['artifacts']),pi['event_cases'])==(617,32,35,454,2,2,8,{'32':620,'64':80})
 assert len(runpy.run_path(str(ROOT/'test_twain_progress.py'))['CASES'])==35 and len(runpy.run_path(str(ROOT/'test_capture_win32.py'))['CASES'])==454
 gcc=read(HERE/'GCC-test-clarification.json');a=(initial/'sources/test_twain_progress.c').read_bytes();b=(HERE/'before-reentry/pi-native/sources/test_twain_progress.c').read_bytes();assert sha(a)==gcc['before_sha256'] and sha(b)==gcc['after_sha256'] and a.replace(b'if(i==0)done=0;if(i==1)done=total;',b'if(i==0) {done=0;}\n            if(i==1) {done=total;}')==b and not gcc['production_sources_changed']
 change=read(HERE/'reentry-guard-change.json');diff=[n for n,h in before['source_pins'].items() if sha((ROOT/n).read_bytes())!=h];assert set(diff)=={r['path'] for r in change['modified_inputs']} and len(diff)==5
 for r in change['modified_inputs']:assert before['source_pins'][r['path']]==r['before'] and sha((ROOT/r['path']).read_bytes())==r['after']
 original=read(HERE/'original-results.json');check(ROOT/original['source'],original);assert (original['progress_cases'],original['progress_bytes'],original['indicator_operations'],original['indicator_bytes'])==(160,11520,117,7956)
 for n,count,width,key in [('progress',160,72,'progress'),('indicator',117,68,'indicator')]:
  cases=read(HERE/(n+'-cases.json'));raw=(HERE/('original-'+n+'-vectors.bin')).read_bytes();assert len(cases)==count and len(raw)==count*width and sha(raw)==original[key+'_sha256'] and raw==(HERE/'before-reentry'/('original-'+n+'-vectors.bin')).read_bytes()
  for c in cases:assert sha(raw[c['offset']:c['offset']+width])==c['sha256']
 assert sha((HERE/'original-ui-review.txt').read_bytes())==original['static_review_sha256'] and not original['Windows_execution'] and not original['original_MFC_dialog_or_window_executed']
 for n,h in read(HERE/'reference-source-pins.json').items():assert sha((ROOT/n).read_bytes())==h,n
 dialogs=read(HERE/'original-dialogs.json')
 for arch,r in dialogs.items():check(ROOT/r['path'],r);assert r['dialogs']['1019']['rect']==[0,0,226,67]
 host=read(HERE/'capture-host/result.json');assert (host['commands'],host['frames'],host['independent_images_decoded'],host['bytes'])==(204,408,204,3235060)
 for n,h in host['source_pins'].items():assert sha((ROOT/n).read_bytes())==sha((HERE/'capture-host/sources'/n).read_bytes())==h,n
 frozen=HERE.parent/'twain-indexed-capture';cases=read(frozen/'capture-cases.json');pixels=(frozen/'original-capture-vectors.bin').read_bytes()
 for row in host['rows']:
  p=HERE/'capture-host'/(row['name']+'.stdout');check(p,row);raw=p.read_bytes();assert raw==(old/'capture-host'/(row['name']+'.stdout')).read_bytes() and not p.with_suffix('.stderr').read_bytes();index,xfer=map(int,row['name'].removeprefix('handle-').split('-')[1:]);checked=verify(raw,cases[index],xfer,pixels);assert all(checked[k]==row[k] for k in checked)
 windows=read(HERE/'windows-results.json');audit=read(HERE/'instruction-audits.json');assert len(windows)==14 and len(audit['changed'])==4 and len(audit['unchanged'])==12;count=0
 for row in windows:
  assert not row['wait'] and not row['Windows_execution'];label=row['kind']+'-'+row['arch'];work=HERE/'windows'/label;build=read(work/'build-result.json');assert all(not c['returncode'] for c in build['commands'])
  for n,h in build['sources'].items():p=ROOT/n if (ROOT/n).is_file() else ROOT/'driver_reimplementation/native'/n;assert sha(p.read_bytes())==h,n
  for n,item in row['artifacts'].items():
   check(work/n,item);count+=1;assert ((work/n).read_bytes()==(old/'windows'/label/n).read_bytes())==(not n.endswith('.ds'))
   if n.endswith('.ds'):
    pe=pefile.PE(str(work/n));assert [s.name for s in pe.DIRECTORY_ENTRY_EXPORT.symbols]==[b'DS_Entry'];pe.close()
   if row['kind']=='capture':assert item['imports']['COMCTL32.dll']==['InitCommonControlsEx'] and {'CreateDialogIndirectParamW','DestroyWindow','IsDialogMessageW','SendDlgItemMessageW','PeekMessageW','SetActiveWindow'}<=set(item['imports']['USER32.dll']) and build['native_modeless_progress_dialog_connected'] and not build['settings_UI_connected'] and not build['preview_UI_connected']
 assert count==16 and all(not r['SSE_operands'] for r in audit['artifacts'] if r['arch']=='x86')
 abi=read(HERE/'PE-progress-results.json');assert (abi['total_calls'],abi['worker_callbacks'],abi['dialog_callbacks'],abi['application_reentries_rejected'],len(abi['rows']))==(112,4,28,10,10) and not abi['Windows_execution']
 assert sum(r['callback_with_only_window_reference'] for r in abi['rows'])==6
 for row in abi['rows']:
  p=HERE/'windows'/('capture-x86' if row['bits']==32 else 'capture-x64')/'m1136_twain_capture_partial.ds';assert sha(p.read_bytes())==row['PE_sha256'] and not row['real_USB_imports_called'] and row['application_reentries_rejected']==1 and row['window_module_gets']==1 and row['window_reference_retained']==(row['mode']==4) and row['window_module_frees']==(row['mode']!=4)
  assert all(row[k] for k in ('created_handles_closed_exactly_once','full_width_handles_and_pointer_arguments','volatile_import_registers_clobbered','callee_integer_and_x64_XMM_registers_preserved','stack_and_shadow_space_guards_passed'))
  assert [r['return_code'] for r in row['records'] if r['kind']=='application-reentry']==[1]
 delivery=read(HERE/'source-rebuild-result.json');check(ROOT/delivery['path'],delivery['archive']);assert (delivery['files'],delivery['isolated_tests'])==(121,67) and b'Ran 67 tests' in (HERE/'source-tests.stderr').read_bytes() and b'\nOK\n' in (HERE/'source-tests.stderr').read_bytes()
 with zipfile.ZipFile(ROOT/delivery['path']) as z:
  assert len(z.namelist())==121 and not any(n.lower().endswith(('.dll','.exe','.ds','.sys','.lib','.so','.dylib','.iso')) for n in z.namelist())
  for n,item in json.loads(z.read('SOURCE-PINS.json')).items():
   raw=z.read(n);assert pin(raw)==item and raw==(HERE/'source-only-rebuild'/n).read_bytes()
   if n not in ('COPYING','BUILD.md','README.md'):assert raw==(ROOT/n).read_bytes(),n
  assert z.read('BUILD.md')==(HERE/'BUILD.md').read_bytes()
 count=0
 for row in delivery['builds']:
  assert not row['wait'] and row['source_pins_match'] and row['PE_byte_identical']
  for n,item in row['artifacts'].items():check(HERE/'source-rebuild-builds'/(row['kind']+'-'+row['arch'])/n,item);count+=1
 assert count==16
 for n in ('capture-run.stderr','windows-run.stderr','delivery-run.stderr','Pi-run.stderr','PE-progress.stderr','original-run.stderr','audit-run.stderr'):assert not (HERE/n).read_bytes(),n
 assert b'Ran 7 tests' in (HERE/'reentry-tests.stderr').read_bytes() and b'\nOK\n' in (HERE/'reentry-tests.stderr').read_bytes()
 settings=read(HERE/'settings-next/contract.json');check(ROOT/settings['source'],settings);assert (settings['accept_instruction_cases'],settings['cancel_instruction_cases'])==(192,16) and not settings['Windows_execution'] and not settings['driver_complete'];assert sha((HERE/'settings-next/original-main-instructions.txt').read_bytes())==settings['disassembly_sha256'] and not (HERE/'settings-next/run.stderr').read_bytes()
 vm=read(HERE/'windows-vm-status.json');assert vm['wait']==0 and vm['stdout']=='paused\n' and vm['read_only'] and not vm['VM_mutations']
 report=(HERE/'REPORT.md').read_text();assert delivery['archive']['sha256'] in report and pi['directory'] in report and '未完成' in report and 'busy' in report
 sources={n:sha((ROOT/n).read_bytes()) for n in sorted(set(previous)|set(base['new_sources']))};assert len(sources)==574;(HERE/'current-source-pins.json').write_text(json.dumps(sources,indent=2)+'\n')
 evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and p.name not in ('evidence-pins.json','final-check.json')};(HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
 result=dict(result='PASS-bound-native-modeless-progress-indicators-cooperative-cancel-and-reentry-guards-NOT-settings-preview-native-Windows-or-driver-acceptance',previous_inputs=569,modified_inputs=changed,new_sources=base['new_sources'],current_inputs=574,previous_evidence_unchanged=len(old_evidence),evidence_pins=len(evidence),progress_API_scenarios_per_build=35,async_real_thread_cases_per_build=32,bound_API_scenarios_per_build=454,current_O2_ASan_UBSan_passed=True,original_x86_progress_cases=160,original_x86_indicator_operations=117,own_PE_calls=112,own_PE_dialog_callbacks=28,own_PE_worker_callbacks=4,own_PE_application_reentries_rejected=10,window_only_reference_callbacks=6,host_transfer_commands=204,host_capture_frames=408,host_transfer_wire_bytes=3235060,host_independent_transfer_images=204,pixel_transfers_unchanged=True,source_archive=delivery['archive'],isolated_methods=67,source_PE_rebuilds=16,changed_DS_files=4,prior_PE_files_unchanged=12,Pi_initial_ssh_wait=1,Pi_before_reentry_commands=612,Pi_current_commands=617,Pi_current_ssh_wait=0,Pi_current_ELFs=pi['artifacts'],Pi_original_vectors_bytes=89476,Pi_original_vectors_unchanged=True,native_progress_connected=True,Source_reentry_guarded_during_window_lifecycle_and_MEMORY=True,separate_window_and_worker_counted_references=True,settings_UI_connected=False,preview_UI_connected=False,Windows_executions_this_stage=0,physical_scans_this_stage=0,USB_operations_this_stage=0,GDI_operations_this_stage=0,service_changes_this_stage=0,VM_mutations_this_stage=0,driver_complete=False)
 (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('modified_inputs','Pi_current_ELFs')},indent=2))
if __name__=='__main__':main()
