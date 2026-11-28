"""Pin the new kernel, source-only rebuild, actual Pi and CPU evidence."""
from pathlib import Path
import base64,hashlib,json,struct,subprocess,zipfile
import pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def sha(raw):return hashlib.sha256(raw).hexdigest()
def pin(raw):return dict(bytes=len(raw),sha256=sha(raw))
def check(path,item):assert pin(path.read_bytes())=={n:item[n] for n in ('bytes','sha256')},str(path)
def main():
    previous=read(HERE/'previous-source-pins.json');baseline=read(HERE/'baseline.json');assert len(previous)==512
    modified=[]
    for name,digest in previous.items():
        if sha((ROOT/name).read_bytes())!=digest:
            assert name in baseline['planned_changes'] and sha((HERE/'before'/name).read_bytes())==digest,name
            modified.append(name)
    assert set(modified)=={'GOAL.md','driver_reimplementation/README.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md'}
    assert len(baseline['new_sources'])==5
    src=read(HERE/'original-source.json');check(ROOT/src['path'],src)
    ref=read(HERE/'original-reference-results.json');assert ref['result']=='PASS-acquired-spline-vertical-and-RGB-enlargement'
    assert ref['counts']==dict(rows=394,row_pixels=60712,row_coefficient_values=13460,vertical_cases=1008,vertical_pixels=10248,RGB_frames=60,RGB_pixels=39123)
    for name,digest in ref['source_pins'].items():assert sha((ROOT/name).read_bytes())==digest
    assert ref['original_allocator_executed'] is False and ref['Windows_execution'] is False and ref['physical_scan'] is False
    rows=(HERE/'original-row-vectors.bin').read_bytes();images=(HERE/'original-RGB-vectors.bin').read_bytes()
    assert (len(rows),sha(rows))==(114552,ref['row_vector_sha256']) and (len(images),sha(images))==(117369,ref['RGB_vector_sha256'])
    stderr=(HERE/'host-final.stderr').read_bytes();assert b'Ran 3 tests' in stderr and b'\nOK\n' in stderr
    cpu=read(HERE/'windows-CPU-results.json');assert cpu['result']=='PASS-independent-x86-x64-pure-math-CPU-and-layout' and len(cpu['builds'])==2
    assert not cpu['Windows_execution'] and not cpu['physical_scan']
    for item in cpu['builds']:
        path=HERE/item['path'];check(path,item);pe=pefile.PE(data=path.read_bytes())
        assert not getattr(pe,'DIRECTORY_ENTRY_IMPORT',[]) and hex(pe.FILE_HEADER.Machine)==item['machine']
        assert item['frames']==60 and item['vector_sha256']==sha(images) and item['CPU_emulation'] and not item['Windows_execution']
        assert (HERE/('windows-'+item['arch']+'-CPU-vectors.bin')).read_bytes()==images
        if item['arch']=='x64':assert len(pe.DIRECTORY_ENTRY_EXCEPTION)==item['unwind_records']==7
    audits=read(HERE/'instruction-audits.json');assert len(audits)==2
    assert next(r for r in audits if r['arch']=='x86')['SSE_operands']==0
    for row in read(HERE/'windows-results.json'):
        assert not row['wait'];built=read(HERE/'windows'/row['arch']/'build-result.json');assert built['pe_executions']==0 and built['capture_connected'] is False and not built['original_SDK_ABI']
        assert all(not r['returncode'] for r in built['commands'])
        for name,digest in built['sources'].items():assert sha((ROOT/'driver_reimplementation/native'/name).read_bytes())==digest
        if row['arch']=='x86':assert '-mno-sse' in built['commands'][0]['args'] and '-mno-sse2' in built['commands'][0]['args']
    receipt=read(HERE/'pi-native/ssh-result.json');assert receipt['ssh_wait']==0 and receipt['ssh.stderr']['bytes']==0
    for name in ('stdout','stderr'):check(HERE/'pi-native'/('ssh.'+name),receipt['ssh.'+name])
    pi=read(HERE/'pi-native/result.json');raw_pi=read(HERE/'pi-native/ssh.stdout');pins=read(HERE/'pi-native/source-pins.json');assert pins==pi['source_pins']==raw_pi['source_pins']
    for name,digest in pins.items():assert sha((ROOT/name).read_bytes())==sha((HERE/'pi-native/sources'/name).read_bytes())==digest
    assert pi['uid']==1000 and not pi['root_invocations'] and len(pi['commands'])==5 and len(pi['artifacts'])==3
    assert all(not r['wait'] and not r['stderr']['bytes'] for r in pi['commands'])
    assert pi['shared_library_loaded'] and pi['row_cases']==394 and pi['RGB_images']==60
    assert (HERE/'pi-native/row-vectors.output').read_bytes()==rows==base64.b64decode(raw_pi['row_vectors'],validate=True)
    assert (HERE/'pi-native/RGB-vectors.output').read_bytes()==images==base64.b64decode(raw_pi['RGB_vectors'],validate=True)
    for name in ('USB_opened','services_modified','documents_accessed','Windows_execution','driver_complete'):assert pi[name] is False
    elves={}
    for name,item in pi['artifacts'].items():
        path=HERE/'pi-native/binaries'/name;raw=path.read_bytes();assert pin(raw)==item and raw==base64.b64decode(raw_pi['artifacts'][name]['data'],validate=True)
        assert raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40
        r=subprocess.run(['/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-readelf','-d',str(path)],capture_output=True,timeout=20);assert not r.returncode and not r.stderr
        needed=[line.split('[')[1].split(']')[0] for line in r.stdout.decode().splitlines() if '(NEEDED)' in line];assert set(needed)<={'libc.so.6','libgcc_s.so.1'}
        elves[name]=dict(**item,needed=needed)
    delivery=read(HERE/'source-rebuild-result.json');assert (delivery['files'],delivery['isolated_tests'],delivery['new_numeric_DLLs'],delivery['prior_PE_files_unchanged'])==(64,31,2,6)
    check(ROOT/delivery['path'],delivery['archive']);assert not delivery['capture_connected'] and delivery['Windows_executions']==delivery['physical_scans']==0
    stderr=(HERE/'source-tests.stderr').read_bytes();assert b'Ran 31 tests' in stderr and b'\nOK\n' in stderr
    with zipfile.ZipFile(ROOT/delivery['path']) as z:
        assert len(z.namelist())==64 and not any(n.lower().endswith(('.dll','.exe','.ds','.sys','.lib','.so','.dylib','.iso')) for n in z.namelist())
        for name,item in json.loads(z.read('SOURCE-PINS.json')).items():
            raw=z.read(name);assert pin(raw)==item and raw==(HERE/'source-only-rebuild'/name).read_bytes()
            if name not in ('COPYING','BUILD.md','README.md'):assert raw==(ROOT/name).read_bytes(),name
    artifacts=0
    for row in delivery['builds']:
        assert not row['wait'] and row['source_pins_match'] and row['PE_byte_identical']
        for name,item in row['artifacts'].items():check(HERE/'source-rebuild-builds'/(row['kind']+'-'+row['arch'])/name,item);artifacts+=1
    assert artifacts==8
    report=(HERE/'REPORT.md').read_text();assert delivery['archive']['sha256'] in report and '1,008' in report and '394' in report and '尚未接入' in report
    current={n:sha((ROOT/n).read_bytes()) for n in sorted(set(previous)|set(baseline['new_sources']))};assert len(current)==517
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and p.name not in ('evidence-pins.json','final-check.json')}
    (HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
    result=dict(result='PASS-cubic-kernel-component-NOT-high-DPI-capture-or-full-driver-acceptance',previous_inputs=512,unchanged_inputs=509,modified_inputs=modified,new_sources=baseline['new_sources'],current_inputs=517,host_methods=3,decoded_BMP_images=24,original_counts=ref['counts'],Pi_commands=5,Pi_shared_library_loaded=True,Pi_vector_files_retrieved_match=True,Pi_ssh_wait=0,Pi_ELFs=elves,new_numeric_PE_files=2,own_x86_x64_CPU_RGB_images=120,x86_SSE_operands=0,source_only_PE_rebuilds=8,prior_PE_files_unchanged=6,isolated_source_methods=31,source_archive=delivery['archive'],evidence_pins=len(evidence),original_Gray_BW_conversion_complete=False,capture_connected=False,high_DPI_negotiation_changed=False,Windows_executions=0,physical_scans_this_stage=0,USB_operations_this_stage=0,service_changes_this_stage=0,VM_mutations_this_stage=0,driver_complete=False)
    (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
