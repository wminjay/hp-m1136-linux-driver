"""Seal this functional increment without claiming full driver acceptance."""
from pathlib import Path
from collections import Counter
import base64,difflib,hashlib,io,json,runpy,struct,subprocess,sys,zipfile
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
def dib(raw):
 count=struct.unpack_from('<I',raw,32)[0];return Image.open(io.BytesIO(b'BM'+struct.pack('<IHHI',len(raw)+14,0,0,54+4*count)+raw)).convert('RGB')
def main():
 base=read(HERE/'baseline.json');old=HERE.parent/base['previous_stage'];previous=read(HERE/'previous-source-pins.json');assert len(previous)==593 and previous==read(old/'current-source-pins.json');changed=[]
 for name,digest in previous.items():
  if sha((ROOT/name).read_bytes())!=digest:assert name in base['planned_changes'] and sha((HERE/'before'/name).read_bytes())==digest,name;changed.append(name)
 assert set(changed)==set(base['planned_changes']) and len(changed)==18 and len(base['new_sources'])==6
 previous_evidence=read(old/'evidence-pins.json');assert len(previous_evidence)==2284
 for name,item in previous_evidence.items():check(old/name,item)
 original=read(HERE/'original-results.json');assert original['cases']==8000 and original['groups']==dict(pixels=320,to=960,**{'from':960},move=640,ratio=5120)
 assert not original['Windows_execution'] and not original['USB_opened'];check(HERE/'original-vectors.bin',original)
 assert sha((ROOT/original['source_pixels']).read_bytes())=='4eed2333beb66899129f23843c7fd95adc6360b5b9aeabab9730e588c5467c5b'
 assert sha((ROOT/original['source_selection']).read_bytes())=='da1d5d74d3bde07df85f4fe6792520712b8414766aed06e982914663d4671253'
 cases=read(HERE/'cases.json');wire=(HERE/'original-vectors.bin').read_bytes();assert len(cases)==8000 and len(wire)==239300 and Counter(c['kind'] for c in cases)==original['groups']
 for c in cases:assert sha(wire[c['offset']:c['offset']+c['bytes']])==c['sha256'] and c['input'].get('valid',True)
 raw=(HERE/'current-host-tests.stderr').read_bytes();assert b'Ran 14 tests' in raw and b'\nOK\n' in raw
 bound=runpy.run_path(str(ROOT/'test_capture_win32.py'));assert (len(bound['STEMS']),len(bound['CASES']),len(bound['UI_CASES']),len(bound['UI_ORIENTATION_CASES']),len(bound['ORIENTATION_CASES']))==(25,770,121,74,192)
 host=read(HERE/'capture-host/result.json');prior_host=read(old/'capture-host/result.json');assert (host['commands'],host['frames'],host['bytes'],host['independent_images_decoded'])==(204,408,3235060,204)
 source_check(host['source_pins'],HERE/'capture-host/sources')
 for row in host['rows']:
  path=HERE/'capture-host'/(row['name']+'.stdout');check(path,row);assert path.read_bytes()==(old/'capture-host'/path.name).read_bytes() and not path.with_suffix('.stderr').read_bytes()
 for row in host['ui_rows']:check(HERE/'capture-host'/('ui-'+row['pixel']+'.stdout'),row);assert row in prior_host['ui_rows']
 images=read(HERE/'orientation-images/result.json');assert (images['ui_images'],images['transfer_images'],len(images['ui']),len(images['transfers']))==(32,192,32,192)
 source_check(images['source_pins']);assert images['source_pins']==host['source_pins'];check(HERE/'orientation-images/original-UI-RGB.bin',images['UI_expected']);assert images['UI_expected']['bytes']==50688
 expected=(HERE/'orientation-images/original-UI-RGB.bin').read_bytes();expected_rows=read(HERE/'orientation-images/original-UI-cases.json')
 assert len(expected_rows)==32 and expected==(HERE/'orientation-images-initial/original-UI-RGB.bin').read_bytes()
 for row in expected_rows:assert pin(expected[row['offset']:row['offset']+row['bytes']])=={k:row[k] for k in ('bytes','sha256')}
 for row in images['ui']+images['transfers']:
  name=row['name'];path=HERE/'orientation-images'/(name+'.stdout');check(path,row);raw=path.read_bytes();assert raw==(HERE/'orientation-images-initial'/path.name).read_bytes() and not path.with_suffix('.stderr').read_bytes()
  if name.startswith('ui-'):
   image=dib(raw);assert Image.open(HERE/'orientation-images'/(name+'.png')).convert('RGB').tobytes()==image.tobytes();ref=next(r for r in expected_rows if r['name']==name);assert image.tobytes()==expected[ref['offset']:ref['offset']+ref['bytes']]
  else:
   magic,w,h,pixel,flag,xfer,stride,n=struct.unpack_from('<8I',raw);assert (magic,w,h,pixel,flag,xfer)==(0x3144524f,row['w'],row['h'],row['pixel'],row['flag'],row['xfer']) and len(raw)==800+n
   if xfer==0:image=dib(raw[800:])
   elif xfer==1:image=Image.open(io.BytesIO(raw[800:])).convert('RGB')
   else:
    mode=('1','L','RGB','P')[pixel];image=Image.frombytes(mode,(w,h),raw[800:],'raw',mode,stride,1)
    if pixel==3:image.putpalette(raw[32:800])
    image=image.convert('RGB')
  assert image.size==(row['w'],row['h']) and sha(image.tobytes())==row['RGB_sha256'],name
 windows=read(HERE/'windows-results.json');artifacts=0;changed_pe=[];same_pe=[];sse=[]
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
   assert build['preview_selection_connected'] and build['physical_selection_controls_connected'] and build['quarter_turn_mirror_capture_connected'] and build['aspect_constraint_connected'] and not build['original_tabs_complete']
   old_row=next(r for r in read(old/'windows-results.json') if r['kind']==row['kind'] and r['arch']==row['arch']);assert set(next(iter(old_row['artifacts'].values()))['imports'])==set(item['imports'])
 assert (artifacts,len(changed_pe),len(same_pe))==(18,4,14) and not sse
 geometry=read(HERE/'PE-geometry-results.json');assert geometry['cases_per_arch']==8000 and geometry['calls']==16640
 for row in geometry['rows']:
  assert row['sha256']==original['sha256'] and row['full_width_pointers'] and row['nonvolatile_registers_and_stack_guards'] and row['PE_sha256']==sha((HERE/'windows'/('capture-x86' if row['bits']==32 else 'capture-x64')/'m1136_twain_capture_partial.ds').read_bytes())
 pe=read(HERE/'PE-settings-results.json');assert (pe['calls'],pe['paint_calls'],pe['pane_calls'],pe['reentries_rejected'],len(pe['rows']))==(3810,272,816,544,68)
 assert sum(r['palette_attachments'] for r in pe['rows'])==32
 for row in pe['rows']:
  path=HERE/'windows'/('capture-x86' if row['bits']==32 else 'capture-x64')/'m1136_twain_capture_partial.ds';assert sha(path.read_bytes())==row['PE_sha256'] and row['pane_callbacks']==12 and row['subclass_removed']==1 and row['paint_calls']==4 and row['reentries_rejected']==8
  for flag in ('worker_orientation_snapshot_checked','constrained_mouse_result_matches_original','full_width_handles_and_callback_arguments','nonvolatile_registers_and_stack_guards_passed','acquisition_and_release_are_fixtures'):assert row[flag]
  assert row['main_module_gets']==row['main_module_frees']==row['progress_module_gets']==row['progress_module_frees']==1 and not row['real_USB_calls'] and not row['Windows_execution']
  assert row['worker_module_gets']==row['worker_module_frees']==row['acquisition_fixtures']==row['release_fixtures']==(2 if row['flow']=='final' else 1)
  assert row['preview_sha256']==next(r for r in images['ui'] if (r['pixel'],r['flag'])==(row['pixel'],row['orientation']))['sha256']
 progress=read(HERE/'PE-progress-results.json');assert (progress['total_calls'],progress['worker_callbacks'],progress['dialog_callbacks'],progress['application_reentries_rejected'])==(112,4,28,10)
 assert read(HERE/'source-layouts.json')==[dict(arch='x86',orientation_offset=8338),dict(arch='x64',orientation_offset=8506)]
 delivery=read(HERE/'source-rebuild-result.json');check(ROOT/delivery['path'],delivery['archive']);assert (delivery['files'],delivery['isolated_tests'])==(146,78)
 correction=read(HERE/'delivery-readme-correction.json');check(HERE/'initial-delivery'/Path(delivery['path']).name,correction['initial_archive']);check(HERE/'initial-delivery/readme-corrected-source.zip',correction['intermediate_archive']);assert delivery['archive']==correction['current_archive']
 with zipfile.ZipFile(ROOT/delivery['path']) as z,zipfile.ZipFile(HERE/'initial-delivery'/Path(delivery['path']).name) as initial:
  assert len(z.namelist())==146 and set(z.namelist())==set(initial.namelist()) and not any(n.lower().endswith(('.dll','.exe','.ds','.sys','.lib','.so','.dylib','.iso')) for n in z.namelist())
  assert [n for n in z.namelist() if z.read(n)!=initial.read(n)]==correction['changed_entries']==['BUILD.md','README.md','SOURCE-PINS.json']
  for name,item in json.loads(z.read('SOURCE-PINS.json')).items():
   raw=z.read(name);assert pin(raw)==item and raw==(HERE/'source-only-rebuild'/name).read_bytes()
   if name not in ('COPYING','BUILD.md','README.md'):assert raw==(ROOT/name).read_bytes(),name
  assert z.read('BUILD.md')==(HERE/'BUILD.md').read_bytes()
 assert sum(len(r['artifacts']) for r in delivery['builds'])==18
 for row in delivery['builds']:
  assert not row['wait'] and row['source_pins_match'] and row['PE_byte_identical']
  for name,item in row['artifacts'].items():check(HERE/'source-rebuild-builds'/(row['kind']+'-'+row['arch'])/name,item);assert (HERE/'source-rebuild-builds'/(row['kind']+'-'+row['arch'])/name).read_bytes()==(HERE/'windows'/(row['kind']+'-'+row['arch'])/name).read_bytes()
 assert b'Ran 78 tests' in (HERE/'source-tests.stderr').read_bytes() and b'\nOK\n' in (HERE/'source-tests.stderr').read_bytes()
 if '--pre-pi' in sys.argv:print(json.dumps(dict(result='PASS-current-source-original-host-PE-package-and-previous-evidence',previous_evidence_unchanged=2284,changed_sources=18,new_sources=6)));return
 directory=HERE/'pi-native';receipt=read(directory/'ssh-result.json');assert receipt['ssh_wait']==0 and not receipt['ssh.stderr']['bytes']
 for key in ('stdout','stderr'):check(directory/('ssh.'+key),receipt['ssh.'+key])
 raw_pi=read(directory/'ssh.stdout');pi=read(directory/'result.json');assert pi['source_pins']==raw_pi['source_pins']==read(directory/'source-pins.json');source_check(pi['source_pins'],directory/'sources')
 initial=HERE/'pi-initial';first=read(initial/'ssh-result.json');assert first['ssh_wait']==1 and b'misleading-indentation' in (initial/'ssh.stderr').read_bytes()
 for key in ('stdout','stderr'):check(initial/('ssh.'+key),first['ssh.'+key])
 old_pins=read(initial/'source-pins.json');assert set(old_pins)==set(pi['source_pins']);assert [n for n in old_pins if old_pins[n]!=pi['source_pins'][n]]==['test_capture_win32.c']
 for name,digest in old_pins.items():assert sha((initial/'sources'/name).read_bytes())==digest,name
 before=(initial/'sources/test_capture_win32.c').read_text();after=(ROOT/'test_capture_win32.c').read_text();assert before.replace('if(strstr(name,"final"))ui_orientation_final(pixel,flag,selected);return;','if(strstr(name,"final")) {ui_orientation_final(pixel,flag,selected);}\n        return;')==after
 commands=pi['commands'];prior=pi['initial_commands'];assert prior==raw_pi['initial_commands'] and len(prior)==176 and len(commands)==1175 and commands[:175]==prior[:175]
 assert prior[-1]['label']=='compile-bound-25' and prior[-1]['wait']==1 and prior[-1]['stderr']['bytes'] and all(not c['wait'] and not c['stderr']['bytes'] for c in commands) and pi['corrected_test_source_only']
 assert (len(pi['artifacts']),pi['settings_cases'],pi['async_cases'],pi['bound_cases'],pi['ui_cases'],pi['orientation_cases'],pi['orientation_builds'],pi['selection_cases'],pi['selection_builds'],pi['uid'],pi['root_invocations'])==(10,27,39,770,121,8000,2,2544,2,1000,0)
 assert len(pi['reused_objects'])==25 and pi['reused_objects']==raw_pi['reused_objects']
 for item in pi['reused_objects'].values():assert item['source_sha256']==pi['source_pins'][item['source']] and item['bytes']>0 and len(item['sha256'])==64
 for key in ('USB_opened','services_modified','documents_accessed','Windows_execution','VM_mutations','Windows_GDI_executed','driver_complete'):assert pi[key] is False
 for label,expected_size in (('selection',2544*28),('orientation',303300)):
  expected=(directory/('sources/'+label+'-expected.bin')).read_bytes();assert len(expected)==expected_size
  data,gold=runpy.run_path(str(ROOT/('test_twain_selection.py' if label=='selection' else 'test_scan_orientation.py')))['corpus']();assert data==(directory/('sources/'+label+'-input.bin')).read_bytes() and gold==expected
  for opt in ('O0','O2'):assert next(c for c in commands if c['label']==label+'-'+opt+'-vectors')['stdout']==pin(expected)
 for name,item in pi['artifacts'].items():
  path=directory/'binaries'/name;check(path,item);raw=path.read_bytes();assert raw==base64.b64decode(raw_pi['artifacts'][name]['data'],validate=True) and raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40
  r=subprocess.run(['/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-readelf','-d',str(path)],capture_output=True,timeout=20);assert not r.returncode and not r.stderr;needed=[line.split('[')[1].split(']')[0] for line in r.stdout.decode().splitlines() if '(NEEDED)' in line];assert set(needed)<={'libc.so.6','libgcc_s.so.1','libpthread.so.0'}
 for field,folder,raw_field,reference in [('image_pins','preview','images','capture-host'),('orientation_image_pins','orientation-UI','orientation_images','orientation-images'),('orientation_transfer_pins','orientation-transfers','orientation_transfers','orientation-images')]:
  assert len(pi[field])=={'image_pins':4,'orientation_image_pins':32,'orientation_transfer_pins':192}[field]
  for name,item in pi[field].items():
   path=directory/folder/(name+'.bin');check(path,item);raw=path.read_bytes();assert raw==base64.b64decode(raw_pi[raw_field][name],validate=True) and raw==(HERE/reference/(('ui-'+name if field=='image_pins' else name)+'.stdout')).read_bytes()
 for name in ('windows-run.stderr','capture-run.stderr','delivery-run.stderr','pi-run.stderr','pi-resume.stderr','PE-settings.stderr','PE-progress.stderr','PE-geometry.stderr','original-run.stderr','images-run.stderr'):assert not (HERE/name).read_bytes(),name
 report=(HERE/'REPORT.md').read_text();assert delivery['archive']['sha256'] in report and pi['directory'] in report and '未完成' in report
 sources={name:sha((ROOT/name).read_bytes()) for name in sorted(set(previous)|set(base['new_sources']))};assert len(sources)==599;(HERE/'current-source-pins.json').write_text(json.dumps(sources,indent=2)+'\n')
 evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and p.name not in ('evidence-pins.json','final-check.json') and '__pycache__' not in p.parts};(HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
 result=dict(result='PASS-quarter-turn-mirror-aspect-and-native-connection-NOT-full-driver',previous_inputs=593,modified_inputs=changed,new_sources=base['new_sources'],current_inputs=599,previous_evidence_unchanged=2284,evidence_pins=len(evidence),original_cases=8000,original_ratio_cases=5120,host_O2_ASan_UBSan_passed=True,bound_scenarios_per_build=770,bound_UI_scenarios=121,new_UI_scenarios=74,new_transfer_scenarios=192,own_PE_geometry_calls=16640,own_PE_settings_calls=3810,own_PE_pane_callbacks=884,own_PE_reentries_rejected=544,own_PE_progress_calls=112,current_PE_files=18,changed_DS_files=changed_pe,unchanged_PE_files=14,x86_SSE_operands=sse,transfer_bytes_unchanged=3235060,orientation_UI_images=32,orientation_transfer_images=192,source_PE_rebuilds=18,isolated_methods=78,source_archive=delivery['archive'],Pi_commands=1175,Pi_initial_failure_retained=True,Pi_reused_objects=25,Pi_initial_object_hash_snapshot=False,Pi_ELFs=pi['artifacts'],Pi_directory=pi['directory'],Pi_ssh_wait=0,rotation_mirror_constraint_connected=True,unedited_original_and_full_ordered_edits_complete=False,original_full_UI_complete=False,Windows_executions_this_stage=0,physical_scans_this_stage=0,USB_operations_this_stage=0,VM_mutations_this_stage=0,driver_complete=False)
 (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('modified_inputs','new_sources','Pi_ELFs')},indent=2))
if __name__=='__main__':main()
