"""Verify this increment's source, Pi, original-reference and delivery evidence."""
from pathlib import Path
import base64,hashlib,json,struct,subprocess,zipfile
import pefile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def sha(raw):return hashlib.sha256(raw).hexdigest()
def pin(raw):return dict(bytes=len(raw),sha256=sha(raw))
def check(p,item):assert pin(p.read_bytes())=={n:item[n] for n in ('bytes','sha256')},str(p)
def main():
    baseline=read(HERE/'baseline.json');previous=read(HERE/'previous-source-pins.json');assert len(previous)==510
    modified=[]
    for name,digest in previous.items():
        if sha((ROOT/name).read_bytes())!=digest:
            assert name in baseline['planned_changes'] and sha((HERE/'before'/name).read_bytes())==digest,name
            modified.append(name)
    assert set(modified)==set(baseline['planned_changes']) and len(modified)==15
    assert len(baseline['new_sources'])==2
    source=read(HERE/'original-source.json');check(ROOT/source['path'],source)
    host=read(HERE/'host-final.json');assert host['wait']==0
    stderr=(HERE/'host-final.stderr').read_bytes();assert b'Ran 26 tests' in stderr and b'\nOK\n' in stderr
    ref=read(HERE/'original-reference-results.json');assert ref['result']=='PASS-acquired-capability-state-and-supported-projection'
    assert (ref['sessions'],ref['operations'],ref['projected_containers'],ref['bytes'])==(153,4284,525,445536)
    assert ref['original_SET_and_RESET_executed'] and not ref['original_allocators_executed'] and not ref['Windows_execution'] and not ref['physical_scan']
    core=(HERE/'core-vectors.bin').read_bytes();assert len(core)==445536 and sha(core)==ref['core_sha256'] and core==(HERE/'original-projected-vectors.bin').read_bytes()
    original=(HERE/'original-raw-vectors.bin').read_bytes();assert len(original)==len(core) and sha(original)==ref['original_raw_sha256']
    assert sum(core[i:i+104]!=original[i:i+104] for i in range(0,len(core),104))==525
    receipt=read(HERE/'pi-native/ssh-result.json');assert receipt['ssh_wait']==0 and receipt['ssh.stderr']['bytes']==0
    for name in ('stdout','stderr'):check(HERE/'pi-native'/('ssh.'+name),receipt['ssh.'+name])
    pi=read(HERE/'pi-native/result.json');raw_pi=read(HERE/'pi-native/ssh.stdout');pins=read(HERE/'pi-native/source-pins.json')
    assert pins==pi['source_pins']==raw_pi['source_pins']
    for name,digest in pins.items():assert sha((ROOT/name).read_bytes())==sha((HERE/'pi-native/sources'/name).read_bytes())==digest,name
    assert pi['uid']==1000 and pi['root_invocations']==0 and len(pi['commands'])==42 and len(pi['artifacts'])==7
    assert all(row['wait']==0 and row['stderr']['bytes']==0 for row in pi['commands'])
    assert pi['shared_library_loaded'] and pi['sessions']==153 and pi['operations']==4284 and pi['vector_sha256']==ref['core_sha256']
    assert (HERE/'pi-native/capability-vectors.output').read_bytes()==core==base64.b64decode(raw_pi['vectors'],validate=True)
    for name in ('USB_opened','services_modified','documents_accessed','Windows_execution','driver_complete'):assert pi[name] is False
    elf_audits={}
    for name,item in pi['artifacts'].items():
        path=HERE/'pi-native/binaries'/name;raw=path.read_bytes();assert raw==base64.b64decode(raw_pi['artifacts'][name]['data'],validate=True) and pin(raw)==item
        assert raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40
        r=subprocess.run(['/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-readelf','-d',str(path)],capture_output=True,timeout=20);assert not r.returncode and not r.stderr
        needed=[s.split('[')[1].split(']')[0] for s in r.stdout.decode().splitlines() if '(NEEDED)' in s]
        assert 'libc.so.6' in needed and set(needed)<={'libc.so.6','libgcc_s.so.1'}
        elf_audits[name]=dict(**item,needed=needed)
    pes=read(HERE/'pe-audits.json');assert len(pes)==6
    for item in pes:
        path=HERE/item['path'];check(path,item);pe=pefile.PE(data=path.read_bytes())
        assert item['machine']==hex(pe.FILE_HEADER.Machine) and not item['executed']
        if pe.FILE_HEADER.Machine==0x8664:assert len(pe.DIRECTORY_ENTRY_EXCEPTION)==item['unwind_records']>0
    for row in read(HERE/'windows-results.json'):
        assert row['wait']==0;built=read(HERE/'windows'/(row['kind']+'-'+row['arch'])/'build-result.json')
        assert built['pe_executions']==0 and built['driver_complete'] is False and all(r['returncode']==0 for r in built['commands'])
        for name,digest in built['sources'].items():
            path=ROOT/name if (ROOT/name).is_file() else ROOT/'driver_reimplementation/native'/name
            assert sha(path.read_bytes())==digest,name
    delivery=read(HERE/'source-rebuild-result.json');assert (delivery['files'],delivery['isolated_tests'])==(59,28)
    assert delivery['Windows_executions']==delivery['physical_scans']==0;check(ROOT/delivery['path'],delivery['archive'])
    stderr=(HERE/'source-tests.stderr').read_bytes();assert b'Ran 28 tests' in stderr and b'\nOK\n' in stderr
    with zipfile.ZipFile(ROOT/delivery['path']) as archive:
        assert len(archive.namelist())==59 and not any(n.lower().endswith(('.dll','.exe','.sys','.ds','.so','.dylib','.iso','.lib')) for n in archive.namelist())
        for name,item in json.loads(archive.read('SOURCE-PINS.json')).items():
            raw=archive.read(name);assert pin(raw)==item and raw==(HERE/'source-only-rebuild'/name).read_bytes()
            if name not in ('README.md','BUILD.md','COPYING'):assert raw==(ROOT/name).read_bytes(),name
    for row in delivery['builds']:
        assert row['wait']==0 and row['source_pins_match'] and row['PE_byte_identical']
        for name,item in row['artifacts'].items():check(HERE/'source-rebuild-builds'/(row['kind']+'-'+row['arch'])/name,item)
    report=(HERE/'REPORT.md').read_text();assert delivery['archive']['sha256'] in report and '4,284' in report and '525' in report
    current={name:sha((ROOT/name).read_bytes()) for name in sorted(set(previous)|set(baseline['new_sources']))};assert len(current)==512
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and p.name not in ('evidence-pins.json','final-check.json')}
    (HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
    result=dict(result='PASS-TWAIN-capability-increment-NOT-S06-or-full-driver-acceptance',previous_inputs=510,unchanged_inputs=495,modified_inputs=modified,new_sources=baseline['new_sources'],current_inputs=512,host_methods=26,original_sessions=153,original_operations=4284,subset_projected_containers=525,Pi_commands=42,Pi_shared_library_loaded=True,Pi_vectors_retrieved_byte_identical=True,Pi_ssh_wait=receipt['ssh_wait'],Pi_ELFs=elf_audits,Windows_PE_files=6,source_only_PE_rebuilds=6,isolated_source_methods=28,source_archive=delivery['archive'],evidence_pins=len(evidence),Windows_executions=0,physical_scans_this_stage=0,USB_operations_this_stage=0,service_changes_this_stage=0,VM_mutations_this_stage=0,driver_complete=False)
    (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
