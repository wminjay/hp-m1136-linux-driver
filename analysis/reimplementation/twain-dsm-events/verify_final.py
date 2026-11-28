"""Check DSM/event implementation, original vectors, PE ABI, ARM and sources."""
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
 previous=read(HERE/'previous-source-pins.json');base=read(HERE/'baseline.json');assert len(previous)==561 and len(base['new_sources'])==4;changed=[]
 for n,h in previous.items():
  if sha((ROOT/n).read_bytes())!=h:assert n in base['planned_changes'] and sha((HERE/'before'/n).read_bytes())==h,n;changed.append(n)
 assert len(changed)==12 and set(changed)==set(base['planned_changes']);old=HERE.parent/'twain-memory-transfer';old_evidence=read(old/'evidence-pins.json')
 for n,item in old_evidence.items():check(old/n,item)
 reference=read(HERE/'original-reference-results.json');original_audits=read(HERE/'instruction-audits-original.json');assert reference['actual_DSM_load_symbol_call_free_branches_executed'] and not reference['actual_dialog_focus_navigation_executed'] and not reference['original_acquisition_or_UI_executed'] and not reference['Windows_execution']
 for item in original_audits:
  source=(ROOT/item['source']).read_bytes();assert sha(source)==item['sha256'];pe=pefile.PE(data=source);image=pe.get_memory_mapped_image();address=pe.OPTIONAL_HEADER.ImageBase
  for row in item['ranges']:assert sha(image[int(row['start'],16)-address:int(row['end'],16)-address])==row['sha256']
 for row in reference['architectures']:
  bits=row['bits'];assert row['cases']==row['original_calls']==(620 if bits==32 else 80);path=HERE/('original-events-'+str(bits)+'.bin');check(path,row);data=path.read_bytes();records=read(HERE/('events-cases-'+str(bits)+'.json'));assert len(records)==row['cases'] and len(data)==100*len(records)
  for i,record in enumerate(records):raw=data[i*100:(i+1)*100];assert record['offset']==i*100 and record['bytes']==100 and sha(raw)==record['sha256'] and raw[68:]==b'\xa5'*32;assert len(record['input'])==16
 abi=read(HERE/'PE-event-results.json');assert abi['public_calls']==72 and len(abi['rows'])==8 and not abi['Windows_execution'];assert {(r['bits'],r['mode']) for r in abi['rows']}=={(bits,mode) for bits in (32,64) for mode in range(4)}
 for row in abi['rows']:
  assert row['public_calls']==9 and all(row[k] for k in ('full_width_handles_and_identity_pointers','callee_integer_and_x64_XMM_registers_preserved','shadow_space_alignment_and_stack_guards_passed','volatile_import_registers_clobbered','condition_and_TWMessage_preserved'));path=HERE/'windows'/('unbound-x86' if row['bits']==32 else 'unbound-x64')/'m1136_twain_partial.ds';assert sha(path.read_bytes())==row['PE_sha256']
 host=read(HERE/'capture-host/result.json');assert (host['configs'],host['commands'],host['frames'],host['independent_images_decoded'],host['bytes'])==(51,204,408,204,3235060);frozen=HERE.parent/'twain-indexed-capture';capture_cases=read(frozen/'capture-cases.json');pixels=(frozen/'original-capture-vectors.bin').read_bytes()
 for n,h in host['source_pins'].items():assert sha((ROOT/n).read_bytes())==sha((HERE/'capture-host/sources'/n).read_bytes())==h,n
 for row in host['rows']:
  assert not row['wait'];path=HERE/'capture-host'/(row['name']+'.stdout');check(path,row);assert path.read_bytes()==(old/'capture-host'/(row['name']+'.stdout')).read_bytes() and not path.with_suffix('.stderr').read_bytes();i,xfer=map(int,row['name'].removeprefix('handle-').split('-')[1:]);checked=verify(path.read_bytes(),capture_cases[i],xfer,pixels);assert all(checked[k]==row[k] for k in checked)
 windows=read(HERE/'windows-results.json');audit=read(HERE/'instruction-audits.json');assert len(windows)==14 and len(audit['changed'])==4 and len(audit['unchanged'])==12;PEs=0
 for row in windows:
  assert not row['wait'] and not row['Windows_execution'];label=row['kind']+'-'+row['arch'];work=HERE/'windows'/label;built=read(work/'build-result.json');assert all(not c['returncode'] for c in built['commands'])
  for n,h in built['sources'].items():path=ROOT/n if (ROOT/n).is_file() else ROOT/'driver_reimplementation/native'/n;assert sha(path.read_bytes())==h,n
  for n,item in row['artifacts'].items():
   check(work/n,item);assert ((work/n).read_bytes()==(old/'windows'/label/n).read_bytes())==(not n.endswith('.ds'));PEs+=1
   if n.endswith('.ds'):assert {'LoadLibraryW','GetProcAddress','FreeLibrary'}<=set(item['imports']['KERNEL32.dll'])
 assert PEs==16 and all(not r['SSE_operands'] for r in audit['artifacts'] if r['arch']=='x86')
 pi_dir=HERE/'pi-native';receipt=read(pi_dir/'ssh-result.json');assert receipt['ssh_wait']==0 and not receipt['ssh.stderr']['bytes']
 for name in ('stdout','stderr'):check(pi_dir/('ssh.'+name),receipt['ssh.'+name])
 pi=read(pi_dir/'result.json');wire=read(pi_dir/'ssh.stdout');pins=read(pi_dir/'source-pins.json');assert pi['source_pins']==wire['source_pins']==pins
 for n,h in pins.items():assert sha((ROOT/n).read_bytes())==sha((pi_dir/'sources'/n).read_bytes())==h,n
 assert pi['uid']==1000 and not pi['root_invocations'] and len(pi['commands'])==475 and len(pi['artifacts'])==4 and pi['shared_library_loaded'] and all(not c['wait'] and not c['stderr']['bytes'] for c in pi['commands']);assert (pi['bound_cases'],pi['unit_groups'],pi['unit_builds'],pi['event_cases'])==(450,23,2,{'32':620,'64':80})
 for name in ('USB_opened','services_modified','documents_accessed','Windows_execution','VM_mutations','Windows_GDI_executed','driver_complete'):assert pi[name] is False
 for bits in ('32','64'):assert (pi_dir/('events-'+bits+'.output')).read_bytes()==base64.b64decode(wire['event_vectors'][bits],validate=True)==(HERE/('original-events-'+bits+'.bin')).read_bytes()
 initial=read(HERE/'pi-initial-GCC-style/ssh-result.json');assert initial['ssh_wait']==1 and b'misleading-indentation' in (HERE/'pi-initial-GCC-style/ssh.stderr').read_bytes();initial_pins=read(HERE/'pi-initial-GCC-style/source-pins.json');assert set(initial_pins)==set(pins);assert {n for n in pins if pins[n]!=initial_pins[n]}=={'test_twain_events.c'}
 elves={}
 for name,item in pi['artifacts'].items():
  path=pi_dir/'binaries'/name;check(path,item);raw=path.read_bytes();assert raw==base64.b64decode(wire['artifacts'][name]['data'],validate=True) and raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40
  result=subprocess.run(['/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-readelf','-d',str(path)],capture_output=True,timeout=20);assert not result.returncode and not result.stderr;needed=[line.split('[')[1].split(']')[0] for line in result.stdout.decode().splitlines() if '(NEEDED)' in line];assert set(needed)<={'libc.so.6','libgcc_s.so.1'};elves[name]=dict(**item,needed=needed)
 delivery=read(HERE/'source-rebuild-result.json');check(ROOT/delivery['path'],delivery['archive']);assert (delivery['files'],delivery['isolated_tests'])==(112,63) and b'Ran 63 tests' in (HERE/'source-tests.stderr').read_bytes() and b'\nOK\n' in (HERE/'source-tests.stderr').read_bytes()
 with zipfile.ZipFile(ROOT/delivery['path']) as z:
  assert len(z.namelist())==112 and not any(n.lower().endswith(('.dll','.exe','.ds','.sys','.lib','.so','.dylib','.iso')) for n in z.namelist())
  for n,item in json.loads(z.read('SOURCE-PINS.json')).items():
   raw=z.read(n);assert pin(raw)==item and raw==(HERE/'source-only-rebuild'/n).read_bytes()
   if n not in ('COPYING','BUILD.md','README.md'):assert raw==(ROOT/n).read_bytes(),n
  assert z.read('BUILD.md')==(HERE/'BUILD.md').read_bytes()
 count=0
 for row in delivery['builds']:
  assert not row['wait'] and row['source_pins_match'] and row['PE_byte_identical']
  for n,item in row['artifacts'].items():check(HERE/'source-rebuild-builds'/(row['kind']+'-'+row['arch'])/n,item);count+=1
 assert count==16
 for n in ('original-run.stderr','capture-run.stderr','windows-run.stderr','delivery-run.stderr','Pi-run.stderr','PE-events.stderr'):assert not (HERE/n).read_bytes(),n
 assert b'_memcpy' in (HERE/'initial-CRT-copy-windows.stderr').read_bytes() and b'0x18002f719' in (HERE/'initial-original-range.stderr').read_bytes()
 vm=read(HERE/'windows-vm-status.json');assert vm['wait']==0 and vm['stdout']=='paused\n' and vm['read_only'] and not vm['VM_mutations'];report=(HERE/'REPORT.md').read_text();assert delivery['archive']['sha256'] in report and '未完成' in report and '同步' in report and '620' in report
 current={n:sha((ROOT/n).read_bytes()) for n in sorted(set(previous)|set(base['new_sources']))};assert len(current)==565;(HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n');evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and p.name not in ('evidence-pins.json','final-check.json')};(HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
 result=dict(result='PASS-connected-DSM-event-routing-identities-reentry-and-disable-NOT-full-UI-async-SDK-Windows-scan-or-driver-acceptance',previous_inputs=561,modified_inputs=changed,new_sources=base['new_sources'],current_inputs=565,previous_evidence_unchanged=len(old_evidence),evidence_pins=len(evidence),original_x86_event_notification_cases=620,original_x64_notification_cases=80,own_PE_public_CPU_calls=72,unit_groups=23,complete_event_buffers=24,bound_synthetic_API_cases_per_build=450,host_transfer_commands=204,host_capture_frames=408,host_transfer_wire_bytes=3235060,host_independent_transfer_images=204,pixel_transfers_unchanged_from_previous=True,source_archive=delivery['archive'],isolated_methods=63,source_PE_rebuilds=16,changed_DS_files=4,prior_PE_files_unchanged=12,Pi_commands=475,Pi_ssh_wait=0,Pi_ELFs=elves,Pi_original_event_notification_vectors_match=True,DSM_notification_connected=True,identity_snapshot_and_same_thread_reentry_supported=True,real_preview_UI_connected=False,acquisition_is_synchronous=True,full_original_EnableDS_and_dialogs_executed=False,Windows_executions_this_stage=0,physical_scans_this_stage=0,USB_operations_this_stage=0,GDI_operations_this_stage=0,service_changes_this_stage=0,VM_mutations_this_stage=0,driver_complete=False);(HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('modified_inputs','Pi_ELFs')},indent=2))
if __name__=='__main__':main()
