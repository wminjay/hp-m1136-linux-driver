"""Audit current settings, image ownership, original/PE/ARM and source package."""
from pathlib import Path
import base64,hashlib,json,runpy,struct,subprocess,zipfile
import capstone,pefile
from capture_wire import verify
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(path):return json.loads(path.read_bytes())
def sha(raw):return hashlib.sha256(raw).hexdigest()
def pin(raw):return dict(bytes=len(raw),sha256=sha(raw))
def check(path,item):assert pin(path.read_bytes())=={k:item[k] for k in ('bytes','sha256')},str(path)
def main():
 old=HERE.parent/'scan-shrink-preview';bound_old=HERE.parent/'twain-progress-window';base=read(HERE/'baseline.json');previous=read(HERE/'previous-source-pins.json');assert previous==read(old/'current-source-pins.json') and len(previous)==582;changed=[]
 for name,digest in previous.items():
  if sha((ROOT/name).read_bytes())!=digest:assert name in base['planned_changes'] and sha((HERE/'before'/name).read_bytes())==digest,name;changed.append(name)
 assert set(changed)==set(base['planned_changes']) and len(changed)==11 and len(base['new_sources'])==5
 old_evidence=read(old/'evidence-pins.json')
 for name,item in old_evidence.items():check(old/name,item)
 assert len(runpy.run_path(str(ROOT/'test_twain_settings_ui.py'))['CASES'])==27 and len(runpy.run_path(str(ROOT/'test_twain_async.py'))['CASES'])==39
 bound=runpy.run_path(str(ROOT/'test_capture_win32.py'));assert (len(bound['CASES']),len(bound['UI_CASES']))==(480,26)
 for name,count in [('current-host-tests.stderr',5),('async-tests.stderr',2),('source-tests.stderr',73)]:
  raw=(HERE/name).read_bytes();assert ('Ran '+str(count)+' tests').encode() in raw and b'\nOK\n' in raw,name
 original=read(HERE/'original-preview-result.json');assert sha((ROOT/original['source']).read_bytes())==original['sha256'] and original['cases']==128 and not original['Windows_execution'] and not original['USB_opened']
 cases=read(HERE/'original-preview-cases.json');assert len(cases)==128
 for c in cases:
  expected=300 if c['source_mode'] and c['device_mode'] else 150;assert c['observed']['x']==c['observed']['y']==expected and c['x_after']==c['y_after']==c['x_before'];assert c['observed']['selected']==c['observed']['physical']==[0,0,8500,15000 if c['source_mode'] else 11690] and not c['observed']['accepted']
 host=read(HERE/'capture-host/result.json');assert (host['commands'],host['frames'],host['bytes'],host['independent_images_decoded'])==(204,408,3235060,204)
 for name,digest in host['source_pins'].items():assert sha((ROOT/name).read_bytes())==sha((HERE/'capture-host/sources'/name).read_bytes())==digest,name
 frozen=HERE.parent/'twain-indexed-capture';cases=read(frozen/'capture-cases.json');pixels=(frozen/'original-capture-vectors.bin').read_bytes()
 for row in host['rows']:
  path=HERE/'capture-host'/(row['name']+'.stdout');check(path,row);raw=path.read_bytes();assert raw==(bound_old/'capture-host'/path.name).read_bytes() and not path.with_suffix('.stderr').read_bytes();index,xfer=map(int,row['name'].removeprefix('handle-').split('-')[1:]);checked=verify(raw,cases[index],xfer,pixels);assert all(checked[k]==row[k] for k in checked)
 windows=read(HERE/'windows-results.json');before=read(old/'windows-results.json');assert len(windows)==16;artifacts=0;changed_artifacts=[];same_artifacts=[];sse=[]
 for row in windows:
  label=row['kind']+'-'+row['arch'];work=HERE/'windows'/label;build=read(work/'build-result.json');assert not row['wait'] and all(not c['returncode'] for c in build['commands']) and not build['driver_complete']
  for name,digest in build['sources'].items():p=ROOT/name if (ROOT/name).is_file() else ROOT/'driver_reimplementation/native'/name;assert sha(p.read_bytes())==digest,name
  prior=next(r for r in before if (r['kind'],r['arch'])==(row['kind'],row['arch']))
  for name,item in row['artifacts'].items():
   check(work/name,item);artifacts+=1;same=(work/name).read_bytes()==(old/'windows'/label/name).read_bytes();(same_artifacts if same else changed_artifacts).append(label+'/'+name);assert same==(not name.endswith('.ds'))
   p=pefile.PE(str(work/name));assert set(item['imports'])<={'KERNEL32.dll','USER32.dll','GDI32.dll','SETUPAPI.dll','COMCTL32.dll'}
   if name.endswith('.ds'):assert [s.name for s in p.DIRECTORY_ENTRY_EXPORT.symbols]==[b'DS_Entry']
   if row['arch']=='x86':
    section=next(s for s in p.sections if s.Name.rstrip(b'\0')==b'.text');sse.extend((label,hex(i.address)) for i in capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32).disasm(section.get_data()[:section.Misc_VirtualSize],p.OPTIONAL_HEADER.ImageBase+section.VirtualAddress) if 'xmm' in i.op_str)
  if row['kind']=='capture':assert build['settings_UI_connected'] and build['preview_UI_connected'] and not build['original_tabs_complete'] and {'GetDlgItem','GetClientRect','SetTimer','KillTimer','GetDlgItemInt','SetDlgItemInt'}<=set(item['imports']['USER32.dll']) and {'StretchDIBits','GetStockObject'}<=set(item['imports']['GDI32.dll']) and (work/'private-symbols.map').is_file()
 assert (artifacts,len(changed_artifacts),len(same_artifacts))==(18,4,14) and not sse
 pe=read(HERE/'PE-settings-results.json');assert (pe['calls'],pe['paint_calls'],pe['reentries_rejected'],len(pe['rows']))==(182,8,8,8) and not pe['Windows_execution']
 for row in pe['rows']:
  path=HERE/'windows'/('capture-x86' if row['bits']==32 else 'capture-x64')/'m1136_twain_capture_partial.ds';assert sha(path.read_bytes())==row['PE_sha256']
  assert row['main_module_gets']==row['main_module_frees']==row['progress_module_gets']==row['progress_module_frees']==1 and row['worker_module_gets']==row['worker_module_frees']==row['acquisition_fixtures']==row['release_fixtures']==(2 if row['flow']=='final' else 1)
  assert row['thread_and_event_closes']==2*row['acquisition_fixtures'] and not row['real_USB_calls'] and row['full_width_handles_and_callback_arguments'] and row['nonvolatile_registers_and_stack_guards_passed'] and row['caller_reference_dropped_during_paint'] and row['worker_reference_absent_during_paint']
  raw=(HERE/'capture-host'/('ui-'+{0:'bw',1:'gray',2:'rgb'}[row['pixel']]+'.stdout')).read_bytes();assert pin(raw)==dict(bytes=row['preview_bytes'],sha256=row['preview_sha256'])
 progress=read(HERE/'PE-progress-results.json');assert (progress['total_calls'],progress['worker_callbacks'],progress['dialog_callbacks'],progress['application_reentries_rejected'])==(112,4,28,10) and not progress['Windows_execution']
 for row in progress['rows']:assert sha((HERE/'windows'/('capture-x86' if row['bits']==32 else 'capture-x64')/'m1136_twain_capture_partial.ds').read_bytes())==row['PE_sha256']
 directory=HERE/'pi-native';receipt=read(directory/'ssh-result.json');assert receipt['ssh_wait']==0 and not receipt['ssh.stderr']['bytes']
 for key in ('stdout','stderr'):check(directory/('ssh.'+key),receipt['ssh.'+key])
 wire=read(directory/'ssh.stdout');pi=read(directory/'result.json');assert pi['source_pins']==wire['source_pins']==read(directory/'source-pins.json')
 for name,digest in pi['source_pins'].items():assert sha((ROOT/name).read_bytes())==sha((directory/'sources'/name).read_bytes())==digest,name
 assert (len(pi['commands']),len(pi['artifacts']),pi['settings_cases'],pi['async_cases'],pi['bound_cases'],pi['ui_cases'],pi['uid'],pi['root_invocations'])==(645,5,27,39,480,26,1000,0)
 assert all(not c['wait'] and not c['stderr']['bytes'] for c in pi['commands'])
 for key in ('USB_opened','services_modified','documents_accessed','Windows_execution','VM_mutations','Windows_GDI_executed','driver_complete'):assert pi[key] is False
 for name,item in pi['artifacts'].items():
  path=directory/'binaries'/name;check(path,item);raw=path.read_bytes();assert raw==base64.b64decode(wire['artifacts'][name]['data'],validate=True) and raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40
  r=subprocess.run(['/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-readelf','-d',str(path)],capture_output=True,timeout=20);assert not r.returncode and not r.stderr;needed=[line.split('[')[1].split(']')[0] for line in r.stdout.decode().splitlines() if '(NEEDED)' in line];assert set(needed)<={'libc.so.6','libgcc_s.so.1','libpthread.so.0'};item['needed']=needed
 for row in host['ui_rows']:
  pixel=row['pixel'];raw=(HERE/'capture-host'/('ui-'+pixel+'.stdout')).read_bytes();check(HERE/'capture-host'/('ui-'+pixel+'.stdout'),row);assert raw==(directory/('ui-'+pixel+'.dib')).read_bytes()==base64.b64decode(wire['images'][pixel],validate=True) and pin(raw)==pi['image_pins'][pixel]
 delivery=read(HERE/'source-rebuild-result.json');check(ROOT/delivery['path'],delivery['archive']);assert (delivery['files'],delivery['isolated_tests'])==(134,73)
 with zipfile.ZipFile(ROOT/delivery['path']) as z:
  assert len(z.namelist())==134 and not any(n.lower().endswith(('.dll','.exe','.ds','.sys','.lib','.so','.dylib','.iso')) for n in z.namelist())
  for name,item in json.loads(z.read('SOURCE-PINS.json')).items():
   raw=z.read(name);assert pin(raw)==item and raw==(HERE/'source-only-rebuild'/name).read_bytes()
   if name not in ('COPYING','BUILD.md','README.md'):assert raw==(ROOT/name).read_bytes(),name
  assert z.read('BUILD.md')==(HERE/'BUILD.md').read_bytes()
 rebuilt=0
 for row in delivery['builds']:
  assert not row['wait'] and row['source_pins_match'] and row['PE_byte_identical']
  for name,item in row['artifacts'].items():check(HERE/'source-rebuild-builds'/(row['kind']+'-'+row['arch'])/name,item);rebuilt+=1
 assert rebuilt==18
 for name in ('windows-run.stderr','capture-run.stderr','delivery-run.stderr','pi-run.stderr','PE-settings.stderr','PE-progress.stderr','original-preview.stderr'):assert not (HERE/name).read_bytes(),name
 report=(HERE/'REPORT.md').read_text();assert delivery['archive']['sha256'] in report and pi['directory'] in report and '未完成' in report
 sources={name:sha((ROOT/name).read_bytes()) for name in sorted(set(previous)|set(base['new_sources']))};assert len(sources)==587;(HERE/'current-source-pins.json').write_text(json.dumps(sources,indent=2)+'\n')
 evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and p.name not in ('evidence-pins.json','final-check.json') and '__pycache__' not in p.parts};(HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
 result=dict(result='PASS-bound-modeless-settings-independent-preview-and-Accept-Cancel-NOT-original-full-UI-native-Windows-or-driver-acceptance',previous_inputs=582,modified_inputs=changed,new_sources=base['new_sources'],current_inputs=587,previous_evidence_unchanged=len(old_evidence),evidence_pins=len(evidence),settings_scenarios_per_build=27,async_real_thread_scenarios_per_build=39,bound_scenarios_per_build=480,bound_settings_scenarios=26,host_O2_ASan_UBSan_passed=True,original_preview_instruction_cases=128,host_transfer_commands=204,host_transfer_frames=408,host_transfer_bytes=3235060,host_transfer_images=204,previous_transfer_bytes_unchanged=True,preview_DIBs=4,preview_DIB_bytes=4660,preview_Mac_ARM_and_PE_RGB_Gray_BW_bytes_match=True,own_PE_settings_calls=182,own_PE_settings_paint_calls=8,own_PE_settings_reentries_rejected=8,own_PE_progress_calls=112,current_PE_files=18,changed_DS_files=changed_artifacts,previous_PE_files_unchanged=len(same_artifacts),x86_SSE_operands=sse,source_PE_rebuilds=18,isolated_methods=73,source_archive=delivery['archive'],Pi_commands=645,Pi_ssh_wait=0,Pi_ELFs=pi['artifacts'],Pi_directory=pi['directory'],settings_UI_connected=True,preview_UI_connected=True,preview_acquisition_connected=True,original_full_tabs_and_selection_complete=False,Windows_executions_this_stage=0,physical_scans_this_stage=0,USB_operations_this_stage=0,service_changes_this_stage=0,VM_mutations_this_stage=0,driver_complete=False)
 (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('modified_inputs','new_sources','Pi_ELFs')},indent=2))
if __name__=='__main__':main()
