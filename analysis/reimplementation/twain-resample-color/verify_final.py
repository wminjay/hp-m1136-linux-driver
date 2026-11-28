"""Verify the actual new color pipeline, collected Pi and source-only bundle."""
from pathlib import Path
import base64,hashlib,json,struct,subprocess,zipfile
import pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def sha(raw):return hashlib.sha256(raw).hexdigest()
def pin(raw):return dict(bytes=len(raw),sha256=sha(raw))
def check(path,item):assert pin(path.read_bytes())=={n:item[n] for n in ('bytes','sha256')},str(path)
def main():
    previous=read(HERE/'previous-source-pins.json');baseline=read(HERE/'baseline.json');assert len(previous)==517
    modified=[]
    for name,digest in previous.items():
        if sha((ROOT/name).read_bytes())!=digest:
            assert name in baseline['planned_changes'] and sha((HERE/'before'/name).read_bytes())==digest,name
            modified.append(name)
    assert len(modified)==7 and set(modified)==set(baseline['planned_changes']) and len(baseline['new_sources'])==4
    src=read(HERE/'original-source.json');check(ROOT/src['path'],src)
    ref=read(HERE/'original-reference-results.json');assert ref['result']=='PASS-acquired-conversion-mode1-dither-and-three-format-enlargement'
    assert ref['counts']==dict(conversion_calls=288,conversion_bytes=20180,dither_rows=275,dither_pixels=7550,scan_frames=180,scan_pixels=117369)
    for name,digest in ref['source_pins'].items():assert sha((ROOT/name).read_bytes())==digest,name
    for name in ('actual_converter_dither_code_executed','allocator_and_bitmap_storage_substituted','linear_gray_palette_detection_substituted','fixed_black_white_palette_supplied','TLS_supplied'):assert ref[name] is True
    assert not ref['Windows_execution'] and not ref['physical_scan']
    vectors={}
    for name,item in ref['vectors'].items():
        p=HERE/('original-'+name+'-vectors.bin');check(p,item);vectors[name]=p.read_bytes()
    cases={name:read(HERE/(name+'-cases.json')) for name in ('conversion','dither','scan')};assert len(cases['conversion'])==144 and sum(len(c['rows']) for c in cases['dither'])==275 and len(cases['scan'])==180
    assert {p:sum(c['pixel']==p for c in cases['scan']) for p in (0,1,2)}=={0:60,1:60,2:60}
    stderr=(HERE/'host-final.stderr').read_bytes();assert b'Ran 6 tests' in stderr and b'\nOK\n' in stderr
    cpu=read(HERE/'windows-CPU-results.json');assert cpu['result']=='PASS-independent-x86-x64-three-format-CPU-and-layout' and len(cpu['builds'])==2
    assert not cpu['Windows_execution'] and not cpu['physical_scan']
    for item in cpu['builds']:
        path=HERE/item['path'];check(path,item);pe=pefile.PE(data=path.read_bytes());assert not getattr(pe,'DIRECTORY_ENTRY_IMPORT',[]) and hex(pe.FILE_HEADER.Machine)==item['machine']
        assert len(pe.DIRECTORY_ENTRY_EXPORT.symbols)==14 and item['frames']==180 and item['vector_sha256']==sha(vectors['scan']) and item['CPU_emulation'] and not item['Windows_execution']
        assert (HERE/('windows-'+item['arch']+'-CPU-vectors.bin')).read_bytes()==vectors['scan']
        if item['arch']=='x64':assert len(pe.DIRECTORY_ENTRY_EXCEPTION)==item['unwind_records']==15
    audits=read(HERE/'instruction-audits.json');assert len(audits)==2 and next(r for r in audits if r['arch']=='x86')['SSE_operands']==0
    for row in read(HERE/'windows-results.json'):
        assert not row['wait'];built=read(HERE/'windows'/row['arch']/'build-result.json');assert built['pe_executions']==0 and built['capture_connected'] is False and not built['original_SDK_ABI']
        assert all(not r['returncode'] for r in built['commands'])
        for name,digest in built['sources'].items():assert sha((ROOT/'driver_reimplementation/native'/name).read_bytes())==digest,name
        if row['arch']=='x86':assert '-mno-sse' in built['commands'][0]['args'] and '-mno-sse2' in built['commands'][0]['args']
    receipt=read(HERE/'pi-native/ssh-result.json');assert receipt['ssh_wait']==0 and receipt['ssh.stderr']['bytes']==0
    for name in ('stdout','stderr'):check(HERE/'pi-native'/('ssh.'+name),receipt['ssh.'+name])
    pi=read(HERE/'pi-native/result.json');raw_pi=read(HERE/'pi-native/ssh.stdout');pins=read(HERE/'pi-native/source-pins.json');assert pins==pi['source_pins']==raw_pi['source_pins']
    for name,digest in pins.items():assert sha((ROOT/name).read_bytes())==sha((HERE/'pi-native/sources'/name).read_bytes())==digest,name
    assert pi['uid']==1000 and not pi['root_invocations'] and len(pi['commands'])==7 and len(pi['artifacts'])==4
    assert all(not r['wait'] and not r['stderr']['bytes'] for r in pi['commands'])
    assert pi['shared_library_loaded'] and (pi['conversion_cases'],pi['conversion_inplace_cases'],pi['dither_rows'],pi['scan_frames'])==(144,144,275,180)
    for name,raw in vectors.items():
        assert (HERE/'pi-native'/(name+'-vectors.output')).read_bytes()==raw==base64.b64decode(raw_pi['vectors'][name]['data'],validate=True)
        assert pi['vectors'][name]==pin(raw)
    for name in ('USB_opened','services_modified','documents_accessed','Windows_execution','driver_complete'):assert pi[name] is False
    elves={}
    for name,item in pi['artifacts'].items():
        path=HERE/'pi-native/binaries'/name;raw=path.read_bytes();assert pin(raw)==item and raw==base64.b64decode(raw_pi['artifacts'][name]['data'],validate=True)
        assert raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40
        r=subprocess.run(['/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-readelf','-d',str(path)],capture_output=True,timeout=20);assert not r.returncode and not r.stderr
        needed=[line.split('[')[1].split(']')[0] for line in r.stdout.decode().splitlines() if '(NEEDED)' in line];assert set(needed)<={'libc.so.6','libgcc_s.so.1'}
        elves[name]=dict(**item,needed=needed)
    delivery=read(HERE/'source-rebuild-result.json');assert (delivery['files'],delivery['isolated_tests'],delivery['new_numeric_DLLs'],delivery['prior_PE_files_unchanged'])==(68,34,2,6)
    check(ROOT/delivery['path'],delivery['archive']);assert not delivery['capture_connected'] and delivery['Windows_executions']==delivery['physical_scans']==0
    stderr=(HERE/'source-tests.stderr').read_bytes();assert b'Ran 34 tests' in stderr and b'\nOK\n' in stderr
    with zipfile.ZipFile(ROOT/delivery['path']) as z:
        assert len(z.namelist())==68 and not any(n.lower().endswith(('.dll','.exe','.ds','.sys','.lib','.so','.dylib','.iso')) for n in z.namelist())
        for name,item in json.loads(z.read('SOURCE-PINS.json')).items():
            raw=z.read(name);assert pin(raw)==item and raw==(HERE/'source-only-rebuild'/name).read_bytes()
            if name not in ('COPYING','BUILD.md','README.md'):assert raw==(ROOT/name).read_bytes(),name
    artifacts=0
    for row in delivery['builds']:
        assert not row['wait'] and row['source_pins_match'] and row['PE_byte_identical']
        for name,item in row['artifacts'].items():check(HERE/'source-rebuild-builds'/(row['kind']+'-'+row['arch'])/name,item);artifacts+=1
    assert artifacts==8
    report=(HERE/'REPORT.md').read_text();assert delivery['archive']['sha256'] in report and '275' in report and '180' in report and '尚未接入' in report and '144' in report
    current={n:sha((ROOT/n).read_bytes()) for n in sorted(set(previous)|set(baseline['new_sources']))};assert len(current)==521
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and p.name not in ('evidence-pins.json','final-check.json')}
    (HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
    result=dict(result='PASS-three-format-enlargement-component-NOT-high-DPI-capture-or-full-driver-acceptance',previous_inputs=517,unchanged_inputs=510,modified_inputs=modified,new_sources=baseline['new_sources'],current_inputs=521,host_methods=6,new_decoded_BMP_images=27,prior_raw_decoded_BMP_images=24,original_direct_conversion_vectors=144,independent_conversion_calls=288,original_stateful_dither_rows=275,original_scan_frames=180,Pi_commands=7,Pi_shared_library_loaded=True,Pi_three_vector_files_retrieved_match=True,Pi_ssh_wait=0,Pi_ELFs=elves,new_numeric_PE_files=2,own_x86_x64_CPU_scan_frames=360,x86_SSE_operands=0,source_only_PE_rebuilds=8,prior_PE_files_unchanged=6,isolated_source_methods=34,source_archive=delivery['archive'],evidence_pins=len(evidence),fixed_palette_mode1_three_format_enlargement_matched=True,capture_connected=False,high_DPI_negotiation_changed=False,Windows_executions=0,physical_scans_this_stage=0,USB_operations_this_stage=0,service_changes_this_stage=0,VM_mutations_this_stage=0,driver_complete=False)
    (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
