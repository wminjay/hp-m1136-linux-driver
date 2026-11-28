"""Verify current contrast component evidence and its explicit acceptance limits."""
from pathlib import Path
import base64,hashlib,json,re,struct,subprocess,zipfile
import pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def sha(raw):return hashlib.sha256(raw).hexdigest()
def pin(raw):return dict(bytes=len(raw),sha256=sha(raw))
def check(path,item):assert pin(path.read_bytes())=={k:item[k] for k in ('bytes','sha256')},str(path)
def main():
 previous=read(HERE/'previous-source-pins.json');base=read(HERE/'baseline.json');assert len(previous)==522
 modified=[]
 for n,h in previous.items():
  if sha((ROOT/n).read_bytes())!=h:
   assert n in base['planned_changes'] and sha((HERE/'before'/n).read_bytes())==h,n;modified.append(n)
 assert len(modified)==3 and set(modified)==set(base['planned_changes']) and len(base['new_sources'])==5
 for row in read(HERE/'original-sources.json'):check(ROOT/row['path'],row)
 curve=read(HERE/'cutoff-reference.json');assert curve['precision_digits']==100 and float(curve['nearest_integer_margin'])>0.0000788 and curve['nearest_integer_contrast']==683
 source=(ROOT/'driver_reimplementation/native/scan_contrast.c').read_text();cuts=[int(n) for n in re.search(r'cut_at\[\]=\{([^}]+)\}',source)[1].split(',')];assert cuts==curve['thresholds'] and len(cuts)==92
 ref=read(HERE/'original-reference-results.json');assert (ref['tables'],ref['unsigned_tables'],ref['signed_tables'],ref['bytes'])==(2169,2085,84,9921504);check(HERE/'original-luts.bin',ref)
 assert ref['transcendental_fixture'] and not ref['original_CRT_math_executed'] and not ref['original_bitmap_remap_executed']
 assert ref['substitutions']['NoProcessingNeeded-fixture']==25 and ref['substitutions']['signed-temp-free-fixture']==72
 cases=read(HERE/'lut-cases.json');raw=(HERE/'original-luts.bin').read_bytes();assert len(cases)==2169
 for c in cases:
  block=raw[c['offset']:c['offset']+c['bytes']];assert len(block)==c['entries']*4 and sha(block)==c['sha256']
 assert sum(c['zero_contrast_noop_fixture'] for c in cases)==25
 palette=read(HERE/'palette-reference-results.json');assert (palette['cases'],palette['independent_calls'],palette['LUT_replay_tables'])==(168,336,2169);check(HERE/'original-palettes.bin',palette);assert palette['LUT_replay_sha256']==ref['sha256']
 assert palette['substitutions']=={'absent-status-callback-fixture':168} and not palette['whole_bitmap_processing']
 pal=read(HERE/'palette-cases.json');assert len(pal)==168 and b''.join(bytes.fromhex(c['output']) for c in pal)==(HERE/'original-palettes.bin').read_bytes()
 cap=read(HERE/'TWAIN-contrast-unsupported.json');assert len(cap['calls'])==5 and all(c['rc']==(1|(13<<16)) and not any(bytes.fromhex(c['descriptor'])) for c in cap['calls'])
 assert cap['harness_sha256']==sha((ROOT/'analysis/reimplementation/twain-cap-negotiation/verify_original.py').read_bytes())
 assert not read(HERE/'host-results.json')['wait'] and b'Ran 4 tests' in (HERE/'host-final.stderr').read_bytes() and b'\nOK\n' in (HERE/'host-final.stderr').read_bytes()
 windows=read(HERE/'windows-results.json');assert len(windows)==2
 for row in windows:
  assert not row['wait'] and row['exports']==5 and not row['Windows_execution'] and not row['original_SDK_ABI'];work=HERE/'windows'/row['arch'];path=work/'m1136_contrast_partial.dll';check(path,row);pe=pefile.PE(data=path.read_bytes());assert not getattr(pe,'DIRECTORY_ENTRY_IMPORT',[]) and len(pe.DIRECTORY_ENTRY_EXPORT.symbols)==5
  assert {s.name.decode() for s in pe.DIRECTORY_ENTRY_EXPORT.symbols}=={'sc_contrast_table','sc_signed_lut','sc_remap8','sc_remap16','sc_remap_palette4'}
  b=read(work/'build-result.json');assert b['pe_executions']==0 and all(not c['returncode'] for c in b['commands'])
  for n,h in b['sources'].items():assert sha((ROOT/'driver_reimplementation/native'/n).read_bytes())==h,n
  if row['arch']=='x86':assert not row['SSE_operands'] and '-mno-sse' in b['commands'][0]['args']
  else:assert row['unwind_records']==len(pe.DIRECTORY_ENTRY_EXCEPTION)==6
 cpu=read(HERE/'windows-CPU-results.json');assert len(cpu['builds'])==2 and not cpu['Windows_execution'] and not cpu['original_SDK_ABI']
 for r in cpu['builds']:
  assert (r['LUT_tables'],r['palette_cases'],r['palette_calls'],r['scalar_calls'])==(2169,168,336,50) and r['nonvolatile_registers_preserved'] and r['CPU_emulation'] and not r['Windows_execution']
  assert (HERE/('windows-'+r['arch']+'-LUT-vectors.bin')).read_bytes()==raw and (HERE/('windows-'+r['arch']+'-palette-vectors.bin')).read_bytes()==(HERE/'original-palettes.bin').read_bytes()
 pi_dir=HERE/'pi-final';receipt=read(pi_dir/'ssh-result.json');assert receipt['ssh_wait']==0 and not receipt['ssh.stderr']['bytes']
 for n in ('stdout','stderr'):check(pi_dir/('ssh.'+n),receipt['ssh.'+n])
 pi=read(pi_dir/'result.json');wire=read(pi_dir/'ssh.stdout');pins=read(pi_dir/'source-pins.json');assert pi['source_pins']==wire['source_pins']==pins
 for n,h in pins.items():assert sha((ROOT/n).read_bytes())==sha((pi_dir/'sources'/n).read_bytes())==h,n
 assert pi['uid']==1000 and not pi['root_invocations'] and len(pi['commands'])==5 and len(pi['artifacts'])==3 and pi['shared_library_loaded']
 assert all(not c['wait'] and not c['stderr']['bytes'] for c in pi['commands'])
 assert (pi['LUT_tables'],pi['palette_cases'],pi['palette_calls'])==(2169,168,336)
 for n,key,expected in [('lut-vectors.output','vectors',raw),('palette-vectors.output','palette_vectors',(HERE/'original-palettes.bin').read_bytes())]:assert (pi_dir/n).read_bytes()==base64.b64decode(wire[key],validate=True)==expected
 for n in ('USB_opened','services_modified','documents_accessed','Windows_execution','VM_mutations','driver_complete'):assert pi[n] is False
 elves={}
 for n,item in pi['artifacts'].items():
  p=pi_dir/'binaries'/n;check(p,item);body=p.read_bytes();assert body==base64.b64decode(wire['artifacts'][n]['data'],validate=True) and body[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',body,18)[0]==40
  r=subprocess.run(['/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-readelf','-d',str(p)],capture_output=True,timeout=20);assert not r.returncode and not r.stderr
  needed=[line.split('[')[1].split(']')[0] for line in r.stdout.decode().splitlines() if '(NEEDED)' in line];assert set(needed)<={'libc.so.6','libgcc_s.so.1'};elves[n]=dict(**item,needed=needed)
 assert read(HERE/'pi-native/ssh-result.json')['ssh_wait']==1 and b'misleading-indentation' in (HERE/'pi-native/ssh.stderr').read_bytes()
 d=read(HERE/'source-rebuild-result.json');check(ROOT/d['path'],d['archive']);assert (d['files'],d['isolated_tests'])==(74,38)
 assert b'Ran 38 tests' in (HERE/'source-tests.stderr').read_bytes() and b'\nOK\n' in (HERE/'source-tests.stderr').read_bytes()
 with zipfile.ZipFile(ROOT/d['path']) as z:
  assert len(z.namelist())==74 and not any(n.lower().endswith(('.dll','.exe','.ds','.sys','.lib','.so','.dylib','.iso')) for n in z.namelist())
  for n,item in json.loads(z.read('SOURCE-PINS.json')).items():
   body=z.read(n);assert pin(body)==item and body==(HERE/'source-only-rebuild'/n).read_bytes()
   if n not in ('COPYING','BUILD.md','README.md'):assert body==(ROOT/n).read_bytes(),n
 count=0
 for r in d['builds']:
  assert not r['wait'] and r['source_pins_match'] and r['PE_byte_identical']
  for n,item in r['artifacts'].items():check(HERE/'source-rebuild-builds'/(r['kind']+'-'+r['arch'])/n,item);count+=1
 assert count==10
 report=(HERE/'REPORT.md').read_text();assert d['archive']['sha256'] in report and '2,169' in report and 'CRT' in report and '未完成' in report and '168' in report
 current={n:sha((ROOT/n).read_bytes()) for n in sorted(set(previous)|set(base['new_sources']))};assert len(current)==527
 (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
 evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and p.name not in ('evidence-pins.json','final-check.json')}
 (HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
 result=dict(result='PASS-contrast-LUT-scalar-and-palette-component-NOT-full-SDK-CRT-UI-capture-or-driver-acceptance',previous_inputs=522,modified_inputs=modified,new_sources=base['new_sources'],current_inputs=527,evidence_pins=len(evidence),host_methods=4,isolated_methods=38,reference_LUT_tables=2169,semantic_noop_LUT_fixtures=25,original_signed_loop_calls=72,original_palette_cases=168,CRT_transcendental_and_truncation_fixture=True,original_whole_bitmap_remap_executed=False,private_PE_files=2,private_exports=5,own_CPU_LUT_tables=4338,own_CPU_palette_calls=672,own_CPU_scalar_calls=100,Pi_commands=5,Pi_ssh_wait=0,Pi_ELFs=elves,Pi_two_vector_files_retrieved_match=True,source_PE_rebuilds=10,prior_PE_files_unchanged=8,source_archive=d['archive'],original_SDK_ABI=False,UI_capture_connected=False,TWAIN_ICAP_CONTRAST_unsupported_preserved=True,Windows_executions_this_stage=0,physical_scans_this_stage=0,USB_operations_this_stage=0,service_changes_this_stage=0,VM_mutations_this_stage=0,driver_complete=False)
 (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('Pi_ELFs','modified_inputs')},indent=2))
if __name__=='__main__':main()
