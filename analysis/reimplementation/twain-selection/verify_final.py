"""Seal selection work against sources, original vectors, PEs, ARM and delivery."""
from pathlib import Path
import base64,hashlib,json,runpy,struct,subprocess,sys,zipfile
import capstone,pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(b):return dict(bytes=len(b),sha256=sha(b))
def check(p,item):assert pin(p.read_bytes())=={k:item[k] for k in ('bytes','sha256')},str(p)
def main():
 old=HERE.parent/'twain-settings-ui';base=read(HERE/'baseline.json');previous=read(HERE/'previous-source-pins.json');assert len(previous)==587 and previous==read(old/'current-source-pins.json');changed=[]
 for name,digest in previous.items():
  if sha((ROOT/name).read_bytes())!=digest:assert name in base['planned_changes'] and sha((HERE/'before'/name).read_bytes())==digest,name;changed.append(name)
 assert set(changed)==set(base['planned_changes']) and len(changed)==12 and len(base['new_sources'])==6
 old_evidence=read(old/'evidence-pins.json')
 for name,item in old_evidence.items():check(old/name,item)
 assert len(old_evidence)==2535
 original=read(HERE/'original-results.json');assert original['cases']==2544 and not original['Windows_execution'] and not original['USB_opened'] and sha((ROOT/original['source']).read_bytes())==original['source_sha256'];check(HERE/'original-vectors.bin',original)
 cases=read(HERE/'cases.json');assert len(cases)==2544;wire=(HERE/'original-vectors.bin').read_bytes()
 assert all(not isinstance(c['input'],dict) or c['input'].get('valid',True) for c in cases)
 for c in cases:assert sha(wire[c['offset']:c['offset']+c['bytes']])==c['sha256']
 endpoints=read(HERE/'original-hardware-results.json');assert endpoints['cases']==11691 and not endpoints['Windows_execution'] and not endpoints['USB_opened'];check(HERE/'original-hardware-endpoints.bin',endpoints)
 assert (HERE/'original-hardware-endpoints.bin').read_bytes()==b''.join(struct.pack('<2I',min(i,8500)//10,i//10) for i in range(11691))
 raw=(HERE/'current-host-tests.stderr').read_bytes();assert b'Ran 7 tests' in raw and b'\nOK\n' in raw
 bound=runpy.run_path(str(ROOT/'test_capture_win32.py'));assert (len(bound['CASES']),len(bound['UI_CASES']))==(501,47)
 host=read(HERE/'capture-host/result.json');prior_host=read(old/'capture-host/result.json');assert (host['commands'],host['frames'],host['bytes'],host['independent_images_decoded'])==(204,408,3235060,204)
 for name,digest in host['source_pins'].items():assert sha((ROOT/name).read_bytes())==sha((HERE/'capture-host/sources'/name).read_bytes())==digest,name
 for row in host['rows']:
  path=HERE/'capture-host'/(row['name']+'.stdout');check(path,row);assert path.read_bytes()==(old/'capture-host'/path.name).read_bytes() and not path.with_suffix('.stderr').read_bytes()
 for row in host['ui_rows']:check(HERE/'capture-host'/('ui-'+row['pixel']+'.stdout'),row);assert row in prior_host['ui_rows']
 windows=read(HERE/'windows-results.json');before=read(old/'windows-results.json');artifacts=0;changed_pe=[];same_pe=[];sse=[]
 for row in windows:
  label=row['kind']+'-'+row['arch'];work=HERE/'windows'/label;build=read(work/'build-result.json');assert not row['wait'] and all(not c['returncode'] for c in build['commands']) and not build['driver_complete']
  for name,digest in build['sources'].items():p=ROOT/name if (ROOT/name).is_file() else ROOT/'driver_reimplementation/native'/name;assert sha(p.read_bytes())==digest,name
  for name,item in row['artifacts'].items():
   check(work/name,item);artifacts+=1;same=(work/name).read_bytes()==(old/'windows'/label/name).read_bytes();(same_pe if same else changed_pe).append(label+'/'+name);assert same==(not name.endswith('.ds'))
   p=pefile.PE(str(work/name));assert set(item['imports'])<={'KERNEL32.dll','USER32.dll','GDI32.dll','SETUPAPI.dll','COMCTL32.dll'}
   if name.endswith('.ds'):assert [s.name for s in p.DIRECTORY_ENTRY_EXPORT.symbols]==[b'DS_Entry']
   if row['arch']=='x86':
    section=next(s for s in p.sections if s.Name.rstrip(b'\0')==b'.text');sse.extend((label,hex(i.address)) for i in capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32).disasm(section.get_data()[:section.Misc_VirtualSize],p.OPTIONAL_HEADER.ImageBase+section.VirtualAddress) if 'xmm' in i.op_str)
  if row['kind']=='capture':
   assert build['preview_selection_connected'] and build['physical_selection_controls_connected'] and not build['original_tabs_complete']
   assert {'SetWindowSubclass','RemoveWindowSubclass','DefSubclassProc'}<=set(item['imports']['COMCTL32.dll']) and {'SetCapture','GetCapture','ReleaseCapture','GetDlgItemTextW','DrawFocusRect','LoadCursorW','SetCursor','SetFocus'}<=set(item['imports']['USER32.dll'])
 assert (artifacts,len(changed_pe),len(same_pe))==(18,4,14) and not sse
 geometry=read(HERE/'PE-geometry-results.json');assert geometry['cases_per_arch']==2544 and geometry['calls']==5408
 for row in geometry['rows']:assert row['sha256']==original['sha256'] and row['nonvolatile_registers_and_stack_guards'] and row['PE_sha256']==sha((HERE/'windows'/('capture-x86' if row['bits']==32 else 'capture-x64')/'m1136_twain_capture_partial.ds').read_bytes())
 pe=read(HERE/'PE-settings-results.json');assert (pe['calls'],pe['paint_calls'],pe['reentries_rejected'],len(pe['rows']))==(318,8,32,8)
 for row in pe['rows']:
  path=HERE/'windows'/('capture-x86' if row['bits']==32 else 'capture-x64')/'m1136_twain_capture_partial.ds';assert sha(path.read_bytes())==row['PE_sha256'] and row['pane_callbacks']==9 and row['subclass_removed']==1 and row['nonvolatile_registers_and_stack_guards_passed'] and row['full_width_handles_and_callback_arguments'] and not row['real_USB_calls']
  assert row['main_module_gets']==row['main_module_frees']==row['progress_module_gets']==row['progress_module_frees']==1
  assert row['worker_module_gets']==row['worker_module_frees']==row['acquisition_fixtures']==row['release_fixtures']==(2 if row['flow']=='final' else 1)
 progress=read(HERE/'PE-progress-results.json');assert (progress['total_calls'],progress['worker_callbacks'],progress['dialog_callbacks'],progress['application_reentries_rejected'])==(112,4,28,10)
 if '--pre-pi' in sys.argv:
  result=dict(result='PASS-source-original-host-PE-and-previous-evidence-preflight',previous_evidence_unchanged=len(old_evidence),modified_sources=len(changed),PE_files=artifacts);(HERE/'pre-Pi-audit.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result));return
 directory=HERE/'pi-native';receipt=read(directory/'ssh-result.json');assert receipt['ssh_wait']==0 and not receipt['ssh.stderr']['bytes']
 for key in ('stdout','stderr'):check(directory/('ssh.'+key),receipt['ssh.'+key])
 raw_pi=read(directory/'ssh.stdout');pi=read(directory/'result.json');assert pi['source_pins']==raw_pi['source_pins']==read(directory/'source-pins.json')
 for name,digest in pi['source_pins'].items():
  path=directory/'sources'/name;assert sha(path.read_bytes())==digest
  if (ROOT/name).is_file():assert sha((ROOT/name).read_bytes())==digest,name
 assert (len(pi['commands']),len(pi['artifacts']),pi['settings_cases'],pi['async_cases'],pi['bound_cases'],pi['ui_cases'],pi['selection_cases'],pi['selection_builds'],pi['uid'],pi['root_invocations'])==(675,8,27,39,501,47,2544,2,1000,0)
 assert all(not c['wait'] and not c['stderr']['bytes'] for c in pi['commands'])
 for key in ('USB_opened','services_modified','documents_accessed','Windows_execution','VM_mutations','Windows_GDI_executed','driver_complete'):assert pi[key] is False
 expected=(directory/'sources/selection-expected.bin').read_bytes()
 for opt in ('O0','O2'):assert next(c for c in pi['commands'] if c['label']=='selection-'+opt+'-vectors')['stdout']==pin(expected)
 for name,item in pi['artifacts'].items():
  path=directory/'binaries'/name;check(path,item);raw=path.read_bytes();assert raw==base64.b64decode(raw_pi['artifacts'][name]['data'],validate=True) and raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40
  r=subprocess.run(['/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-readelf','-d',str(path)],capture_output=True,timeout=20);assert not r.returncode and not r.stderr;needed=[line.split('[')[1].split(']')[0] for line in r.stdout.decode().splitlines() if '(NEEDED)' in line];assert set(needed)<={'libc.so.6','libgcc_s.so.1','libpthread.so.0'}
 for pixel,item in pi['image_pins'].items():check(directory/('ui-'+pixel+'.dib'),item);assert (directory/('ui-'+pixel+'.dib')).read_bytes()==(HERE/'capture-host'/('ui-'+pixel+'.stdout')).read_bytes()
 delivery=read(HERE/'source-rebuild-result.json');check(ROOT/delivery['path'],delivery['archive']);assert (delivery['files'],delivery['isolated_tests'])==(140,75)
 with zipfile.ZipFile(ROOT/delivery['path']) as z:
  assert len(z.namelist())==140 and not any(n.lower().endswith(('.dll','.exe','.ds','.sys','.lib','.so','.dylib','.iso')) for n in z.namelist())
  for name,item in json.loads(z.read('SOURCE-PINS.json')).items():
   raw=z.read(name);assert pin(raw)==item and raw==(HERE/'source-only-rebuild'/name).read_bytes()
   if name not in ('COPYING','BUILD.md','README.md'):assert raw==(ROOT/name).read_bytes(),name
  assert z.read('BUILD.md')==(HERE/'BUILD.md').read_bytes()
 assert sum(len(r['artifacts']) for r in delivery['builds'])==18
 for row in delivery['builds']:
  assert not row['wait'] and row['source_pins_match'] and row['PE_byte_identical']
  for name,item in row['artifacts'].items():check(HERE/'source-rebuild-builds'/(row['kind']+'-'+row['arch'])/name,item)
 assert b'Ran 75 tests' in (HERE/'source-tests.stderr').read_bytes() and b'\nOK\n' in (HERE/'source-tests.stderr').read_bytes()
 for name in ('windows-run.stderr','capture-run.stderr','delivery-run.stderr','pi-run.stderr','PE-settings.stderr','PE-progress.stderr','PE-geometry.stderr','original-run.stderr'):assert not (HERE/name).read_bytes(),name
 report=(HERE/'REPORT.md').read_text();assert delivery['archive']['sha256'] in report and pi['directory'] in report and '未完成' in report
 sources={name:sha((ROOT/name).read_bytes()) for name in sorted(set(previous)|set(base['new_sources']))};assert len(sources)==593;(HERE/'current-source-pins.json').write_text(json.dumps(sources,indent=2)+'\n')
 evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and p.name not in ('evidence-pins.json','final-check.json') and '__pycache__' not in p.parts};(HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
 result=dict(result='PASS-unrotated-unmirrored-unconstrained-selection-and-native-connection-NOT-full-driver',previous_inputs=587,modified_inputs=changed,new_sources=base['new_sources'],current_inputs=593,previous_evidence_unchanged=len(old_evidence),evidence_pins=len(evidence),original_geometry_cases=2544,original_endpoint_cases=11691,host_O2_ASan_UBSan_passed=True,bound_scenarios_per_build=501,bound_UI_scenarios=47,new_selection_scenarios=21,current_PE_files=18,changed_DS_files=changed_pe,unchanged_PE_files=len(same_pe),own_PE_geometry_calls=5408,own_PE_settings_calls=318,own_PE_pane_callbacks=80,own_PE_reentries_rejected=32,own_PE_progress_calls=112,x86_SSE_operands=sse,transfer_frames=408,transfer_bytes_unchanged=3235060,source_PE_rebuilds=18,isolated_methods=75,source_archive=delivery['archive'],Pi_commands=675,Pi_ELFs=pi['artifacts'],Pi_directory=pi['directory'],Pi_ssh_wait=0,selection_connected=True,physical_dimensions_connected=True,original_full_UI_complete=False,rotation_mirror_constraint_complete=False,Windows_executions_this_stage=0,physical_scans_this_stage=0,USB_operations_this_stage=0,VM_mutations_this_stage=0,driver_complete=False)
 (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('modified_inputs','new_sources','Pi_ELFs')},indent=2))
if __name__=='__main__':main()
