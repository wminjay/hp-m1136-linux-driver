"""Verify this constructor increment without accepting the complete driver."""
from pathlib import Path
import base64,hashlib,json,struct,subprocess,zipfile
import pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(b):return dict(bytes=len(b),sha256=sha(b))
def check(p,r):assert pin(p.read_bytes())=={k:r[k] for k in ('bytes','sha256')},str(p)
def main():
 prev=read(HERE/'previous-source-pins.json');base=read(HERE/'baseline.json');assert len(prev)==544 and len(base['new_sources'])==6;changed=[]
 for n,h in prev.items():
  if sha((ROOT/n).read_bytes())!=h:assert n in base['planned_changes'] and sha((HERE/'before'/n).read_bytes())==h,n;changed.append(n)
 assert len(changed)==3 and set(changed)==set(base['planned_changes'])
 for r in read(HERE/'original-sources.json'):check(ROOT/r['path'],r)
 ref=read(HERE/'original-reference-results.json');raw=(HERE/'original-adaptive-vectors.bin').read_bytes();assert pin(raw)=={k:ref[k] for k in ('bytes','sha256')} and len(raw)==14796096
 assert ref['original_color_count_histogram_boxes_sort_mapping_executed'] and ref['source_rows_and_allocator_TLS_GDI_fixtures'] and ref['whole_SDK_ColorRes_not_executed'] and not ref['Windows_execution'] and not ref['physical_scan']
 cases=read(HERE/'cases.json');profiles=read(HERE/'profiles.json');assert len(cases)==ref['cases']==112 and len(profiles)==ref['profiles']==12 and ref['branch_counts']=={'(0, 0)':31,'(0, 1)':32,'(1, 1)':49}
 data={p['name']:p for p in profiles};counts={}
 for p in profiles:assert len(bytes.fromhex(p['input']))==p['stride']*p['height'] and p['stride']>=3*p['width']
 for i,c in enumerate(cases):
  assert c['profile'] in data and c['offset']==i*132108 and c['bytes']==132108;body=raw[c['offset']:c['offset']+c['bytes']];assert sha(body)==c['sha256'];assert struct.unpack_from('<I',body)[0]==c['count'] and struct.unpack_from('<II',body,1028)==(c['has_match'],c['dither_required']) and 1<=c['count']<=c['maximum']<=256
  key=str((c['has_match'],c['dither_required']));counts[key]=counts.get(key,0)+1
  if c['has_match']:assert max(struct.unpack_from('<32768I',body,1036))<=256 and c['reserved']<2
  else:assert body[1036:]==bytes(131072)
 assert counts==ref['branch_counts']
 windows=read(HERE/'windows-results.json');audit=read(HERE/'instruction-audits.json');assert len(windows)==12 and len(audit['prior_PE_files_unchanged'])==12 and len(audit['new_artifacts'])==2;PEs=0
 for row in windows:
  assert not row['wait'] and not row['Windows_execution'];work=HERE/'windows'/(row['kind']+'-'+row['arch']);built=read(work/'build-result.json');assert all(not c['returncode'] for c in built['commands'])
  for n,h in built['sources'].items():
   source=ROOT/n if (ROOT/n).is_file() else ROOT/'driver_reimplementation/native'/n;assert sha(source.read_bytes())==h,n
  for n,r in row['artifacts'].items():check(work/n,r);PEs+=1
 assert PEs==14 and next(r for r in audit['new_artifacts'] if r['arch']=='x86')['SSE_operands']==0 and next(r for r in audit['new_artifacts'] if r['arch']=='x64')['unwind_records']==3
 provenance=read(HERE/'CPU-adapter-provenance.json');source=ROOT/provenance['source'];assert sha(source.read_bytes())==provenance['sha256'];replacement=provenance['replacement'];assert (HERE/'cpu_adaptive.py').read_text()==source.read_text().replace(replacement['from'],replacement['to']);assert read(HERE/'initial-CPU-run.json')['process_wait']==1
 cpu=read(HERE/'windows-CPU-results.json');assert len(cpu['builds'])==2 and not cpu['original_SDK_ABI'] and not cpu['Windows_execution'] and not (HERE/'CPU-run.stderr').read_bytes()
 for c in cpu['builds']:
  assert (c['calls'],c['cases'])==(113,112) and c['nonvolatile_integer_and_XMM_registers_preserved'] and c['stack_cleanup_checked'] and c['x64_integer_seeds_full_width'] and c['source_and_system_immutable'] and c['output_guards_intact']
  assert c['x64_high_address_buffers']==(c['arch']=='x64') and (HERE/('windows-'+c['arch']+'-vectors.bin')).read_bytes()==raw;check(HERE/'windows'/('adaptive-'+c['arch'])/'m1136_adaptive_partial.dll',c)
 pi_dir=HERE/'pi-native';receipt=read(pi_dir/'ssh-result.json');assert receipt['ssh_wait']==0 and not receipt['ssh.stderr']['bytes']
 for n in ('stdout','stderr'):check(pi_dir/('ssh.'+n),receipt['ssh.'+n])
 pi=read(pi_dir/'result.json');wire=read(pi_dir/'ssh.stdout');pins=read(pi_dir/'source-pins.json');assert pi['source_pins']==wire['source_pins']==pins
 for n,h in pins.items():assert sha((ROOT/n).read_bytes())==sha((pi_dir/'sources'/n).read_bytes())==h,n
 assert pi['uid']==1000 and not pi['root_invocations'] and len(pi['commands'])==5 and len(pi['artifacts'])==3 and pi['shared_library_loaded'] and all(not c['wait'] and not c['stderr']['bytes'] for c in pi['commands'])
 assert (pi['cases'],pi['profiles'],pi['unit_groups'],pi['unit_builds'],pi['workspace_bytes'])==(112,12,18,2,2099204) and (pi_dir/'adaptive-vectors.output').read_bytes()==base64.b64decode(wire['vectors'],validate=True)==raw
 for n in ('USB_opened','GDI_accessed','services_modified','documents_accessed','Windows_execution','VM_mutations','driver_complete'):assert pi[n] is False
 elves={}
 for n,item in pi['artifacts'].items():
  p=pi_dir/'binaries'/n;check(p,item);body=p.read_bytes();assert body==base64.b64decode(wire['artifacts'][n]['data'],validate=True) and body[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',body,18)[0]==40
  r=subprocess.run(['/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-readelf','-d',str(p)],capture_output=True,timeout=20);assert not r.returncode and not r.stderr;needed=[l.split('[')[1].split(']')[0] for l in r.stdout.decode().splitlines() if '(NEEDED)' in l];assert set(needed)<={'libc.so.6','libgcc_s.so.1'};elves[n]=dict(**item,needed=needed)
 d=read(HERE/'source-rebuild-result.json');check(ROOT/d['path'],d['archive']);assert (d['files'],d['isolated_tests'])==(97,51) and b'Ran 51 tests' in (HERE/'source-tests.stderr').read_bytes() and b'\nOK\n' in (HERE/'source-tests.stderr').read_bytes()
 with zipfile.ZipFile(ROOT/d['path']) as z:
  assert len(z.namelist())==97 and not any(n.lower().endswith(('.dll','.exe','.ds','.sys','.lib','.so','.dylib','.iso')) for n in z.namelist())
  for n,item in json.loads(z.read('SOURCE-PINS.json')).items():
   body=z.read(n);assert pin(body)==item and body==(HERE/'source-only-rebuild'/n).read_bytes()
   if n not in ('COPYING','BUILD.md','README.md'):assert body==(ROOT/n).read_bytes(),n
  assert z.read('BUILD.md')==(HERE/'BUILD.md').read_bytes()
 count=0
 for row in d['builds']:
  assert not row['wait'] and row['source_pins_match'] and row['PE_byte_identical']
  for n,item in row['artifacts'].items():check(HERE/'source-rebuild-builds'/(row['kind']+'-'+row['arch'])/n,item);count+=1
 assert count==14
 report=(HERE/'REPORT.md').read_text();assert d['archive']['sha256'] in report and '未完成' in report and '自适应' in report
 current={n:sha((ROOT/n).read_bytes()) for n in sorted(set(prev)|set(base['new_sources']))};assert len(current)==550;(HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
 evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and p.name not in ('evidence-pins.json','final-check.json')};(HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
 result=dict(result='PASS-exact-adaptive-identity-palette-constructor-NOT-indexed-capture-resize-edit-transfer-UI-SDK-Windows-or-driver-acceptance',previous_inputs=544,modified_inputs=changed,new_sources=base['new_sources'],current_inputs=550,evidence_pins=len(evidence),isolated_methods=51,source_archive=d['archive'],source_PE_rebuilds=14,prior_PE_files_unchanged=12,private_helper_exports=2,original_SDK_ABI=False,original_cases=112,profiles=12,reference_bytes=len(raw),reference_sha256=ref['sha256'],branch_counts=counts,unit_groups=18,PNG_images_decoded=10,Pi_commands=5,Pi_ssh_wait=0,Pi_ELFs=elves,Pi_vectors_retrieved_match=True,own_CPU_calls_per_arch=113,x64_high_address_and_full_register_values_checked=True,x86_SSE_operands=0,x64_unwind_records=3,adaptive_palette_constructor_implemented=True,capture_resize_edit_transfer_wiring=False,TWPT_PALETTE_supported=False,real_preview_UI_connected=False,full_SDK_ColorRes_executed=False,Windows_executions_this_stage=0,physical_scans_this_stage=0,USB_operations_this_stage=0,GDI_operations_this_stage=0,service_changes_this_stage=0,VM_mutations_this_stage=0,driver_complete=False)
 (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('modified_inputs','Pi_ELFs')},indent=2))
if __name__=='__main__':main()
