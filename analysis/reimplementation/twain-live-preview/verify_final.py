"""Audit current sources, raw/live preview evidence, PEs, source rebuild and Pi."""
from pathlib import Path
import base64,hashlib,json,runpy,struct,subprocess,sys,zipfile
import capstone,pefile
from PIL import Image
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def sha(raw):return hashlib.sha256(raw).hexdigest()
def pin(raw):return dict(bytes=len(raw),sha256=sha(raw))
def check(p,item):assert pin(p.read_bytes())=={k:item[k] for k in ('bytes','sha256')},str(p)
def source_check(pins,directory=None):
 for name,digest in pins.items():
  if directory is not None:assert sha((directory/name).read_bytes())==digest,name
  if (ROOT/name).is_file():assert sha((ROOT/name).read_bytes())==digest,name
def main():
 baseline=read(HERE/'baseline.json');old=HERE.parent/baseline['previous_stage'];previous=read(HERE/'previous-source-pins.json');assert previous==read(old/'current-source-pins.json') and len(previous)==599;changed=[]
 for name,digest in previous.items():
  if sha((ROOT/name).read_bytes())!=digest:assert name in baseline['planned_changes'] and sha((HERE/'before'/name).read_bytes())==digest,name;changed.append(name)
 assert set(changed)==set(baseline['planned_changes']) and len(changed)==12 and len(baseline['new_sources'])==6
 old_evidence=read(old/'evidence-pins.json');assert len(old_evidence)==4107
 for name,item in old_evidence.items():check(old/name,item)
 reference=read(HERE/'original-results.json');assert reference['cases']==1800 and reference['bytes']==1905600 and reference['sha256']=='e5f8c3411be62f12fdb28630498d49c395bbe367b9c1257ea5f404ff71781715';check(HERE/'original-vectors.bin',reference)
 assert not reference['whole_original_Apply_executed'] and reference['contrast_CRT_and_storage_are_fixtures'] and not reference['Windows_execution'] and not reference['USB_opened']
 for row in reference['sources']:check(ROOT/row['path'],row)
 order=read(HERE/'original-order-results.json');assert order['cases']==1001 and order['calls']==3003 and order['preallocated_arrays_only'] and order['allocation_and_whole_Apply_not_tested'];check(HERE/'original-order-cases.json',order);assert read(HERE/'original-order-cases.json')[0]['get']==17
 cases=read(HERE/'cases.json');gold=(HERE/'original-vectors.bin').read_bytes();assert len(cases)==1800
 for c in cases:assert sha(gold[c['offset']:c['offset']+c['bytes']])==c['sha256'] and len(bytes.fromhex(c['input']))==c['stride']*c['h']
 bound=runpy.run_path(str(ROOT/'test_capture_win32.py'));assert (len(bound['STEMS']),len(bound['CASES']),len(bound['UI_CASES']),len(bound['UI_LIVE_IMAGES']),len(bound['UI_LIVE_CASES']))==(26,918,269,128,148)
 host=read(HERE/'host/result.json');assert (host['bound_cases'],host['UI_cases'],host['live_images'],len(host['commands']))==(918,269,128,1047);check(HERE/'host/bound-O2',host['binary']);source_check(host['source_pins'],HERE/'host/sources')
 for row in host['commands']:
  assert row['wait']==0 and row['stderr']['bytes']==0
  for stream in ('stdout','stderr'):check(HERE/'host'/(row['label']+'.'+stream),row[stream])
 images=read(HERE/'images/result.json');assert (images['preview_images'],images['live_images'],images['orientation_images'],images['old_preview_images'],images['unchanged_transfer_images'])==(164,128,32,4,192);assert images['source_pins']==host['source_pins'];check(HERE/'images/original-UI-RGB.bin',images['expected_RGB']);expected=(HERE/'images/original-UI-RGB.bin').read_bytes();assert len(expected)==261504
 for row in images['rows']:
  check(HERE/'images'/(row['name']+'.stdout'),row);rgb=Image.open(HERE/'images'/(row['name']+'.png')).convert('RGB');assert rgb.size==(row['w'],row['h']) and sha(rgb.tobytes())==row['RGB_sha256'] and rgb.tobytes()==expected[row['offset']:row['offset']+row['RGB_bytes']]
  if row['name'].startswith('ui-live-'):assert (HERE/'host'/('image-'+row['name']+'.stdout')).read_bytes()==(HERE/'images'/(row['name']+'.stdout')).read_bytes()
 for case in bound['ORIENTATION_CASES']:assert (HERE/'images'/(case+'.stdout')).read_bytes()==(old/'orientation-images'/(case+'.stdout')).read_bytes() and not (HERE/'images'/(case+'.stderr')).read_bytes()
 for pixel in ('rgb','gray'):assert (HERE/'images'/('ui-preview-'+pixel+'.stdout')).read_bytes()==(old/'capture-host'/('ui-'+pixel+'.stdout')).read_bytes()
 for pixel,bits in [('bw',8),('indexed',24)]:assert struct.unpack_from('<H',(HERE/'images'/('ui-preview-'+pixel+'.stdout')).read_bytes(),14)[0]==bits
 windows=read(HERE/'windows-results.json');count=0;changed_pe=[];same_pe=[];sse=[]
 for row in windows:
  label=row['kind']+'-'+row['arch'];work=HERE/'windows'/label;build=read(work/'build-result.json');assert not row['wait'] and all(not c['returncode'] for c in build['commands']) and not build['driver_complete']
  for name,digest in build['sources'].items():path=ROOT/name if (ROOT/name).is_file() else ROOT/'driver_reimplementation/native'/name;assert sha(path.read_bytes())==digest,name
  for name,item in row['artifacts'].items():
   count+=1;check(work/name,item);same=(work/name).read_bytes()==(old/'windows'/label/name).read_bytes();(same_pe if same else changed_pe).append(label+'/'+name);assert same==(not name.endswith('.ds'));p=pefile.PE(str(work/name));assert set(item['imports'])<={'KERNEL32.dll','USER32.dll','GDI32.dll','SETUPAPI.dll','COMCTL32.dll'}
   if name.endswith('.ds'):assert [s.name for s in p.DIRECTORY_ENTRY_EXPORT.symbols]==[b'DS_Entry']
   if row['arch']=='x86':
    section=next(s for s in p.sections if s.Name.rstrip(b'\0')==b'.text');sse.extend((label,hex(i.address)) for i in capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32).disasm(section.get_data()[:section.Misc_VirtualSize],p.OPTIONAL_HEADER.ImageBase+section.VirtualAddress) if 'xmm' in i.op_str)
  if row['kind']=='capture':assert build['unedited_preview_snapshot'] and build['live_preview_brightness_contrast_type'] and build['preview_BW_palette_and_indexed_RGB_branch'] and not build['full_ordered_edits_complete']
 assert (count,len(changed_pe),len(same_pe))==(18,4,14) and not sse
 edits=read(HERE/'PE-edits-results.json');assert edits['cases_per_arch']==1800 and edits['calls']==7200
 for row in edits['rows']:
  assert row['sha256']==reference['sha256'] and row['stack_and_nonvolatile_registers_checked'] and row['full_width_pointers'] and row['PE_sha256']==sha((HERE/'windows'/('capture-x86' if row['bits']==32 else 'capture-x64')/'m1136_twain_capture_partial.ds').read_bytes())
 settings=read(HERE/'PE-settings-results.json');assert len(settings['rows'])==68 and settings['paint_calls']==476 and settings['pane_calls']==816 and settings['reentries_rejected']==748
 assert sum(r['palette_attachments'] for r in settings['rows'])==16
 for row in settings['rows']:
  assert row['live_edit_rounds']==3 and row['raw_preview_profile_and_neutral_edits_checked'] and row['worker_orientation_snapshot_checked'] and row['constrained_mouse_result_matches_original'] and row['paint_calls']==7 and row['reentries_rejected']==11 and row['subclass_removed']==1 and not row['real_USB_calls'] and not row['Windows_execution']
  assert row['nonvolatile_registers_and_stack_guards_passed'] and row['full_width_handles_and_callback_arguments']
  assert row['main_module_gets']==row['main_module_frees']==row['progress_module_gets']==row['progress_module_frees']==1
  assert row['worker_module_gets']==row['worker_module_frees']==row['acquisition_fixtures']==row['release_fixtures']==(2 if row['flow']=='final' else 1)
  assert row['preview_sha256']==next(r for r in images['rows'] if r['name']==f"ui-{row['pixel']}-{row['orientation']}")['sha256']
 progress=read(HERE/'PE-progress-results.json');assert (progress['total_calls'],progress['worker_callbacks'],progress['dialog_callbacks'],progress['application_reentries_rejected'])==(112,4,28,10)
 layouts=read(HERE/'source-layouts.json');assert layouts==[dict(arch='x86',profile_offset=188,brightness_offset=824,contrast_offset=836,orientation_offset=8338),dict(arch='x64',profile_offset=224,brightness_offset=888,contrast_offset=900,orientation_offset=8506)]
 delivery=read(HERE/'source-rebuild-result.json');check(ROOT/delivery['path'],delivery['archive']);assert (delivery['files'],delivery['isolated_tests'])==(152,80)
 with zipfile.ZipFile(ROOT/delivery['path']) as z:
  assert len(z.namelist())==152 and not any(n.lower().endswith(('.dll','.exe','.ds','.sys','.lib','.so','.dylib','.iso')) for n in z.namelist())
  for name,item in json.loads(z.read('SOURCE-PINS.json')).items():
   raw=z.read(name);assert pin(raw)==item and raw==(HERE/'source-only-rebuild'/name).read_bytes()
   if name not in ('COPYING','BUILD.md','README.md'):assert raw==(ROOT/name).read_bytes(),name
  assert z.read('BUILD.md')==(HERE/'BUILD.md').read_bytes()
 assert sum(len(r['artifacts']) for r in delivery['builds'])==18
 for row in delivery['builds']:
  assert not row['wait'] and row['source_pins_match'] and row['PE_byte_identical']
  for name,item in row['artifacts'].items():check(HERE/'source-rebuild-builds'/(row['kind']+'-'+row['arch'])/name,item);assert (HERE/'source-rebuild-builds'/(row['kind']+'-'+row['arch'])/name).read_bytes()==(HERE/'windows'/(row['kind']+'-'+row['arch'])/name).read_bytes()
 raw=(HERE/'source-tests.stderr').read_bytes();assert b'Ran 80 tests' in raw and b'\nOK\n' in raw
 if '--pre-pi' in sys.argv:print(json.dumps(dict(result='PASS-source-host-PE-source-package-and-previous-evidence',changed_sources=12,new_sources=6,previous_evidence_unchanged=4107)));return
 directory=HERE/'pi-native';receipt=read(directory/'ssh-result.json');assert receipt['ssh_wait']==0 and not receipt['ssh.stderr']['bytes']
 for stream in ('stdout','stderr'):check(directory/('ssh.'+stream),receipt['ssh.'+stream])
 raw_pi=read(directory/'ssh.stdout');pi=read(directory/'result.json');assert pi['source_pins']==raw_pi['source_pins']==read(directory/'source-pins.json');source_check(pi['source_pins'],directory/'sources')
 assert (len(pi['commands']),len(pi['artifacts']),pi['settings_cases'],pi['async_cases'],pi['bound_cases'],pi['ui_cases'],pi['preview_edit_cases'],pi['preview_edit_builds'],pi['preview_edit_groups'],pi['live_UI_images'],pi['uid'],pi['root_invocations'])==(1462,12,29,39,918,269,1800,2,5,128,1000,0)
 assert all(c['wait']==0 and c['stderr']['bytes']==0 for c in pi['commands'])
 for key in ('USB_opened','services_modified','documents_accessed','Windows_execution','VM_mutations','Windows_GDI_executed','driver_complete'):assert pi[key] is False
 for label,test_name,size in [('selection','test_twain_selection.py',71232),('orientation','test_scan_orientation.py',303300),('preview-edit','test_scan_preview_edit.py',1905600)]:
  data,expected=runpy.run_path(str(ROOT/test_name))['corpus']();assert data==(directory/('sources/'+label+'-input.bin')).read_bytes() and expected==(directory/('sources/'+label+'-expected.bin')).read_bytes() and len(expected)==size
  for opt in ('O0','O2'):assert next(c for c in pi['commands'] if c['label']==label+'-'+opt+'-vectors')['stdout']==pin(expected)
 for name,item in pi['artifacts'].items():
  path=directory/'binaries'/name;check(path,item);raw=path.read_bytes();assert raw==base64.b64decode(raw_pi['artifacts'][name]['data'],validate=True) and raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40
  r=subprocess.run(['/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-readelf','-d',str(path)],capture_output=True,timeout=20);assert not r.returncode and not r.stderr;needed=[line.split('[')[1].split(']')[0] for line in r.stdout.decode().splitlines() if '(NEEDED)' in line];assert set(needed)<={'libc.so.6','libgcc_s.so.1','libpthread.so.0'}
 for field,folder,raw_field,n in [('image_pins','preview','images',4),('orientation_image_pins','orientation-UI','orientation_images',32),('orientation_transfer_pins','orientation-transfers','orientation_transfers',192),('live_image_pins','live-UI','live_images',128)]:
  assert len(pi[field])==n
  for name,item in pi[field].items():
   path=directory/folder/(name+'.bin');check(path,item);raw=path.read_bytes();assert raw==base64.b64decode(raw_pi[raw_field][name],validate=True) and raw==(HERE/'images'/(('ui-preview-'+name if field=='image_pins' else name)+'.stdout')).read_bytes()
 for name in ('windows-run.stderr','host-run.stderr','delivery-run.stderr','pi-run.stderr','PE-settings.stderr','PE-progress.stderr','PE-edits.stderr','images-run.stderr','original-fixed.stderr'):assert not (HERE/name).read_bytes(),name
 report=(HERE/'REPORT.md').read_text();assert delivery['archive']['sha256'] in report and pi['directory'] in report and '未完成' in report
 sources={name:sha((ROOT/name).read_bytes()) for name in sorted(set(previous)|set(baseline['new_sources']))};assert len(sources)==605;(HERE/'current-source-pins.json').write_text(json.dumps(sources,indent=2)+'\n')
 evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and p.name not in ('evidence-pins.json','final-check.json') and '__pycache__' not in p.parts};(HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
 result=dict(result='PASS-unedited-live-preview-increment-NOT-full-driver',previous_inputs=599,modified_inputs=changed,new_sources=baseline['new_sources'],current_inputs=605,previous_evidence_unchanged=4107,evidence_pins=len(evidence),original_component_compositions=1800,original_record_control_cases=1001,whole_original_Apply_executed=False,bound_scenarios_per_build=918,bound_UI_scenarios=269,new_UI_scenarios=148,live_images=128,total_preview_images=164,unchanged_orientation_transfers=192,own_PE_edit_calls=7200,own_PE_settings_calls=settings['calls'],own_PE_paint_calls=476,own_PE_pane_callbacks=884,own_PE_reentries_rejected=748,own_PE_live_edit_rounds=204,current_PE_files=18,changed_DS_files=changed_pe,unchanged_PE_files=14,x86_SSE_operands=sse,source_PE_rebuilds=18,isolated_methods=80,source_archive=delivery['archive'],Pi_commands=1462,Pi_ELFs=pi['artifacts'],Pi_directory=pi['directory'],Pi_ssh_wait=0,unedited_preview_connected=True,live_brightness_contrast_type_connected=True,full_ordered_edits_complete=False,original_full_UI_complete=False,Windows_executions_this_stage=0,physical_scans_this_stage=0,USB_operations_this_stage=0,VM_mutations_this_stage=0,driver_complete=False)
 (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('modified_inputs','new_sources','Pi_ELFs')},indent=2))
if __name__=='__main__':main()
