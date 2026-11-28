"""Verify current normal palette production; do not close full driver scope."""
from pathlib import Path
import base64,hashlib,json,re,struct,subprocess,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(b):return dict(bytes=len(b),sha256=sha(b))
def check(p,r):assert pin(p.read_bytes())=={k:r[k] for k in ('bytes','sha256')},str(p)
def main():
 prev=read(HERE/'previous-source-pins.json');base=read(HERE/'baseline.json');assert len(prev)==533 and len(base['new_sources'])==5;changed=[]
 for n,h in prev.items():
  if sha((ROOT/n).read_bytes())!=h:assert n in base['planned_changes'] and sha((HERE/'before'/n).read_bytes())==h,n;changed.append(n)
 assert len(changed)==13 and set(changed)==set(base['planned_changes'])
 for r in read(HERE/'original-sources.json'):check(ROOT/r['path'],r)
 ref=read(HERE/'original-initializer-results.json');cur=read(HERE/'current-reference-results.json');cases=read(HERE/'original-initializer-cases.json');raw=(HERE/'original-initializer-vectors.bin').read_bytes();check(HERE/'original-initializer-vectors.bin',ref);check(HERE/'current-initializer-vectors.bin',cur)
 assert ref['cases']==cur['cases']==len(cases)==259 and raw==(HERE/'current-initializer-vectors.bin').read_bytes() and len(raw)==1065008
 assert ref['actual_black24_color_count'] and ref['actual_palette_selection_and_system_reservation'] and ref['actual_GetBitmapColors'] and ref['actual_DS_InitializePalette_and_conversion']
 assert ref['GDI_fixture'] and ref['black24_rows_fixture'] and ref['CXX_object_storage_and_pixel_ColorRes_bridge']
 stats=ref['kernel_substitutions'];assert stats['black-bitmap-row-storage-fixture']==25800 and 'validated-one-black-color-count-fixture' not in stats
 assert ref['DS_substitutions']['C++-ColorRes-palette-only-bridge-no-pixel-dither']==ref['DS_substitutions']['C++-GetColors-bridge-acquired-kernel-copy']==777
 for c in cases:
  block=raw[c['offset']:c['offset']+c['bytes']];assert pin(block)=={k:c[k] for k in ('bytes','sha256')};n=c['reserved'] if c['dc'] and c['palette_device'] else 0
  assert [s['flags'] for s in c['steps']]==[64,1,8] and [s['count'] for s in c['steps']]==[256,256,min(256,n+1)]
  for slot in range(3):
   p=block[slot*1028:(slot+1)*1028];assert struct.unpack_from('<HH',p)==(256,0)
   for i in range(256):assert p[4+4*i]==(c['seed']+slot*71+(4+4*i)*19)&255
  assert block[3084:]==bytes((c['seed']+3*71+i*19)&255 for i in range(1028))
 windows=read(HERE/'windows-results.json');audit=read(HERE/'instruction-audits.json');assert len(windows)==8 and len(audit['prior_PE_files_unchanged'])==4 and audit['existing_packed_ABI_unchanged'] and audit['tw_page_backend_request_unchanged'];PEs=0
 for row in windows:
  assert not row['wait'] and not row['Windows_execution'];work=HERE/'windows'/(row['kind']+'-'+row['arch']);built=read(work/'build-result.json');assert all(not c['returncode'] for c in built['commands'])
  for n,h in built['sources'].items():
   source=ROOT/n if (ROOT/n).is_file() else ROOT/'driver_reimplementation/native'/n;assert sha(source.read_bytes())==h,n
  for n,item in row['artifacts'].items():
   check(work/n,item);PEs+=1
   if n.endswith('.ds'):assert item['imports']['GDI32.dll']==['GetDeviceCaps','GetSystemPaletteEntries'] and {'GetDC','ReleaseDC'}<=set(item['imports']['USER32.dll'])
 assert PEs==10 and all(not a['SSE_operands'] for a in audit['artifacts'] if a['arch']=='x86')
 assert next(a for a in audit['artifacts'] if a['kind']=='capture' and a['arch']=='x64')['unwind_records']==81
 pi_dir=HERE/'pi-native';receipt=read(pi_dir/'ssh-result.json');assert receipt['ssh_wait']==0 and not receipt['ssh.stderr']['bytes']
 for n in ('stdout','stderr'):check(pi_dir/('ssh.'+n),receipt['ssh.'+n])
 pi=read(pi_dir/'result.json');wire=read(pi_dir/'ssh.stdout');pins=read(pi_dir/'source-pins.json');assert pi['source_pins']==wire['source_pins']==pins
 for n,h in pins.items():assert sha((ROOT/n).read_bytes())==sha((pi_dir/'sources'/n).read_bytes())==h,n
 assert pi['uid']==1000 and not pi['root_invocations'] and len(pi['commands'])==261 and len(pi['artifacts'])==4 and pi['shared_library_loaded']
 assert all(not c['wait'] and not c['stderr']['bytes'] for c in pi['commands'])
 assert (pi['bound_cases'],pi['initializer_cases'],pi['initializer_builds'],pi['reference_cases'])==(240,15,2,259)
 assert (pi_dir/'palette-init-vectors.output').read_bytes()==base64.b64decode(wire['vectors'],validate=True)==raw and pi['vector_sha256']==ref['sha256']
 for n in ('USB_opened','services_modified','documents_accessed','Windows_execution','VM_mutations','Windows_GDI_executed','driver_complete'):assert pi[n] is False
 elves={}
 for n,item in pi['artifacts'].items():
  p=pi_dir/'binaries'/n;check(p,item);body=p.read_bytes();assert body==base64.b64decode(wire['artifacts'][n]['data'],validate=True) and body[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',body,18)[0]==40
  r=subprocess.run(['/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-readelf','-d',str(p)],capture_output=True,timeout=20);assert not r.returncode and not r.stderr;needed=[line.split('[')[1].split(']')[0] for line in r.stdout.decode().splitlines() if '(NEEDED)' in line];assert set(needed)<={'libc.so.6','libgcc_s.so.1'};elves[n]=dict(**item,needed=needed)
 d=read(HERE/'source-rebuild-result.json');check(ROOT/d['path'],d['archive']);assert (d['files'],d['isolated_tests'])==(85,45)
 assert b'Ran 45 tests' in (HERE/'source-tests.stderr').read_bytes() and b'\nOK\n' in (HERE/'source-tests.stderr').read_bytes()
 with zipfile.ZipFile(ROOT/d['path']) as z:
  assert len(z.namelist())==85 and not any(n.lower().endswith(('.dll','.exe','.ds','.sys','.lib','.so','.dylib','.iso')) for n in z.namelist())
  for n,item in json.loads(z.read('SOURCE-PINS.json')).items():
   body=z.read(n);assert pin(body)==item and body==(HERE/'source-only-rebuild'/n).read_bytes()
   if n not in ('COPYING','BUILD.md','README.md'):assert body==(ROOT/n).read_bytes(),n
  assert z.read('BUILD.md')==(HERE/'BUILD.md').read_bytes()
 count=0
 for row in d['builds']:
  assert not row['wait'] and row['source_pins_match'] and row['PE_byte_identical']
  for n,item in row['artifacts'].items():check(HERE/'source-rebuild-builds'/(row['kind']+'-'+row['arch'])/n,item);count+=1
 assert count==10
 report=(HERE/'REPORT.md').read_text();assert d['archive']['sha256'] in report and '未完成' in report and '259' in report and 'GDI' in report
 before=read(HERE/'pi-native-before-window-init/ssh-result.json');assert not before['ssh_wait']
 current={n:sha((ROOT/n).read_bytes()) for n in sorted(set(prev)|set(base['new_sources']))};assert len(current)==538;(HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
 evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and p.name not in ('evidence-pins.json','final-check.json')};(HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
 result=dict(result='PASS-normal-palette-initialization-and-GDI-reservation-adapter-NOT-full-SDK-preview-UI-Windows-or-driver-acceptance',previous_inputs=533,modified_inputs=changed,new_sources=base['new_sources'],current_inputs=538,evidence_pins=len(evidence),isolated_methods=45,source_archive=d['archive'],source_PE_rebuilds=10,prior_numeric_PE_files_unchanged=4,existing_public_ABI_unchanged=True,private_scan_request_bytes=48,initializer_and_GDI_groups=15,acquired_InitializePalette_cases=259,original_black24_rows=25800,reference_vector_bytes=1065008,reference_vector_sha256=ref['sha256'],object_storage_row_allocator_TLS_GDI_fixtures=True,full_SDK_pixel_ColorRes_executed=False,normal_web_fixed_identity_generation_connected=True,system_reserved_reader_connected_both_frontends=True,EnableDS_state_failure_and_bound_invalid_window_initialize=True,ReleaseDC_failure_quarantine_tested=True,Pi_commands=261,Pi_ssh_wait=0,Pi_ELFs=elves,Pi_reference_vectors_retrieved_match=True,Pi_bound_cases=240,x86_unbound_capture_client_SSE_operands=0,x64_unbound_capture_unwind=[29,81],real_preview_UI_connected=False,TWPT_PALETTE_supported=False,full_DAT_PALETTE8_accepted=False,Windows_executions_this_stage=0,physical_scans_this_stage=0,USB_operations_this_stage=0,service_changes_this_stage=0,VM_mutations_this_stage=0,driver_complete=False)
 (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('modified_inputs','Pi_ELFs')},indent=2))
if __name__=='__main__':main()
