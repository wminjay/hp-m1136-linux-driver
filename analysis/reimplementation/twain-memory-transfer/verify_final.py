"""Check current MEMORY sources, original instruction evidence and delivery."""
from pathlib import Path
import base64,hashlib,json,struct,subprocess,zipfile
import pefile
from capture_wire import verify
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def sha(raw):return hashlib.sha256(raw).hexdigest()
def pin(raw):return dict(bytes=len(raw),sha256=sha(raw))
def check(path,item):assert pin(path.read_bytes())=={k:item[k] for k in ('bytes','sha256')},str(path)
def main():
 previous=read(HERE/'previous-source-pins.json');base=read(HERE/'baseline.json');assert len(previous)==559 and len(base['new_sources'])==2;changed=[]
 for n,h in previous.items():
  if sha((ROOT/n).read_bytes())!=h:assert n in base['planned_changes'] and sha((HERE/'before'/n).read_bytes())==h,n;changed.append(n)
 assert len(changed)==11 and set(changed)==set(base['planned_changes'])
 old=HERE.parent/'twain-indexed-capture';old_evidence=read(old/'evidence-pins.json')
 for n,item in old_evidence.items():check(old/n,item)
 original=read(HERE/'original-reference-results.json');vectors=(HERE/'original-memory-vectors.bin').read_bytes();check(HERE/'original-memory-vectors.bin',original);assert (original['streams'],original['calls'],original['bytes'])==(192,215,4622759)
 assert original['actual_RGB_swap_and_row_selection_executed'] and original['whole_wrapper_SDK_Cplusplus_OS_not_executed'] and original['public_state7_modeled_from_wrapper'] and not original['Windows_execution'] and not original['physical_scan']
 audit=read(HERE/'instruction-audit.json');source=(ROOT/audit['source']).read_bytes();assert sha(source)==audit['sha256'];image=pefile.PE(data=source).get_memory_mapped_image()
 for item in audit['ranges']:lo=int(item['start'],16)-0x10000000;hi=int(item['end'],16)-0x10000000;assert sha(image[lo:hi])==item['sha256']
 offset=calls=0;cases=read(HERE/'memory-cases.json');assert len(cases)==192
 for case in cases:
  for item in case['calls']:
   assert item['offset']==offset;raw=vectors[offset:offset+item['bytes']];check_bytes=pin(raw);assert check_bytes=={k:item[k] for k in ('bytes','sha256')};assert len(raw)==case['capacity']+86;rc=struct.unpack_from('<I',raw)[0];assert rc in (0,3,6);assert struct.unpack_from('<II',raw,30)==(case['flags'],case['capacity']);locks,unlocks,progress,state=struct.unpack_from('<4I',raw,38);assert state==7 and locks==unlocks==int(bool(case['flags']&16));offset+=len(raw);calls+=1
 assert offset==len(vectors) and calls==215
 host=read(HERE/'capture-host/result.json');assert (host['configs'],host['commands'],host['frames'],host['independent_images_decoded'],host['bytes'])==(51,204,408,204,3235060)
 capture_cases=read(old/'capture-cases.json');reference=(old/'original-capture-vectors.bin').read_bytes()
 for n,h in host['source_pins'].items():assert sha((ROOT/n).read_bytes())==sha((HERE/'capture-host/sources'/n).read_bytes())==h,n
 for row in host['rows']:
  assert not row['wait'];path=HERE/'capture-host'/(row['name']+'.stdout');check(path,row);assert not (path.with_suffix('.stderr')).read_bytes();i,xfer=map(int,row['name'].removeprefix('handle-').split('-')[1:]);checked=verify(path.read_bytes(),capture_cases[i],xfer,reference);assert all(checked[k]==row[k] for k in checked)
 windows=read(HERE/'windows-results.json');pe_audit=read(HERE/'instruction-audits.json');assert len(windows)==14 and len(pe_audit['changed'])==4 and len(pe_audit['unchanged'])==12;PEs=0
 for row in windows:
  assert not row['wait'] and not row['Windows_execution'];label=row['kind']+'-'+row['arch'];work=HERE/'windows'/label;built=read(work/'build-result.json');assert all(not c['returncode'] for c in built['commands'])
  for n,h in built['sources'].items():p=ROOT/n if (ROOT/n).is_file() else ROOT/'driver_reimplementation/native'/n;assert sha(p.read_bytes())==h,n
  for n,item in row['artifacts'].items():check(work/n,item);assert ((work/n).read_bytes()==(old/'windows'/label/n).read_bytes())==(not n.endswith('.ds'));PEs+=1
 assert PEs==16 and all(not r['SSE_operands'] for r in pe_audit['artifacts'] if r['arch']=='x86')
 pi_dir=HERE/'pi-native';receipt=read(pi_dir/'ssh-result.json');assert receipt['ssh_wait']==0 and not receipt['ssh.stderr']['bytes']
 for name in ('stdout','stderr'):check(pi_dir/('ssh.'+name),receipt['ssh.'+name])
 pi=read(pi_dir/'result.json');wire=read(pi_dir/'ssh.stdout');pins=read(pi_dir/'source-pins.json');assert pi['source_pins']==wire['source_pins']==pins
 for n,h in pins.items():assert sha((ROOT/n).read_bytes())==sha((pi_dir/'sources'/n).read_bytes())==h,n
 assert pi['uid']==1000 and not pi['root_invocations'] and len(pi['commands'])==474 and len(pi['artifacts'])==4 and pi['shared_library_loaded'] and all(not c['wait'] and not c['stderr']['bytes'] for c in pi['commands'])
 assert (pi['bound_cases'],pi['indexed_configs'],pi['indexed_transfer_commands'],pi['indexed_frames'],pi['unit_groups'],pi['unit_builds'],pi['memory_streams'],pi['memory_calls'],pi['independent_images_decoded_after_retrieval'])==(450,51,204,408,18,2,192,215,204)
 for name in ('USB_opened','services_modified','documents_accessed','Windows_execution','VM_mutations','Windows_GDI_executed','driver_complete'):assert pi[name] is False
 assert (pi_dir/'memory-vectors.output').read_bytes()==base64.b64decode(wire['memory_vectors'],validate=True)==vectors;assert set(pi['captures'])==set(wire['captures'])=={r['name'] for r in host['rows']}
 for name,item in pi['captures'].items():
  path=pi_dir/'captures'/(name+'.bin');check(path,item);assert path.read_bytes()==base64.b64decode(wire['captures'][name]['data'],validate=True)==(HERE/'capture-host'/(name+'.stdout')).read_bytes();command=next(c for c in pi['commands'] if c['label']=='execute-bound-'+name);assert command['stdout']=={k:item[k] for k in ('bytes','sha256')}
 elves={}
 for name,item in pi['artifacts'].items():
  p=pi_dir/'binaries'/name;check(p,item);raw=p.read_bytes();assert raw==base64.b64decode(wire['artifacts'][name]['data'],validate=True) and raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40
  r=subprocess.run(['/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-readelf','-d',str(p)],capture_output=True,timeout=20);assert not r.returncode and not r.stderr;needed=[line.split('[')[1].split(']')[0] for line in r.stdout.decode().splitlines() if '(NEEDED)' in line];assert set(needed)<={'libc.so.6','libgcc_s.so.1'};elves[name]=dict(**item,needed=needed)
 delivery=read(HERE/'source-rebuild-result.json');check(ROOT/delivery['path'],delivery['archive']);assert (delivery['files'],delivery['isolated_tests'])==(108,60);assert b'Ran 60 tests' in (HERE/'source-tests.stderr').read_bytes() and b'\nOK\n' in (HERE/'source-tests.stderr').read_bytes();correction=read(HERE/'decode-count-correction.json');assert correction['compiled_and_tested_inputs_unchanged'] and set(correction['changed_files'])=={'BUILD.md'} and correction['final_archive']==delivery['archive']
 with zipfile.ZipFile(ROOT/delivery['path']) as z:
  assert len(z.namelist())==108 and not any(n.lower().endswith(('.dll','.exe','.ds','.sys','.lib','.so','.dylib','.iso')) for n in z.namelist())
  for n,item in json.loads(z.read('SOURCE-PINS.json')).items():
   body=z.read(n);assert pin(body)==item and body==(HERE/'source-only-rebuild'/n).read_bytes()
   if n not in ('COPYING','BUILD.md','README.md'):assert body==(ROOT/n).read_bytes(),n
  assert z.read('BUILD.md')==(HERE/'BUILD.md').read_bytes()
  with zipfile.ZipFile(HERE/'initial-source-archive-decode-count.zip') as initial:
   assert set(initial.namelist())==set(z.namelist())
   for n in z.namelist():assert initial.read(n)==z.read(n) or n in ('BUILD.md','SOURCE-PINS.json'),n
 count=0
 for row in delivery['builds']:
  assert not row['wait'] and row['source_pins_match'] and row['PE_byte_identical']
  for n,item in row['artifacts'].items():check(HERE/'source-rebuild-builds'/(row['kind']+'-'+row['arch'])/n,item);count+=1
 assert count==16
 for n in ('original-run.stderr','capture-run.stderr','windows-run.stderr','delivery-run.stderr','Pi-run.stderr'):assert not (HERE/n).read_bytes(),n
 vm=read(HERE/'windows-vm-status.json');assert vm['wait']==0 and vm['stdout']=='paused\n' and vm['read_only'] and not vm['VM_mutations']
 report=(HERE/'REPORT.md').read_text();assert delivery['archive']['sha256'] in report and '未完成' in report and '192' in report and '450' in report
 current={n:sha((ROOT/n).read_bytes()) for n in sorted(set(previous)|set(base['new_sources']))};assert len(current)==561;(HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
 evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and p.name not in ('evidence-pins.json','final-check.json')};(HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
 result=dict(result='PASS-MEMORY-row-alignment-caller-padding-HGLOBAL-and-serialized-progress-cancel-NOT-full-UI-SDK-Windows-scan-or-driver-acceptance',previous_inputs=559,modified_inputs=changed,new_sources=base['new_sources'],current_inputs=561,previous_evidence_unchanged=len(old_evidence),evidence_pins=len(evidence),original_memory_streams=192,original_memory_calls=215,original_memory_bytes=len(vectors),original_memory_sha256=sha(vectors),unit_groups=18,independent_memory_images=56,bound_synthetic_API_cases_per_build=450,host_transfer_commands=204,host_capture_frames=408,host_transfer_wire_bytes=3235060,host_independent_transfer_images=204,source_archive=delivery['archive'],isolated_methods=60,source_PE_rebuilds=16,changed_DS_files=4,prior_PE_files_unchanged=12,Pi_commands=474,Pi_ssh_wait=0,Pi_ELFs=elves,Pi_original_memory_vectors_match=True,Pi_full_transfer_streams_retrieved=204,Pi_independent_transfer_images=204,original_wrapper_and_SDK_Cplusplus_executed=False,real_preview_UI_connected=False,Windows_executions_this_stage=0,physical_scans_this_stage=0,USB_operations_this_stage=0,GDI_operations_this_stage=0,service_changes_this_stage=0,VM_mutations_this_stage=0,driver_complete=False)
 (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('modified_inputs','Pi_ELFs')},indent=2))
if __name__=='__main__':main()
