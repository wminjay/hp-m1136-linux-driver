"""Verify bounded public palette-cache work without closing the driver goal."""
from pathlib import Path
import base64,hashlib,json,re,struct,subprocess,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def sha(raw):return hashlib.sha256(raw).hexdigest()
def pin(raw):return dict(bytes=len(raw),sha256=sha(raw))
def check(path,item):assert pin(path.read_bytes())=={k:item[k] for k in ('bytes','sha256')},str(path)
def main():
 prev=read(HERE/'previous-source-pins.json');base=read(HERE/'baseline.json');assert len(prev)==531 and len(base['new_sources'])==2
 changed=[]
 for n,h in prev.items():
  if sha((ROOT/n).read_bytes())!=h:
   assert n in base['planned_changes'] and sha((HERE/'before'/n).read_bytes())==h,n;changed.append(n)
 assert set(changed)==set(base['planned_changes']) and len(changed)==5
 for r in read(HERE/'original-sources.json'):check(ROOT/r['path'],r)
 ref=read(HERE/'original-reference-results.json');check(HERE/'original-vectors.bin',ref);raw=(HERE/'original-vectors.bin').read_bytes();cases=read(HERE/'cases.json');assert len(cases)==ref['cases']==ref['original_calls']==659 and len(raw)==5176*659==3410984
 assert ref['state_checks_and_side_effects_executed'] and ref['Index_preservation_executed'] and ref['foreign_owner_executed'] and ref['unsupported_messages_CC0_executed'] and not ref['SDK_InitializePalette_executed'] and not ref['GDI_executed']
 assert ref['substitutions']['preview-IsAllocated-fixture']==483 and ref['substitutions']['preview-GetBitsPerPixel-fixture']==231 and ref['substitutions']['preview-GetColors-complete-snapshot-fixture']==77
 for i,c in enumerate(cases):
  record=raw[i*5176:(i+1)*5176];code=struct.unpack_from('<I',record)[0];body=record[4:];state,selector,allocated,bits,msg,foreign,seed,zero=c
  assert body[:16]==body[1044:1060]==b'\xa5'*16
  if foreign:assert code==1+(29<<16)
  elif msg!=1:assert code==1
  elif state in (4,5,6):assert code==0
  else:assert code==1+(11<<16) and body[16:1044]==b'\xa5'*1028
  if not foreign and msg==1 and state in (4,5,6):
   slot=3 if allocated==1 and bits==8 else 0 if selector==1002 else 1 if selector==1004 else 2
   assert body[16:1044]==body[1060+slot*1028:1060+(slot+1)*1028]
 audit=read(HERE/'instruction-audits.json');assert len(audit['prior_PE_files_unchanged'])==6 and audit['existing_packed_ABI_unchanged'] and audit['tw_page_backend_request_unchanged'] and audit['new_palette8_bytes']==1028
 windows=read(HERE/'windows-results.json');assert len(windows)==8;PEs=0
 for row in windows:
  assert not row['wait'] and not row['Windows_execution'];work=HERE/'windows'/(row['kind']+'-'+row['arch']);built=read(work/'build-result.json');assert all(not c['returncode'] for c in built['commands'])
  for n,h in built['sources'].items():
   source=ROOT/n if (ROOT/n).is_file() else ROOT/'driver_reimplementation/native'/n;assert sha(source.read_bytes())==h,n
  for n,item in row['artifacts'].items():check(work/n,item);PEs+=1
 assert PEs==10 and all(not a['SSE_operands'] for a in audit['artifacts'] if a['arch']=='x86')
 assert next(a for a in audit['artifacts'] if a['kind']=='capture' and a['arch']=='x64')['unwind_records']==79
 pi_dir=HERE/'pi-native';receipt=read(pi_dir/'ssh-result.json');assert receipt['ssh_wait']==0 and not receipt['ssh.stderr']['bytes']
 for n in ('stdout','stderr'):check(pi_dir/('ssh.'+n),receipt['ssh.'+n])
 pi=read(pi_dir/'result.json');wire=read(pi_dir/'ssh.stdout');pins=read(pi_dir/'source-pins.json');assert pi['source_pins']==wire['source_pins']==pins
 for n,h in pins.items():assert sha((ROOT/n).read_bytes())==sha((pi_dir/'sources'/n).read_bytes())==h,n
 assert pi['uid']==1000 and not pi['root_invocations'] and len(pi['commands'])==260 and len(pi['artifacts'])==4 and pi['shared_library_loaded']
 assert all(not c['wait'] and not c['stderr']['bytes'] for c in pi['commands'])
 assert (pi['bound_cases'],pi['palette8_cases'],pi['palette8_builds'],pi['reference_cases'])==(240,15,2,659)
 assert (pi_dir/'palette8-vectors.output').read_bytes()==base64.b64decode(wire['vectors'],validate=True)==raw and pi['vector_sha256']==ref['sha256']
 for n in ('USB_opened','services_modified','documents_accessed','Windows_execution','VM_mutations','SDK_InitializePalette_executed','driver_complete'):assert pi[n] is False
 elves={}
 for n,item in pi['artifacts'].items():
  p=pi_dir/'binaries'/n;check(p,item);body=p.read_bytes();assert body==base64.b64decode(wire['artifacts'][n]['data'],validate=True) and body[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',body,18)[0]==40
  r=subprocess.run(['/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-readelf','-d',str(p)],capture_output=True,timeout=20);assert not r.returncode and not r.stderr
  needed=[line.split('[')[1].split(']')[0] for line in r.stdout.decode().splitlines() if '(NEEDED)' in line];assert set(needed)<={'libc.so.6','libgcc_s.so.1'};elves[n]=dict(**item,needed=needed)
 failed=HERE/'pi-initial-gcc-warning';initial=read(failed/'ssh-result.json');assert initial['ssh_wait']==1 and initial['ssh.stderr']['bytes'] and not initial['ssh.stdout']['bytes'];check(failed/'ssh.stderr',initial['ssh.stderr']);assert b'misleading-indentation' in (failed/'ssh.stderr').read_bytes()
 d=read(HERE/'source-rebuild-result.json');check(ROOT/d['path'],d['archive']);assert (d['files'],d['isolated_tests'])==(80,43)
 assert b'Ran 43 tests' in (HERE/'source-tests.stderr').read_bytes() and b'\nOK\n' in (HERE/'source-tests.stderr').read_bytes()
 with zipfile.ZipFile(ROOT/d['path']) as z:
  assert len(z.namelist())==80 and not any(n.lower().endswith(('.dll','.exe','.ds','.sys','.lib','.so','.dylib','.iso')) for n in z.namelist())
  for n,item in json.loads(z.read('SOURCE-PINS.json')).items():
   body=z.read(n);assert pin(body)==item and body==(HERE/'source-only-rebuild'/n).read_bytes()
   if n not in ('COPYING','BUILD.md','README.md'):assert body==(ROOT/n).read_bytes(),n
  assert z.read('BUILD.md')==(HERE/'BUILD.md').read_bytes()
 count=0
 for r in d['builds']:
  assert not r['wait'] and r['source_pins_match'] and r['PE_byte_identical']
  for n,item in r['artifacts'].items():check(HERE/'source-rebuild-builds'/(r['kind']+'-'+r['arch'])/n,item);count+=1
 assert count==10
 report=(HERE/'REPORT.md').read_text();assert d['archive']['sha256'] in report and '未完成' in report and 'InitializePalette' in report and 'GDI' in report
 current={n:sha((ROOT/n).read_bytes()) for n in sorted(set(prev)|set(base['new_sources']))};assert len(current)==533
 (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
 evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and p.name not in ('evidence-pins.json','final-check.json')}
 (HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
 result=dict(result='PASS-palette8-cached-GET-and-source-owned-preview-metadata-NOT-InitializePalette-GDI-full-UI-palette-Windows-or-driver-acceptance',previous_inputs=531,modified_inputs=changed,new_sources=base['new_sources'],current_inputs=533,evidence_pins=len(evidence),isolated_methods=43,source_archive=d['archive'],source_PE_rebuilds=10,prior_PE_files_unchanged=6,new_TW_PALETTE8_bytes=1028,new_TW_ELEMENT8_bytes=4,existing_public_ABI_unchanged=True,private_scan_request_bytes=48,metadata_cases=15,acquired_DS_Entry_reference_cases=659,reference_vector_bytes=3410984,reference_vector_sha256=ref['sha256'],MFC_diagnostics_and_preview_metadata_fixtures=True,Pi_commands=260,Pi_ssh_wait=0,Pi_ELFs=elves,Pi_reference_vectors_retrieved_match=True,Pi_bound_cases=240,x86_unbound_capture_client_SSE_operands=0,x64_capture_unwind_records=79,SDK_InitializePalette_connected=False,GDI_connected=False,real_preview_UI_connected=False,TWPT_PALETTE_supported=False,full_DAT_PALETTE8_accepted=False,Windows_executions_this_stage=0,physical_scans_this_stage=0,USB_operations_this_stage=0,service_changes_this_stage=0,VM_mutations_this_stage=0,driver_complete=False)
 (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('Pi_ELFs','modified_inputs')},indent=2))
if __name__=='__main__':main()
