"""Verify current source, original references, final Pi run and source delivery."""
from pathlib import Path
import base64,hashlib,json,re,struct,subprocess,zipfile
import pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def sha(raw):return hashlib.sha256(raw).hexdigest()
def pin(raw):return dict(bytes=len(raw),sha256=sha(raw))
def check(p,item):assert pin(p.read_bytes())=={k:item[k] for k in ('bytes','sha256')},str(p)
def main():
 prev=read(HERE/'previous-source-pins.json');base=read(HERE/'baseline.json');assert len(prev)==521
 modified=[]
 for n,h in prev.items():
  if sha((ROOT/n).read_bytes())!=h:
   assert n in base['planned_changes'] and sha((HERE/'before'/n).read_bytes())==h,n;modified.append(n)
 assert len(modified)==12 and set(modified)==set(base['planned_changes'])
 assert base['new_sources']==['test_capture_high_dpi_vectors.h']
 src=read(HERE/'original-source.json');check(ROOT/src['path'],src)
 ref=read(HERE/'original-reference-results.json');assert ref['cases']==108 and ref['actual_acquired_resize_code'] and not ref['Windows_execution']
 raw=(HERE/'original-capture-rgb.bin').read_bytes();check(HERE/'original-capture-rgb.bin',ref);cases=read(HERE/'capture-cases.json');assert len(cases)==108
 hashes=[];offset=0
 for c in cases:
  block=raw[offset:offset+c['rgb_bytes']];offset+=len(block);assert sha(block)==c['rgb_sha256'];value=14695981039346656037
  for b in block:value=((value^b)*1099511628211)&((1<<64)-1)
  assert f'{value:016x}'==c['rgb_fnv1a64'];hashes.append(value)
 assert offset==len(raw)==165240
 header=(ROOT/'test_capture_high_dpi_vectors.h').read_text();assert [int(v,16) for v in re.findall(r'UINT64_C\(0x([0-9a-f]+)\)',header)]==hashes
 cap=read(HERE/'capability-reference-results.json');assert (cap['sessions'],cap['operations'],cap['actual_original_function_calls'])==(66,990,1518)
 assert cap['harness_sha256']==sha((ROOT/cap['inherited_harness']).read_bytes());check(HERE/'capability-vectors.bin',cap)
 unit=read(HERE/'unit-reference-results.json');assert (unit['layout_cases'],unit['physical_values'],unit['default_frames'])==(47009,48,4)
 unit_cases=read(HERE/'unit-layout-cases.json');assert len(unit_cases)==47009
 # The reproduced 19200dpi fixed-point wrap case is included, not filtered.
 assert any(c==dict(unit=3,dpi=19200,mils=3414,raw=0xccce000c) for c in unit_cases)
 assert b'Ran 34 tests' in (HERE/'host-final.stderr').read_bytes() and b'\nOK\n' in (HERE/'host-final.stderr').read_bytes() and not read(HERE/'host-results.json')['wait']
 builds=read(HERE/'windows-results.json');assert len(builds)==6;pes=0
 for row in builds:
  assert not row['wait'] and not row['Windows_execution'];work=HERE/'windows'/(row['kind']+'-'+row['arch']);built=read(work/'build-result.json')
  assert all(not c['returncode'] for c in built['commands'])
  for name,h in built['sources'].items():
   source=ROOT/name if (ROOT/name).is_file() else ROOT/'driver_reimplementation/native'/name
   assert sha(source.read_bytes())==h,name
  for n,item in row['artifacts'].items():
   check(work/n,item);pe=pefile.PE(data=(work/n).read_bytes());assert hex(pe.FILE_HEADER.Machine)==item['machine'];pes+=1
  if row['kind']=='numeric':assert (work/'m1136_resample_partial.dll').read_bytes()==(ROOT/'analysis/reimplementation/twain-resample-color/windows'/row['arch']/'m1136_resample_partial.dll').read_bytes()
  if row['kind']=='capture':
   assert all(n in built['sources'] for n in ('twain_resample.c','twain_resample.h','twain_color.c','twain_color.h'))
   flags=built['commands'][0]['args'];assert '-ffp-contract=off' in flags
   if row['arch']=='x86':assert '-mno-sse' in flags and '-mno-sse2' in flags
 assert pes==8
 audits=read(HERE/'instruction-audits.json');assert len(audits)==2 and audits[0]['SSE_operands']==0 and audits[1]['unwind_records']==69
 pi_dir=HERE/'pi-final';receipt=read(pi_dir/'ssh-result.json');assert receipt['ssh_wait']==0 and receipt['ssh.stderr']['bytes']==0
 for name in ('stdout','stderr'):check(pi_dir/('ssh.'+name),receipt['ssh.'+name])
 pi=read(pi_dir/'result.json');wire=read(pi_dir/'ssh.stdout');pins=read(pi_dir/'source-pins.json');assert pi['source_pins']==wire['source_pins']==pins
 for n,h in pins.items():assert sha((ROOT/n).read_bytes())==sha((pi_dir/'sources'/n).read_bytes())==h,n
 assert pi['uid']==1000 and pi['root_invocations']==0 and len(pi['commands'])==320 and len(pi['artifacts'])==8
 assert all(not c['wait'] and not c['stderr']['bytes'] for c in pi['commands'])
 assert (pi['bound_cases'],pi['bound_builds'],pi['successful_high_DPI_sessions'],pi['failed_high_DPI_cases'])==(141,2,432,6)
 assert pi['shared_library_loaded'] and pi['operations']==990 and pi['unit_layout_cases']==47009 and pi['default_frames']==4
 assert pi['vector_sha256']==cap['sha256'] and (pi_dir/'capability-vectors.output').read_bytes()==(HERE/'capability-vectors.bin').read_bytes()==base64.b64decode(wire['vectors'],validate=True)
 assert pi['unit_vector_sha256']==sha(b''.join(struct.pack('<I',c['raw']) for c in unit_cases))
 for n in ('USB_opened','services_modified','documents_accessed','Windows_execution','VM_mutations','driver_complete'):assert pi[n] is False
 elves={}
 for n,item in pi['artifacts'].items():
  p=pi_dir/'binaries'/n;check(p,item);raw=p.read_bytes();assert raw==base64.b64decode(wire['artifacts'][n]['data'],validate=True) and raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40
  r=subprocess.run(['/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-readelf','-d',str(p)],capture_output=True,timeout=20);assert not r.returncode and not r.stderr
  needed=[line.split('[')[1].split(']')[0] for line in r.stdout.decode().splitlines() if '(NEEDED)' in line];assert set(needed)<={'libc.so.6','libgcc_s.so.1'}
  elves[n]=dict(**item,needed=needed)
 # Earlier limited run is explicitly failed/superseded, never used as final acceptance.
 assert read(HERE/'pi-native/ssh-result.json')['ssh_wait']==1 and b'TimeoutExpired' in (HERE/'pi-native/ssh.stderr').read_bytes()
 assert read(HERE/'pi-compiler-cleanup-final/ssh-result.json')['ssh_wait']==0
 d=read(HERE/'source-rebuild-result.json');check(ROOT/d['path'],d['archive']);assert (d['files'],d['isolated_tests'])==(69,34)
 assert b'Ran 34 tests' in (HERE/'source-tests.stderr').read_bytes() and b'\nOK\n' in (HERE/'source-tests.stderr').read_bytes()
 with zipfile.ZipFile(ROOT/d['path']) as z:
  assert len(z.namelist())==69 and not any(n.lower().endswith(('.dll','.exe','.ds','.sys','.lib','.so','.dylib','.iso')) for n in z.namelist())
  for n,item in json.loads(z.read('SOURCE-PINS.json')).items():
   raw=z.read(n);assert pin(raw)==item and raw==(HERE/'source-only-rebuild'/n).read_bytes()
   if n not in ('COPYING','BUILD.md','README.md'):assert raw==(ROOT/n).read_bytes(),n
 count=0
 for row in d['builds']:
  assert not row['wait'] and row['source_pins_match'] and row['PE_byte_identical']
  for n,item in row['artifacts'].items():check(HERE/'source-rebuild-builds'/(row['kind']+'-'+row['arch'])/n,item);count+=1
 assert count==8
 report=(HERE/'REPORT.md').read_text();assert d['archive']['sha256'] in report and '47,009' in report and '990' in report and '未完成' in report
 current={n:sha((ROOT/n).read_bytes()) for n in sorted(set(prev)|set(base['new_sources']))};assert len(current)==522
 (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
 evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and p.name not in ('evidence-pins.json','final-check.json')}
 (HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
 result=dict(result='PASS-bounded-high-DPI-synthetic-producer-NOT-full-driver-or-Windows-or-physical-scan-acceptance',previous_inputs=521,modified_inputs=modified,new_sources=base['new_sources'],current_inputs=522,evidence_pins=len(evidence),host_methods=34,isolated_methods=34,source_archive=d['archive'],source_PE_rebuilds=8,Pi_commands=320,Pi_ssh_wait=0,Pi_ELFs=elves,Pi_high_DPI_sessions=432,Pi_failed_high_DPI_cases=6,original_capability_operations=990,original_layout_cases=47009,frozen_original_resize_cases=108,x86_capture_SSE_operands=0,x64_capture_unwind_records=69,Windows_executions_this_stage=0,physical_scans_this_stage=0,USB_operations_this_stage=0,service_changes_this_stage=0,VM_mutations_this_stage=0,driver_complete=False)
 (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('Pi_ELFs','modified_inputs')},indent=2))
if __name__=='__main__':main()
