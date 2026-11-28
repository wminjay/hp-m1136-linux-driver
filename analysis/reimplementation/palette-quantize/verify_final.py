"""Verify indexed arithmetic evidence without accepting the full driver."""
from pathlib import Path
import base64,hashlib,json,struct,subprocess,zipfile
import pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(b):return dict(bytes=len(b),sha256=sha(b))
def check(p,r):assert pin(p.read_bytes())=={k:r[k] for k in ('bytes','sha256')},str(p)
def main():
 prev=read(HERE/'previous-source-pins.json');base=read(HERE/'baseline.json');assert len(prev)==538 and len(base['new_sources'])==6;changed=[]
 for n,h in prev.items():
  if sha((ROOT/n).read_bytes())!=h:assert n in base['planned_changes'] and sha((HERE/'before'/n).read_bytes())==h,n;changed.append(n)
 assert len(changed)==3 and set(changed)==set(base['planned_changes'])
 for r in read(HERE/'original-sources.json'):check(ROOT/r['path'],r)
 ref=read(HERE/'original-reference-results.json');raw=(HERE/'original-indexed-vectors.bin').read_bytes();near=(HERE/'original-nearest.bin').read_bytes();assert pin(raw)=={k:ref[k] for k in ('bytes','sha256')} and len(near)==ref['matcher_bytes']==5000 and sha(near)==ref['matcher_sha256']
 frames=read(HERE/'frame-cases.json');queries=read(HERE/'nearest-cases.json');palettes=read(HERE/'palettes.json');assert len(frames)==ref['frames']==120 and sum(c['height'] for c in frames)==ref['rows']==1191 and len(queries)==ref['matcher_cases']==2500 and len(raw)==279913 and ref['error_bytes']==260580
 assert ref['original_classification_cache_seed_matcher_error_loops_executed'] and ref['original_MemoryCompare_executed'] and ref['allocator_and_copy_clear_import_fixtures'] and ref['original_SDK_pixel_ColorRes_not_executed']
 assert ref['original_function_calls']=={'0x1002e020':7669,'0x100537f0':137,'0x1005cb00':69} and {c['match'] for c in frames if c.get('match')}=={'cold','forced','empty-slot','sparse'}
 for c in frames:
  assert len(bytes.fromhex(c['input']))==3*c['width']*c['height'] and sha(raw[c['offset']:c['offset']+c['bytes']])==c['sha256']
  for row in c['rows']:assert sha(raw[row['offset']:row['offset']+row['bytes']])==row['sha256'] and row['error_bytes']==12*(c['width']+2)
 for i,c in enumerate(queries):assert struct.unpack_from('<H',near,i*2)[0]==c['index']
 sdk=pefile.PE(str(ROOT/'extracted/support/ltkrn15u.dll'))
 for c,offset in zip(ref['constructors'],(0x6f958,0x6f960,0x6f970,0x6f990,0x6f9d0,0x6fa50,0x6fb50,0x6fd50)):
  p=next(p for p in palettes if p['name']=='fixed'+str(c['bits']));body=bytes.fromhex(p['colors']);assert body==sdk.get_data(offset,len(body)) and pin(body)=={k:c[k] for k in ('bytes','sha256')}
 assert bytes.fromhex(next(p for p in palettes if p['name']=='web')['colors'])==sdk.get_data(0x6f558,1024)
 windows=read(HERE/'windows-results.json');audit=read(HERE/'instruction-audits.json');assert len(windows)==10 and len(audit['prior_PE_files_unchanged'])==10 and len(audit['new_artifacts'])==2;PEs=0
 for row in windows:
  assert not row['wait'] and not row['Windows_execution'];work=HERE/'windows'/(row['kind']+'-'+row['arch']);built=read(work/'build-result.json');assert all(not c['returncode'] for c in built['commands'])
  for n,h in built['sources'].items():
   source=ROOT/n if (ROOT/n).is_file() else ROOT/'driver_reimplementation/native'/n;assert sha(source.read_bytes())==h,n
  for n,r in row['artifacts'].items():check(work/n,r);PEs+=1
 assert PEs==12 and next(r for r in audit['new_artifacts'] if r['arch']=='x86')['SSE_operands']==0 and next(r for r in audit['new_artifacts'] if r['arch']=='x64')['unwind_records']==8
 cpu=read(HERE/'windows-CPU-results.json');assert len(cpu['builds'])==2 and not cpu['original_SDK_ABI'] and not cpu['Windows_execution']
 for c in cpu['builds']:
  assert (c['calls'],c['frames'],c['rows'],c['in_place_rows'],c['nearest_cases'])==(4063,120,1191,120,2500) and c['nonvolatile_integer_and_XMM_registers_preserved'] and c['stack_cleanup_checked'] and c['x64_integer_seeds_full_width']
  assert c['x64_high_address_buffers']==(c['arch']=='x64') and (HERE/('windows-'+c['arch']+'-vectors.bin')).read_bytes()==raw and (HERE/('windows-'+c['arch']+'-nearest.bin')).read_bytes()==near;check(HERE/'windows'/('indexed-'+c['arch'])/'m1136_indexed_partial.dll',c)
 pi_dir=HERE/'pi-native';receipt=read(pi_dir/'ssh-result.json');assert receipt['ssh_wait']==0 and not receipt['ssh.stderr']['bytes']
 for n in ('stdout','stderr'):check(pi_dir/('ssh.'+n),receipt['ssh.'+n])
 pi=read(pi_dir/'result.json');wire=read(pi_dir/'ssh.stdout');pins=read(pi_dir/'source-pins.json');assert pi['source_pins']==wire['source_pins']==pins
 for n,h in pins.items():assert sha((ROOT/n).read_bytes())==sha((pi_dir/'sources'/n).read_bytes())==h,n
 assert pi['uid']==1000 and not pi['root_invocations'] and len(pi['commands'])==5 and len(pi['artifacts'])==3 and pi['shared_library_loaded'] and all(not c['wait'] and not c['stderr']['bytes'] for c in pi['commands'])
 assert (pi['frames'],pi['rows'],pi['nearest_cases'],pi['unit_groups'],pi['unit_builds'])==(120,1191,2500,22,2)
 assert (pi_dir/'indexed-vectors.output').read_bytes()==base64.b64decode(wire['vectors'],validate=True)==raw and (pi_dir/'nearest-vectors.output').read_bytes()==base64.b64decode(wire['nearest_vectors'],validate=True)==near
 for n in ('USB_opened','GDI_accessed','services_modified','documents_accessed','Windows_execution','VM_mutations','driver_complete'):assert pi[n] is False
 elves={}
 for n,item in pi['artifacts'].items():
  p=pi_dir/'binaries'/n;check(p,item);body=p.read_bytes();assert body==base64.b64decode(wire['artifacts'][n]['data'],validate=True) and body[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',body,18)[0]==40
  r=subprocess.run(['/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-readelf','-d',str(p)],capture_output=True,timeout=20);assert not r.returncode and not r.stderr;needed=[l.split('[')[1].split(']')[0] for l in r.stdout.decode().splitlines() if '(NEEDED)' in l];assert set(needed)<={'libc.so.6','libgcc_s.so.1'};elves[n]=dict(**item,needed=needed)
 initial=read(HERE/'pi-initial-test-indentation/ssh-result.json');assert initial['ssh_wait']==1 and b'misleading-indentation' in (HERE/'pi-initial-test-indentation/ssh.stderr').read_bytes()
 d=read(HERE/'source-rebuild-result.json');check(ROOT/d['path'],d['archive']);assert (d['files'],d['isolated_tests'])==(91,48) and b'Ran 48 tests' in (HERE/'source-tests.stderr').read_bytes() and b'\nOK\n' in (HERE/'source-tests.stderr').read_bytes()
 with zipfile.ZipFile(ROOT/d['path']) as z:
  assert len(z.namelist())==91 and not any(n.lower().endswith(('.dll','.exe','.ds','.sys','.lib','.so','.dylib','.iso')) for n in z.namelist())
  for n,item in json.loads(z.read('SOURCE-PINS.json')).items():
   body=z.read(n);assert pin(body)==item and body==(HERE/'source-only-rebuild'/n).read_bytes()
   if n not in ('COPYING','BUILD.md','README.md'):assert body==(ROOT/n).read_bytes(),n
  assert z.read('BUILD.md')==(HERE/'BUILD.md').read_bytes()
 count=0
 for row in d['builds']:
  assert not row['wait'] and row['source_pins_match'] and row['PE_byte_identical']
  for n,item in row['artifacts'].items():check(HERE/'source-rebuild-builds'/(row['kind']+'-'+row['arch'])/n,item);count+=1
 assert count==12
 report=(HERE/'REPORT.md').read_text();assert d['archive']['sha256'] in report and '未完成' in report and '自适应' in report
 current={n:sha((ROOT/n).read_bytes()) for n in sorted(set(prev)|set(base['new_sources']))};assert len(current)==544;(HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
 evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and p.name not in ('evidence-pins.json','final-check.json')};(HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
 result=dict(result='PASS-indexed-mode1-quantizer-with-owned-match-table-NOT-adaptive-palette-producer-resize-transfer-UI-SDK-Windows-or-driver-acceptance',previous_inputs=538,modified_inputs=changed,new_sources=base['new_sources'],current_inputs=544,evidence_pins=len(evidence),isolated_methods=48,source_archive=d['archive'],source_PE_rebuilds=12,prior_PE_files_unchanged=10,private_helper_exports=7,original_SDK_ABI=False,nearest_cases=2500,frames=120,rows=1191,all_three_error_arrays_matched=True,reference_bytes=279913,reference_sha256=ref['sha256'],nearest_sha256=ref['matcher_sha256'],optional_match_table_modes=4,unit_groups=22,PNG_images_decoded=12,Pi_commands=5,Pi_ssh_wait=0,Pi_ELFs=elves,Pi_vectors_retrieved_match=True,own_CPU_calls_per_arch=4063,own_CPU_in_place_rows_per_arch=120,x64_high_address_and_full_register_values_checked=True,x86_SSE_operands=0,x64_unwind_records=8,adaptive_palette_generator_complete=False,capture_resize_transfer_wiring=False,TWPT_PALETTE_supported=False,real_preview_UI_connected=False,full_SDK_ColorRes_executed=False,Windows_executions_this_stage=0,physical_scans_this_stage=0,USB_operations_this_stage=0,GDI_operations_this_stage=0,service_changes_this_stage=0,VM_mutations_this_stage=0,driver_complete=False)
 (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('modified_inputs','Pi_ELFs')},indent=2))
if __name__=='__main__':main()
