"""Independent evidence checks for the frame component, full goal stays open."""
from pathlib import Path
import base64,hashlib,json,struct,subprocess,zipfile
import pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(b):return dict(bytes=len(b),sha256=sha(b))
def check(p,r):assert pin(p.read_bytes())=={k:r[k] for k in ('bytes','sha256')},str(p)
def main():
 prev=read(HERE/'previous-source-pins.json');base=read(HERE/'baseline.json');assert len(prev)==550 and len(base['new_sources'])==6;changed=[]
 for n,h in prev.items():
  if sha((ROOT/n).read_bytes())!=h:assert n in base['planned_changes'] and sha((HERE/'before'/n).read_bytes())==h,n;changed.append(n)
 assert len(changed)==3 and set(changed)==set(base['planned_changes'])
 for r in read(HERE/'original-sources.json'):check(ROOT/r['path'],r)
 ref=read(HERE/'original-reference-results.json');raw=(HERE/'original-frame-vectors.bin').read_bytes();assert pin(raw)=={k:ref[k] for k in ('bytes','sha256')}
 assert ref['cases']==240 and ref['conversion_frames']==48 and ref['enlargement_frames']==192 and ref['palettes']==8 and ref['full_resizer_body_executed'] and ref['final_three_error_arrays_compared'] and ref['composed_constructor_and_quantizer'] and not ref['whole_SDK_ColorRes_executed'] and ref['allocator_TLS_GDI_palette_row_fixtures'] and not ref['Windows_execution'] and not ref['physical_scan']
 cases=read(HERE/'cases.json');palettes=read(HERE/'palettes.json');assert len(cases)==240 and len(palettes)==8;offset=0;conversion=0;gray=0;error_frames=0;resize_palettes={}
 for c in cases:
  assert c['offset']==offset and c['bytes']==1028+c['output_bytes']+c['error_bytes'];body=raw[offset:offset+c['bytes']];assert sha(body)==c['sha256'] and struct.unpack_from('<I',body)[0]==c['count'];offset+=c['bytes']
  if c['kind']=='convert':
   conversion+=1;assert len(bytes.fromhex(c['input']))==c['stride']*c['height'] and c['output_bytes']==c['width']*c['height'] and c['workspace_bytes']==2231312;width=c['width'];assert bool(c['error_bytes'])==bool(c['dither'])
  else:
   assert c['kind']=='enlarge' and len(bytes.fromhex(c['input']))==c['stride']*c['sh'] and c['output_bytes']==c['dw']*c['dh'];width=c['dw'];gray+=int(c['linear_gray']);resize_palettes[c['palette']]=resize_palettes.get(c['palette'],0)+1;assert bool(c['error_bytes'])!=c['linear_gray']
  if c['error_bytes']:error_frames+=1;assert c['error_bytes']==12*(width+2) and c['error_offset_in_work']+c['error_bytes']<=c['workspace_bytes']
 assert offset==len(raw) and conversion==48 and gray==24 and error_frames==210 and set(resize_palettes.values())=={24}
 assert ref['branches']=={'convert-(0, 0)':6,'convert-(0, 1)':36,'convert-(1, 1)':6} and ref['original_resizer_events']['0x1002d250']==192 and ref['original_resizer_events']['0x1002d180']==120
 assert read(HERE/'cases.checkpoint.json')==cases and (HERE/'vectors.checkpoint.bin').read_bytes()==raw and not (HERE/'original-run.stderr').read_bytes()
 assert b'0x1005e9d1' in (HERE/'initial-limit-original-run.stderr').read_bytes() and b'build_adaptive_win32.py' in (HERE/'delivery-run.stderr-initial-wrong-baseline').read_bytes()
 rows=read(HERE/'windows-results.json');audit=read(HERE/'instruction-audits.json');assert len(rows)==14 and len(audit['prior_PE_files_unchanged'])==14 and len(audit['new_artifacts'])==2;PEs=0
 for row in rows:
  assert not row['wait'] and not row['Windows_execution'];label=row['kind']+'-'+row['arch'];work=HERE/'windows'/label;built=read(work/'build-result.json');assert all(not c['returncode'] for c in built['commands'])
  for n,h in built['sources'].items():
   source=ROOT/n if (ROOT/n).is_file() else ROOT/'driver_reimplementation/native'/n;assert sha(source.read_bytes())==h,n
  for n,r in row['artifacts'].items():
   check(work/n,r);PEs+=1
   if row['kind']!='frame':assert (work/n).read_bytes()==(HERE.parent/'adaptive-palette/windows'/label/n).read_bytes()
 assert PEs==16 and next(r for r in audit['new_artifacts'] if r['arch']=='x86')['SSE_operands']==0 and next(r for r in audit['new_artifacts'] if r['arch']=='x64')['unwind_records']==31
 cpu=read(HERE/'windows-CPU-results.json');assert len(cpu['builds'])==2 and not cpu['original_SDK_ABI'] and not cpu['Windows_execution'] and not (HERE/'CPU-run.stderr').read_bytes()
 for c in cpu['builds']:
  assert (c['calls'],c['cases'],c['in_place_frames'])==(528,240,48) and c['nonvolatile_integer_and_XMM_registers_preserved'] and c['stack_cleanup_checked'] and c['x64_integer_seeds_full_width'] and c['source_system_palette_and_page_immutable'] and c['output_and_workspace_guards_intact'] and c['x87_control_word']=='0x027f' and c['MXCSR_control']=='0x1f80'
  assert c['x64_high_address_buffers']==(c['arch']=='x64') and (HERE/('windows-'+c['arch']+'-vectors.bin')).read_bytes()==raw;check(HERE/'windows'/('frame-'+c['arch'])/'m1136_indexed_frame_partial.dll',c)
 pi_dir=HERE/'pi-native';receipt=read(pi_dir/'ssh-result.json');assert receipt['ssh_wait']==0 and not receipt['ssh.stderr']['bytes']
 for n in ('stdout','stderr'):check(pi_dir/('ssh.'+n),receipt['ssh.'+n])
 pi=read(pi_dir/'result.json');wire=read(pi_dir/'ssh.stdout');pins=read(pi_dir/'source-pins.json');assert pi['source_pins']==wire['source_pins']==pins and len(pins)==12
 for n,h in pins.items():assert sha((ROOT/n).read_bytes())==sha((pi_dir/'sources'/n).read_bytes())==h,n
 assert pi['uid']==1000 and not pi['root_invocations'] and len(pi['commands'])==5 and len(pi['artifacts'])==3 and pi['shared_library_loaded'] and all(not c['wait'] and not c['stderr']['bytes'] for c in pi['commands'])
 assert (pi['cases'],pi['conversion_frames'],pi['enlargement_frames'],pi['in_place_frames'],pi['unit_groups'],pi['unit_builds'])==(240,48,192,48,14,2) and (pi_dir/'frame-vectors.output').read_bytes()==base64.b64decode(wire['vectors'],validate=True)==raw
 for n in ('USB_opened','GDI_accessed','services_modified','documents_accessed','Windows_execution','VM_mutations','driver_complete'):assert pi[n] is False
 elves={}
 for n,item in pi['artifacts'].items():
  p=pi_dir/'binaries'/n;check(p,item);body=p.read_bytes();assert body==base64.b64decode(wire['artifacts'][n]['data'],validate=True) and body[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',body,18)[0]==40
  r=subprocess.run(['/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-readelf','-d',str(p)],capture_output=True,timeout=20);assert not r.returncode and not r.stderr;needed=[l.split('[')[1].split(']')[0] for l in r.stdout.decode().splitlines() if '(NEEDED)' in l];assert set(needed)<={'libc.so.6','libgcc_s.so.1'};elves[n]=dict(**item,needed=needed)
 d=read(HERE/'source-rebuild-result.json');check(ROOT/d['path'],d['archive']);assert (d['files'],d['isolated_tests'])==(103,54) and b'Ran 54 tests' in (HERE/'source-tests.stderr').read_bytes() and b'\nOK\n' in (HERE/'source-tests.stderr').read_bytes()
 with zipfile.ZipFile(ROOT/d['path']) as z:
  assert len(z.namelist())==103 and not any(n.lower().endswith(('.dll','.exe','.ds','.sys','.lib','.so','.dylib','.iso')) for n in z.namelist())
  for n,item in json.loads(z.read('SOURCE-PINS.json')).items():
   body=z.read(n);assert pin(body)==item and body==(HERE/'source-only-rebuild'/n).read_bytes()
   if n not in ('COPYING','BUILD.md','README.md'):assert body==(ROOT/n).read_bytes(),n
  assert z.read('BUILD.md')==(HERE/'BUILD.md').read_bytes()
 count=0
 for row in d['builds']:
  assert not row['wait'] and row['source_pins_match'] and row['PE_byte_identical']
  for n,item in row['artifacts'].items():check(HERE/'source-rebuild-builds'/(row['kind']+'-'+row['arch'])/n,item);count+=1
 assert count==16
 report=(HERE/'REPORT.md').read_text();assert d['archive']['sha256'] in report and '未完成' in report and '192' in report
 current={n:sha((ROOT/n).read_bytes()) for n in sorted(set(prev)|set(base['new_sources']))};assert len(current)==556;(HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
 evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and p.name not in ('evidence-pins.json','final-check.json')};(HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
 result=dict(result='PASS-indexed-frame-conversion-and-palette-aware-enlargement-NOT-capture-edit-cache-transfer-UI-SDK-Windows-or-driver-acceptance',previous_inputs=550,modified_inputs=changed,new_sources=base['new_sources'],current_inputs=556,evidence_pins=len(evidence),isolated_methods=54,source_archive=d['archive'],source_PE_rebuilds=16,prior_PE_files_unchanged=14,private_helper_exports=4,original_SDK_ABI=False,original_cases=240,conversion_frames=48,enlargement_frames=192,gray_frames=24,frames_with_final_three_error_arrays=210,reference_bytes=len(raw),reference_sha256=ref['sha256'],unit_groups=14,PNG_images_decoded=16,Pi_commands=5,Pi_ssh_wait=0,Pi_ELFs=elves,Pi_vectors_retrieved_match=True,own_CPU_calls_per_arch=528,in_place_conversions_per_arch=48,x64_high_address_and_full_register_values_checked=True,x86_SSE_operands=0,x64_unwind_records=31,indexed_frame_conversion_implemented=True,indexed_enlargement_implemented=True,capture_edit_cache_transfer_wiring=False,TWPT_PALETTE_supported=False,real_preview_UI_connected=False,full_SDK_ColorRes_executed=False,Windows_executions_this_stage=0,physical_scans_this_stage=0,USB_operations_this_stage=0,GDI_operations_this_stage=0,service_changes_this_stage=0,VM_mutations_this_stage=0,driver_complete=False)
 (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('modified_inputs','Pi_ELFs')},indent=2))
if __name__=='__main__':main()
