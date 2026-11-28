"""Verify palette/contrast producer integration and bounded acceptance evidence."""
from pathlib import Path
import base64,hashlib,json,re,struct,subprocess,zipfile
import pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def sha(raw):return hashlib.sha256(raw).hexdigest()
def pin(raw):return dict(bytes=len(raw),sha256=sha(raw))
def check(path,item):assert pin(path.read_bytes())=={k:item[k] for k in ('bytes','sha256')},str(path)
def main():
 prev=read(HERE/'previous-source-pins.json');base=read(HERE/'baseline.json');assert len(prev)==527
 modified=[]
 for n,h in prev.items():
  if sha((ROOT/n).read_bytes())!=h:
   assert n in base['planned_changes'] and sha((HERE/'before'/n).read_bytes())==h,n;modified.append(n)
 assert len(modified)==20 and set(modified)==set(base['planned_changes']) and len(base['new_sources'])==4
 for r in read(HERE/'original-sdk-sources.json'):check(ROOT/r['path'],r)
 ref=read(HERE/'capture-reference-results.json');assert ref['vector_cases']==270 and ref['different_channel_values']==84 and ref['reference_CRT_fixture_inherited'] and not ref['whole_ApplyScanEdits_executed'];check(HERE/'capture-contrast-vectors.bin',ref)
 raw=(HERE/'capture-contrast-vectors.bin').read_bytes();cases=read(HERE/'capture-contrast-cases.json');hashes=[]
 for c in cases:
  block=raw[c['offset']:c['offset']+c['bytes']];assert sha(block)==c['sha256'];h=14695981039346656037
  for b in block:h=((h^b)*1099511628211)&((1<<64)-1)
  assert f'{h:016x}'==c['fnv1a64'];hashes.append(h)
 header=(ROOT/'test_capture_contrast_vectors.h').read_text();assert [int(v,16) for v in re.findall(r'UINT64_C\(0x([0-9a-f]+)\)',header)]==hashes
 sdk=read(HERE/'original-bitmap-reference-results.json');assert sdk['frames']==99 and sdk['palette_index_bytes_unchanged'] and sdk['CRT_fixture'] and not sdk['original_whole_ApplyScanEdits_executed'];check(HERE/'original-bitmap-contrast-rgb.bin',sdk)
 stats=sdk['substitutions'];assert stats['palette-get-storage-fixture']==stats['palette-put-storage-fixture']==66 and stats['row-get-storage-fixture']==stats['row-put-storage-fixture']==396 and stats['row-process-init-storage-fixture']==33 and stats['allocator-storage-fixture']==stats['allocator-free-storage-fixture']==165
 sr=(HERE/'original-bitmap-contrast-rgb.bin').read_bytes();records=read(HERE/'original-bitmap-contrast-cases.json');assert len(records)==99
 vectors_by_key={(c['pixel'],c['dpi'],c['xfer'],c['brightness'],c['contrast']):raw[c['offset']:c['offset']+c['bytes']] for c in cases}
 for r in records:
  block=sr[r['offset']:r['offset']+r['bytes']];assert sha(block)==r['sha256']
  if r['pixel']==2 or r['xfer']!=2:assert block==vectors_by_key[r['pixel'],r['dpi'],r['xfer'],r['brightness'],r['contrast']]
 codec=read(HERE/'palette-codec-results.json');assert (codec['cases'],codec['decoded_images'],codec['stored_images'],codec['wide_BW_width'],codec['wide_Gray_width'])==(30,60,48,65535,16384);check(HERE/'host-palette-vectors.bin',codec)
 cbytes=(HERE/'host-palette-vectors.bin').read_bytes();ccases=read(HERE/'palette-codec-cases.json');assert len(ccases)==30
 for c in ccases:
  for fmt in ('dib','bmp'):item=c[fmt];assert pin(cbytes[item['offset']:item['offset']+item['bytes']])=={k:item[k] for k in ('bytes','sha256')}
 assert len(list((HERE/'decoded-images').glob('*.bmp')))==48
 windows=read(HERE/'windows-results.json');assert len(windows)==8;PEs=0
 for row in windows:
  assert not row['wait'] and not row['Windows_execution'];work=HERE/'windows'/(row['kind']+'-'+row['arch']);built=read(work/'build-result.json');assert all(not c['returncode'] for c in built['commands'])
  for n,h in built['sources'].items():
   source=ROOT/n if (ROOT/n).is_file() else ROOT/'driver_reimplementation/native'/n
   assert sha(source.read_bytes())==h,n
  for n,item in row['artifacts'].items():check(work/n,item);PEs+=1
  if row['kind']=='capture':assert {'scan_contrast.c','scan_contrast.h','twain_palette.h'}<=set(built['sources'])
  if row['kind'] in ('capture','unbound') and row['arch']=='x86':assert '-mno-sse' in built['commands'][0]['args'] and '-mno-sse2' in built['commands'][0]['args']
 assert PEs==10
 audit=read(HERE/'instruction-audits.json');assert len(audit['prior_PE_files_unchanged'])==5 and all(not r['SSE_operands'] for r in audit['artifacts'] if r['arch']=='x86')
 assert next(r for r in audit['artifacts'] if r['kind']=='capture' and r['arch']=='x64')['unwind_records']==79
 helper=read(HERE/'client-runtime-results.json');assert helper['cases']==42 and helper['CPU_emulation'] and not helper['Windows_execution'] and not helper['relocations_in_function'];assert helper['object_sha256']==sha((HERE/'windows/unbound-x86/client.obj').read_bytes())
 pi_dir=HERE/'pi-native';receipt=read(pi_dir/'ssh-result.json');assert receipt['ssh_wait']==0 and not receipt['ssh.stderr']['bytes']
 for n in ('stdout','stderr'):check(pi_dir/('ssh.'+n),receipt['ssh.'+n])
 pi=read(pi_dir/'result.json');wire=read(pi_dir/'ssh.stdout');pins=read(pi_dir/'source-pins.json');assert pi['source_pins']==wire['source_pins']==pins
 for n,h in pins.items():assert sha((ROOT/n).read_bytes())==sha((pi_dir/'sources'/n).read_bytes())==h,n
 assert pi['uid']==1000 and not pi['root_invocations'] and len(pi['commands'])==260 and len(pi['artifacts'])==4 and pi['shared_library_loaded']
 assert all(not c['wait'] and not c['stderr']['bytes'] for c in pi['commands'])
 assert (pi['bound_cases'],pi['contrast_cases'],pi['contrast_page_sessions'],pi['palette_cases'],pi['palette_builds'],pi['codec_cases'],pi['codec_images'])==(240,99,198,12,2,30,60)
 assert (pi_dir/'palette-vectors.output').read_bytes()==base64.b64decode(wire['vectors'],validate=True)==cbytes and pi['vector_sha256']==codec['sha256']
 for n in ('USB_opened','services_modified','documents_accessed','Windows_execution','VM_mutations','driver_complete'):assert pi[n] is False
 elves={}
 for n,item in pi['artifacts'].items():
  p=pi_dir/'binaries'/n;check(p,item);body=p.read_bytes();assert body==base64.b64decode(wire['artifacts'][n]['data'],validate=True) and body[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',body,18)[0]==40
  r=subprocess.run(['/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-readelf','-d',str(p)],capture_output=True,timeout=20);assert not r.returncode and not r.stderr
  needed=[line.split('[')[1].split(']')[0] for line in r.stdout.decode().splitlines() if '(NEEDED)' in line];assert set(needed)<={'libc.so.6','libgcc_s.so.1'};elves[n]=dict(**item,needed=needed)
 d=read(HERE/'source-rebuild-result.json');check(ROOT/d['path'],d['archive']);assert (d['files'],d['isolated_tests'])==(78,41)
 assert b'Ran 41 tests' in (HERE/'source-tests.stderr').read_bytes() and b'\nOK\n' in (HERE/'source-tests.stderr').read_bytes()
 with zipfile.ZipFile(ROOT/d['path']) as z:
  assert len(z.namelist())==78 and not any(n.lower().endswith(('.dll','.exe','.ds','.sys','.lib','.so','.dylib','.iso')) for n in z.namelist())
  for n,item in json.loads(z.read('SOURCE-PINS.json')).items():
   body=z.read(n);assert pin(body)==item and body==(HERE/'source-only-rebuild'/n).read_bytes()
   if n not in ('COPYING','BUILD.md','README.md'):assert body==(ROOT/n).read_bytes(),n
 count=0
 for r in d['builds']:
  assert not r['wait'] and r['source_pins_match'] and r['PE_byte_identical']
  for n,item in r['artifacts'].items():check(HERE/'source-rebuild-builds'/(r['kind']+'-'+r['arch'])/n,item);count+=1
 assert count==10
 report=(HERE/'REPORT.md').read_text();assert d['archive']['sha256'] in report and '未完成' in report and 'DAT_PALETTE8' in report and 'CRT' in report
 current={n:sha((ROOT/n).read_bytes()) for n in sorted(set(prev)|set(base['new_sources']))};assert len(current)==531
 (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
 evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and p.name not in ('evidence-pins.json','final-check.json')}
 (HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
 result=dict(result='PASS-private-post-scale-contrast-and-owned-palette-producer-NOT-full-UI-palette-API-SDK-Windows-or-driver-acceptance',previous_inputs=527,modified_inputs=modified,new_sources=base['new_sources'],current_inputs=531,evidence_pins=len(evidence),isolated_methods=41,source_archive=d['archive'],source_PE_rebuilds=10,prior_PE_files_unchanged=5,private_request_bytes=48,public_tw_page_backend_ABI_unchanged=True,source_metadata_lifetime_cases=12,new_bound_contrast_cases=99,all_bound_cases=240,original_SDK_bitmap_cases=99,original_SDK_row_get_put_pairs=396,CRT_and_storage_fixtures=True,full_ApplyScanEdits_executed=False,codec_images_decoded=60,Pi_commands=260,Pi_ssh_wait=0,Pi_ELFs=elves,Pi_contrast_page_sessions=198,Pi_codec_vectors_retrieved_match=True,x86_unbound_capture_client_SSE_operands=0,x86_client_runtime_CPU_cases=42,x64_capture_unwind_records=79,UI_connected=False,DAT_PALETTE8_complete=False,Windows_executions_this_stage=0,physical_scans_this_stage=0,USB_operations_this_stage=0,service_changes_this_stage=0,VM_mutations_this_stage=0,driver_complete=False)
 (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('Pi_ELFs','modified_inputs')},indent=2))
if __name__=='__main__':main()
