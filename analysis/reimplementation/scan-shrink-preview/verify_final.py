"""Seal current preview sources and actual original/PE/ARM/package evidence."""
from pathlib import Path
import base64,hashlib,json,struct,subprocess,zipfile
import capstone,pefile
from make_vectors import records
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(path):return json.loads(path.read_bytes())
def sha(raw):return hashlib.sha256(raw).hexdigest()
def pin(raw):return dict(bytes=len(raw),sha256=sha(raw))
def check(path,item):assert pin(path.read_bytes())=={k:item[k] for k in ('bytes','sha256')},str(path)
def main():
 old=HERE.parent/'twain-progress-window';base=read(HERE/'baseline.json');previous=read(HERE/'previous-source-pins.json');assert previous==read(old/'current-source-pins.json') and len(previous)==574 and len(base['new_sources'])==8;changed=[]
 for name,digest in previous.items():
  if sha((ROOT/name).read_bytes())!=digest:assert name in base['planned_changes'] and sha((HERE/'before'/name).read_bytes())==digest,name;changed.append(name)
 assert set(changed)==set(base['planned_changes']) and len(changed)==3
 old_evidence=read(old/'evidence-pins.json')
 for name,item in old_evidence.items():check(old/name,item)
 contract=read(HERE/'contract.json')
 for item in contract['sources']:assert sha((ROOT/item['path']).read_bytes())==item['sha256']
 shrink,preview,corpus=(read(HERE/name) for name in ('shrink-results.json','preview-results.json','corpus-result.json'))
 assert (shrink['rows'],shrink['frames'],preview['fit_cases'],preview['preview_cases'],preview['overflow_cases'])==(84,189,1174,112,8)
 for name,result,count,size,key in [('rows',shrink,84,4076,'row'),('frames',shrink,189,22775,'frame'),('fit',preview,1174,9360,'fit'),('preview',preview,112,62564,'preview')]:
  cases=read(HERE/(name+'-cases.json'));raw=(HERE/('original-'+name+'.bin')).read_bytes();assert len(cases)==count and len(raw)==size and sha(raw)==result[key+'_sha256']
  for c in cases:
   if 'offset' in c:
    selected=raw[c['offset']:c['offset']+c.get('bytes',8)];assert len(selected)==c.get('bytes',8)
    if 'sha256' in c:assert sha(selected)==c['sha256']
 expected=records();raw=bytearray(b'M1136PV1'+struct.pack('<I',len(expected)))
 for c in expected:raw.extend(struct.pack('<9I',c['kind'],c['sw'],c['sh'],c['dw'],c['dh'],c['pixel'],len(c['palette'])//4,len(c['source']),len(c['expected']))+c['palette']+c['source']+c['expected'])
 assert bytes(raw)==(HERE/'original-corpus.bin').read_bytes() and (len(expected),len(raw),sha(raw))==(corpus['records'],corpus['bytes'],corpus['sha256'])==(1563,760249,'5246f05647755ae6822b002d901225afcf9a0eb0a341bf5ee4f7eee95a49bbf5')
 output=b''.join(c['expected'] for c in expected);assert len(output)==98789
 assert (HERE/'sanitize-corpus.stdout').read_bytes()==b'1563 original vector records, 98789 output bytes passed; synthetic only\n'
 for name in ('shrink-run.stderr','preview-run.stderr','compile.stderr','preview-compile.stderr','sanitize-final-compile.stderr','sanitize-corpus.stderr','CPU-run.stderr','windows-build.stderr','delivery-run.stderr','pi-run.stderr'):assert not (HERE/name).read_bytes(),name
 assert b'Ran 3 tests' in (HERE/'host-tests.stderr').read_bytes() and b'\nOK\n' in (HERE/'host-tests.stderr').read_bytes()
 windows=read(HERE/'windows-results.json');prior_windows=read(old/'windows-results.json');assert len(windows)==16;artifacts=0;unchanged=0;x86_sse=[]
 for row in windows:
  assert not row['wait'] and not row['Windows_execution'];label=row['kind']+'-'+row['arch'];work=HERE/'windows'/label;build=read(work/'build-result.json');assert all(not c['returncode'] for c in build['commands'])
  for name,digest in build['sources'].items():p=ROOT/name if (ROOT/name).is_file() else ROOT/'driver_reimplementation/native'/name;assert sha(p.read_bytes())==digest,name
  for name,item in row['artifacts'].items():
   check(work/name,item);artifacts+=1
   if row['kind']=='preview':
    p=pefile.PE(str(work/name));assert not getattr(p,'DIRECTORY_ENTRY_IMPORT',[]) and {s.name.decode() for s in p.DIRECTORY_ENTRY_EXPORT.symbols}=={'ss_row8','ss_output','ss_workspace','ss_resize','tp_plan','tp_prepare'}
    if row['arch']=='x86':
     section=next(s for s in p.sections if s.Name.rstrip(b'\0')==b'.text');instructions=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32).disasm(section.get_data()[:section.Misc_VirtualSize],p.OPTIONAL_HEADER.ImageBase+section.VirtualAddress);x86_sse=[hex(i.address) for i in instructions if 'xmm' in i.op_str];assert not x86_sse
   else:
    before=next(r for r in prior_windows if (r['kind'],r['arch'])==(row['kind'],row['arch']));assert item==before['artifacts'][name] and (work/name).read_bytes()==(old/'windows'/label/name).read_bytes();unchanged+=1
 assert (artifacts,unchanged)==(18,16)
 abi=read(HERE/'windows-CPU-results.json');assert len(abi['builds'])==2 and not abi['Windows_execution']
 for row in abi['builds']:
  assert (row['calls'],row['records'],row['output_bytes'])==(5567,1563,98789) and row['output_sha256']==sha(output)
  assert (HERE/('own-'+row['arch']+'-vectors.bin')).read_bytes()==output
  path=HERE/'windows'/('preview-'+row['arch'])/'m1136_preview_partial.dll';assert pin(path.read_bytes())==dict(bytes=row['PE_bytes'],sha256=row['PE_sha256'])
  assert all(row[k] for k in ('callee_registers_and_stack_preserved','source_page_palette_immutable','output_and_work_guards_intact'))
 directory=HERE/'pi-native';receipt=read(directory/'ssh-result.json');assert receipt['ssh_wait']==0 and not receipt['ssh.stderr']['bytes']
 for key in ('stdout','stderr'):check(directory/('ssh.'+key),receipt['ssh.'+key])
 wire=read(directory/'ssh.stdout');pi=read(directory/'result.json');assert pi['source_pins']==wire['source_pins']==read(directory/'source-pins.json')
 for name,digest in pi['source_pins'].items():
  if name=='original-corpus.bin':assert sha((HERE/name).read_bytes())==digest
  else:assert sha((directory/'sources'/name).read_bytes())==sha((ROOT/name).read_bytes())==digest,name
 assert len(pi['commands'])==22 and len(pi['artifacts'])==2 and pi['uid']==1000 and not pi['root_invocations'] and (pi['unit_groups_per_build'],pi['original_vector_records_per_build'],pi['output_bytes_per_build'],pi['builds'])==(17,1563,98789,2)
 assert all(not c['wait'] and not c['stderr']['bytes'] for c in pi['commands'])
 for key in ('USB_opened','services_modified','documents_accessed','Windows_execution','VM_mutations','driver_complete'):assert pi[key] is False
 for name,item in pi['artifacts'].items():
  path=directory/'binaries'/name;check(path,item);raw=path.read_bytes();assert raw==base64.b64decode(wire['artifacts'][name]['data'],validate=True) and raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40
  r=subprocess.run(['/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-readelf','-d',str(path)],capture_output=True,timeout=20);assert not r.returncode and not r.stderr;needed=[line.split('[')[1].split(']')[0] for line in r.stdout.decode().splitlines() if '(NEEDED)' in line];assert set(needed)<={'libc.so.6','libgcc_s.so.1'};item['needed']=needed
 delivery=read(HERE/'source-rebuild-result.json');check(ROOT/delivery['path'],delivery['archive']);assert (delivery['files'],delivery['isolated_tests'])==(129,70)
 assert b'Ran 70 tests' in (HERE/'source-tests.stderr').read_bytes() and b'\nOK\n' in (HERE/'source-tests.stderr').read_bytes()
 with zipfile.ZipFile(ROOT/delivery['path']) as z:
  assert len(z.namelist())==129 and not any(n.lower().endswith(('.dll','.exe','.ds','.sys','.lib','.so','.dylib','.iso')) for n in z.namelist())
  for name,item in json.loads(z.read('SOURCE-PINS.json')).items():
   raw=z.read(name);assert pin(raw)==item and raw==(HERE/'source-only-rebuild'/name).read_bytes()
   if name not in ('COPYING','BUILD.md','README.md'):assert raw==(ROOT/name).read_bytes(),name
  assert z.read('BUILD.md')==(HERE/'BUILD.md').read_bytes()
 rebuilt=0
 for row in delivery['builds']:
  assert not row['wait'] and row['source_pins_match'] and row['PE_byte_identical']
  for name,item in row['artifacts'].items():check(HERE/'source-rebuild-builds'/(row['kind']+'-'+row['arch'])/name,item);rebuilt+=1
 assert rebuilt==18
 report=(HERE/'REPORT.md').read_text();assert delivery['archive']['sha256'] in report and pi['directory'] in report and '未完成' in report
 sources={name:sha((ROOT/name).read_bytes()) for name in sorted(set(previous)|set(base['new_sources']))};assert len(sources)==582;(HERE/'current-source-pins.json').write_text(json.dumps(sources,indent=2)+'\n')
 evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and p.name not in ('evidence-pins.json','final-check.json') and '__pycache__' not in p.parts};(HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
 result=dict(result='PASS-acquired-shrink-and-four-format-preview-preparation-NOT-main-settings-rendering-acquisition-or-driver-acceptance',previous_inputs=574,modified_inputs=changed,new_sources=base['new_sources'],current_inputs=582,previous_evidence_unchanged=len(old_evidence),evidence_pins=len(evidence),original_rows=84,shrink_cases=189,shrink_instruction_frames=168,shrink_copy_cases=21,original_fit_cases=1174,preview_cases=112,preview_shrink_frames=35,preview_enlarge_frames=42,preview_copy_cases=35,original_overflow_cases=8,portable_vector_records=1563,portable_output_bytes=98789,unit_groups_per_build=17,host_O2_ASan_UBSan_passed=True,sanitized_full_corpus_passed=True,independent_PNGs=48,own_PE_calls_per_arch=5567,own_PE_output_sha256=sha(output),own_x86_SSE_operands=x86_sse,Pi_commands=22,Pi_ssh_wait=0,Pi_ELFs=pi['artifacts'],Pi_directory=pi['directory'],current_PE_files=18,prior_PE_files_unchanged=16,source_PE_rebuilds=18,source_archive=delivery['archive'],isolated_methods=70,settings_UI_connected=False,preview_UI_connected=False,preview_acquisition_connected=False,Windows_executions_this_stage=0,physical_scans_this_stage=0,USB_operations_this_stage=0,service_changes_this_stage=0,VM_mutations_this_stage=0,driver_complete=False)
 (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('modified_inputs','new_sources','Pi_ELFs')},indent=2))
if __name__=='__main__':main()
