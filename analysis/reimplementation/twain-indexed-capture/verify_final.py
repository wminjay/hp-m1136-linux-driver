"""Audit integrated indexed capture evidence, retaining full driver gaps."""
from pathlib import Path
import base64,hashlib,json,struct,subprocess,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(b):return dict(bytes=len(b),sha256=sha(b))
def check(p,r):assert pin(p.read_bytes())=={k:r[k] for k in ('bytes','sha256')},str(p)
def fnv(raw):
 h=14695981039346656037
 for v in raw:h=((h^v)*1099511628211)&0xffffffffffffffff
 return h
def main():
 prev=read(HERE/'previous-source-pins.json');base=read(HERE/'baseline.json');assert len(prev)==556 and len(base['new_sources'])==3;changed=[]
 for n,h in prev.items():
  if sha((ROOT/n).read_bytes())!=h:assert n in base['planned_changes'] and sha((HERE/'before'/n).read_bytes())==h,n;changed.append(n)
 assert len(changed)==17 and set(changed)==set(base['planned_changes'])
 for r in read(HERE/'original-sources.json'):check(ROOT/r['path'],r)
 provenance=read(HERE/'resizer-limit-provenance.json');source=ROOT/provenance['source'];assert sha(source.read_bytes())==provenance['sha256'] and (HERE/'original_frame.py').read_text()==source.read_text().replace(provenance['replacement']['from'],provenance['replacement']['to'])
 ref=read(HERE/'original-reference-results.json');raw=(HERE/'original-capture-vectors.bin').read_bytes();assert pin(raw)=={k:ref[k] for k in ('bytes','sha256')} and ref['configs']==51 and ref['fresh_system_color_case'] and ref['cache_unused_tail_defined_zero'] and not ref['whole_Apply_and_ColorRes_executed'] and not ref['Windows_execution'] and not ref['physical_scan'];cases=read(HERE/'capture-cases.json');assert len(cases)==51;offset=0;headers=[]
 for c in cases:
  assert c['offset']==offset;body=raw[offset:offset+c['bytes']];assert sha(body)==c['sha256'];n=c['width']*c['height'];assert c['bytes']==3084+4*n and struct.unpack_from('<I',body)[0]==struct.unpack_from('<I',body,1028)[0]==c['count'];assert body[4+4*c['count']:1028]==body[1032+4*c['count']:2056]==bytes(1024-4*c['count']);cache=body[2056:3084];assert struct.unpack_from('<HH',cache)==(256,0) and cache[4::4]==bytes(256)
  indices=body[3084:3084+n];rgb=body[3084+n:];assert rgb==bytes(body[4+4*v+k] for v in indices for k in (2,1,0)) and fnv(indices)==c['index_hash'] and fnv(body[4:4+4*c['count']])==c['palette_hash'] and fnv(cache)==c['cache_hash'] and fnv(rgb)==c['RGB_hash'];offset+=c['bytes'];headers.append('    {'+','.join(str(c[k]) for k in ('profile','selector','reserved','dpi','brightness','contrast','width','height','count'))+','+','.join('UINT64_C('+str(c[k])+')' for k in ('index_hash','palette_hash','cache_hash','RGB_hash'))+'},')
 assert offset==len(raw) and cases[-1]['profile']==2 and cases[-1]['system_color_shift']==17
 expected_header='/* Frozen original-component vectors; synthetic capture only. */\nstruct indexed_vector {uint32_t profile,selector,reserved,dpi;int32_t brightness,contrast;uint32_t width,height,count;uint64_t indices,palette,cache,rgb;};\nstatic const struct indexed_vector indexed_vectors[]={\n'+'\n'.join(headers)+'\n};\n';assert (ROOT/'test_capture_indexed_vectors.h').read_text()==expected_header
 basecases=read(HERE/'base50/capture-cases.json');baseraw=(HERE/'base50/original-capture-vectors.bin').read_bytes();assert basecases==cases[:50] and raw[:len(baseraw)]==baseraw and read(HERE/'capture-cases.checkpoint.json')==basecases and (HERE/'capture-vectors.checkpoint.bin').read_bytes()==baseraw
 for label,casefile,vectorfile,count,size in [('cap','cap-cases.json','original-cap-vectors.bin',147,15288),('dib','dib-cases.json','original-dib-vectors.bin',64,26400)]:
  result=read(HERE/(label+'-reference-results.json'));data=(HERE/vectorfile).read_bytes();records=read(HERE/casefile);assert len(records)==result['cases']==count and pin(data)=={k:result[k] for k in ('bytes','sha256')} and len(data)==size and not result['Windows_execution'];at=0
  for c in records:assert c['offset']==at and sha(data[at:at+c['bytes']])==c['sha256'];at+=c['bytes']
  assert at==len(data)
 assert not read(HERE/'cap-reference-results.json')['palette_projection'] and read(HERE/'dib-reference-results.json')['actual_DIB_count_header_palette_reserved_and_rows_executed']
 for n in ('original-run.stderr','fresh-run.stderr','caps-run.stderr','dib-run.stderr','capture-run.stderr','windows-run.stderr','delivery-run.stderr','Pi-run.stderr'):assert not (HERE/n).read_bytes(),n
 assert b'0x10039987' in (HERE/'initial-resize-limit-original-run.stderr').read_bytes() and b'struct.error' in (HERE/'initial-LUT-width-original-run.stderr').read_bytes()
 host=read(HERE/'capture-host/result.json');assert (host['configs'],host['commands'],host['frames'],host['independent_images_decoded'],host['bytes'])==(51,153,306,204,2635092) and not host['USB_opened'] and not host['Windows_execution']
 for n,h in host['source_pins'].items():assert sha((ROOT/n).read_bytes())==sha((HERE/'capture-host/sources'/n).read_bytes())==h,n
 for row in host['rows']:assert not row['wait'];check(HERE/'capture-host'/(row['name']+'.stdout'),row);assert not (HERE/'capture-host'/(row['name']+'.stderr')).read_bytes()
 windows=read(HERE/'windows-results.json');audit=read(HERE/'instruction-audits.json');assert len(windows)==14 and len(audit['changed'])==4 and len(audit['unchanged'])==12;PEs=0
 for row in windows:
  assert not row['wait'] and not row['Windows_execution'];label=row['kind']+'-'+row['arch'];work=HERE/'windows'/label;built=read(work/'build-result.json');assert all(not c['returncode'] for c in built['commands'])
  for n,h in built['sources'].items():
   source=ROOT/n if (ROOT/n).is_file() else ROOT/'driver_reimplementation/native'/n;assert sha(source.read_bytes())==h,n
  for n,r in row['artifacts'].items():
   check(work/n,r);PEs+=1;assert ((work/n).read_bytes()==(HERE.parent/'indexed-frame/windows'/label/n).read_bytes())==(not n.endswith('.ds'))
 assert PEs==16 and all(not r['SSE_operands'] for r in audit['artifacts'] if r['arch']=='x86');assert {(r['kind'],r['unwind_records']) for r in audit['artifacts'] if r['arch']=='x64' and r['name'].endswith('.ds')}=={('unbound',29),('capture',97)}
 pi_dir=HERE/'pi-native';receipt=read(pi_dir/'ssh-result.json');assert receipt['ssh_wait']==0 and not receipt['ssh.stderr']['bytes']
 for n in ('stdout','stderr'):check(pi_dir/('ssh.'+n),receipt['ssh.'+n])
 pi=read(pi_dir/'result.json');wire=read(pi_dir/'ssh.stdout');pins=read(pi_dir/'source-pins.json');assert pi['source_pins']==wire['source_pins']==pins
 for n,h in pins.items():assert sha((ROOT/n).read_bytes())==sha((pi_dir/'sources'/n).read_bytes())==h,n
 assert pi['uid']==1000 and not pi['root_invocations'] and len(pi['commands'])==420 and len(pi['artifacts'])==4 and pi['shared_library_loaded'] and all(not c['wait'] and not c['stderr']['bytes'] for c in pi['commands'])
 assert (pi['bound_cases'],pi['indexed_configs'],pi['indexed_transfer_commands'],pi['indexed_frames'],pi['unit_groups'],pi['unit_builds'],pi['cap_cases'],pi['dib_cases'],pi['independent_images_decoded_after_retrieval'])==(396,51,153,306,8,2,147,64,204)
 for name in ('USB_opened','services_modified','documents_accessed','Windows_execution','VM_mutations','Windows_GDI_executed','driver_complete'):assert pi[name] is False
 for field,name,reference in [('cap_vectors','cap-vectors.output','original-cap-vectors.bin'),('dib_vectors','dib-vectors.output','original-dib-vectors.bin')]:assert (pi_dir/name).read_bytes()==base64.b64decode(wire[field],validate=True)==(HERE/reference).read_bytes()
 assert set(pi['captures'])==set(wire['captures'])=={r['name'] for r in host['rows']}
 for name,item in pi['captures'].items():
  path=pi_dir/'captures'/(name+'.bin');check(path,item);assert path.read_bytes()==base64.b64decode(wire['captures'][name]['data'],validate=True)==(HERE/'capture-host'/(name+'.stdout')).read_bytes();command=next(c for c in pi['commands'] if c['label']=='execute-bound-'+name);assert command['stdout']=={k:item[k] for k in ('bytes','sha256')}
 elves={}
 for name,item in pi['artifacts'].items():
  p=pi_dir/'binaries'/name;check(p,item);body=p.read_bytes();assert body==base64.b64decode(wire['artifacts'][name]['data'],validate=True) and body[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',body,18)[0]==40
  r=subprocess.run(['/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-readelf','-d',str(p)],capture_output=True,timeout=20);assert not r.returncode and not r.stderr;needed=[l.split('[')[1].split(']')[0] for l in r.stdout.decode().splitlines() if '(NEEDED)' in l];assert set(needed)<={'libc.so.6','libgcc_s.so.1'};elves[name]=dict(**item,needed=needed)
 d=read(HERE/'source-rebuild-result.json');check(ROOT/d['path'],d['archive']);assert (d['files'],d['isolated_tests'])==(106,57) and b'Ran 57 tests' in (HERE/'source-tests.stderr').read_bytes() and b'\nOK\n' in (HERE/'source-tests.stderr').read_bytes()
 with zipfile.ZipFile(ROOT/d['path']) as z:
  assert len(z.namelist())==106 and not any(n.lower().endswith(('.dll','.exe','.ds','.sys','.lib','.so','.dylib','.iso')) for n in z.namelist())
  for n,item in json.loads(z.read('SOURCE-PINS.json')).items():
   body=z.read(n);assert pin(body)==item and body==(HERE/'source-only-rebuild'/n).read_bytes()
   if n not in ('COPYING','BUILD.md','README.md'):assert body==(ROOT/n).read_bytes(),n
  assert z.read('BUILD.md')==(HERE/'BUILD.md').read_bytes()
 count=0
 for row in d['builds']:
  assert not row['wait'] and row['source_pins_match'] and row['PE_byte_identical']
  for n,item in row['artifacts'].items():check(HERE/'source-rebuild-builds'/(row['kind']+'-'+row['arch'])/n,item);count+=1
 assert count==16
 report=(HERE/'REPORT.md').read_text();assert d['archive']['sha256'] in report and '未完成' in report and '未初始化' in report and '51' in report
 current={n:sha((ROOT/n).read_bytes()) for n in sorted(set(prev)|set(base['new_sources']))};assert len(current)==559;(HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n');evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and p.name not in ('evidence-pins.json','final-check.json')};(HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
 result=dict(result='PASS-indexed-capture-edit-cache-three-transfers-and-four-pixel-capability-NOT-UI-SDK-Windows-physical-scan-or-driver-acceptance',previous_inputs=556,modified_inputs=changed,new_sources=base['new_sources'],current_inputs=559,evidence_pins=len(evidence),isolated_methods=57,source_archive=d['archive'],source_PE_rebuilds=16,changed_DS_files=4,prior_PE_files_unchanged=12,original_image_configs=51,original_cap_cases=147,original_DIB_cases=64,original_image_bytes=len(raw),original_image_sha256=ref['sha256'],host_transfer_commands=153,host_capture_frames=306,host_transfer_wire_bytes=2635092,host_independent_transfer_images=204,unit_groups=8,unit_independent_DIB_BMP_images=56,bound_synthetic_API_cases_per_build=396,Pi_commands=420,Pi_ssh_wait=0,Pi_ELFs=elves,Pi_full_transfer_streams_retrieved=153,Pi_independent_transfer_images=204,Pi_cap_and_DIB_vectors_match=True,indexed_capture_edit_cache_transfer_connected=True,system_colors_read_fresh_at_conversion=True,TWPT_PALETTE_supported=True,original_SDK_ABI=False,original_short_palette_uninitialized_cache_tail_equivalence=False,real_preview_UI_connected=False,full_SDK_ColorRes_and_Apply_executed=False,Windows_executions_this_stage=0,physical_scans_this_stage=0,USB_operations_this_stage=0,GDI_operations_this_stage=0,service_changes_this_stage=0,VM_mutations_this_stage=0,driver_complete=False);(HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('modified_inputs','Pi_ELFs')},indent=2))
if __name__=='__main__':main()
