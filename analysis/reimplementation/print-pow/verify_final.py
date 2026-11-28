"""Local evidence audit; no Pi communication, Windows execution or VM change."""
from pathlib import Path
import base64,hashlib,json,struct,zipfile
import pefile
ROOT=Path(__file__).resolve().parents[3];HERE=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
def sha(raw):return hashlib.sha256(raw).hexdigest()
def pin(raw):return dict(bytes=len(raw),sha256=sha(raw))
def check(path,p):assert pin(path.read_bytes())=={k:p[k] for k in ('bytes','sha256')},str(path)
def elf(raw):
    assert raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40
    h=struct.unpack_from('<16sHHIIIIIHHHHHH',raw);sections=[struct.unpack_from('<10I',raw,h[6]+i*h[11]) for i in range(h[12])]
    d=next(s for s in sections if s[1]==6);strings=sections[d[6]];text=raw[strings[4]:strings[4]+strings[5]];needed=[]
    for at in range(d[4],d[4]+d[5],d[9]):
        tag,value=struct.unpack_from('<II',raw,at)
        if tag==1:needed.append(text[value:text.index(0,value)].decode())
    assert set(needed)<={'libc.so.6','libgcc_s.so.1','libpthread.so.0','libatomic.so.1'}
    return needed
def main():
    previous=read(HERE/'previous-source-pins.json');baseline=read(HERE/'baseline.json');assert len(previous)==492
    modified=sorted(n for n,h in previous.items() if sha((ROOT/n).read_bytes())!=h);assert set(modified)==set(baseline['planned_changes']),modified
    for n in modified:assert sha((HERE/'before'/n).read_bytes())==previous[n]
    numeric=read(HERE/'numeric-validation.json');assert numeric['high_precision_vectors']==8120 and numeric['maximum_observed_ulp']==1
    assert numeric['original_gamma_tables']==33 and numeric['original_gamma_values']==48048 and numeric['original_special_value_cases']==281
    assert numeric['original_finite_differences']==21 and not numeric['physical_x87_execution'] and not numeric['hardware_FPU_status_compatible']
    vectors=read(HERE/'high-precision-vectors.json');assert len(vectors)==8120 and all(r['ulp']<=2 for r in vectors)
    assert len(read(HERE/'original-value-matrix.json'))==361 and len(read(HERE/'original-finite-differences.json'))==21
    gamma=read(HERE/'original-gamma-comparison.json');assert len(gamma)==33 and all(r['equal'] and not r['differences'] for r in gamma)
    upstream=read(HERE/'upstream.json');check(HERE/'upstream-e_pow.c',upstream)
    emulator=read(HERE/'emulator-numerical-limits.json');check(HERE/'unicorn-fpu-helper.c',emulator);assert 'log(fptemp) / log(2.0)' in emulator['function']
    original=read(HERE/'original-source.json');check(ROOT/original['path'],original)
    host=read(HERE/'host-full.json');assert host['wait']==0 and b'Ran 32 tests' in (HERE/'host-full.stderr').read_bytes() and b'\nOK\n' in (HERE/'host-full.stderr').read_bytes()
    for n,h in host['reference_hashes'].items():assert sha((ROOT/n).read_bytes())==h
    for directory in ('pi-native','pi-collection'):
        w=HERE/directory;r=read(w/'ssh-result.json');assert r['ssh_wait']==0
        for n in ('ssh.stdout','ssh.stderr'):check(w/n,r[n])
        assert not (w/'ssh.stderr').read_bytes() and sha((w/'remote.py').read_bytes())==read(w/'ssh-intent.json')['payload_sha256']
    pi=read(HERE/'pi-native/ssh.stdout');assert pi['result']=='PASS-real-ARMv6-numerical-and-shared-library-rendering'
    assert pi['uid']==1000 and pi['loaded_actual_shared_library'] and pi['vector_pairs']==7581 and pi['vector_executions']==2 and pi['python_tests']==27
    assert len(pi['commands'])==10 and all(row['wait']==0 and row['stderr']['bytes']==0 for row in pi['commands'])
    assert not any(pi[n] for n in ('root_invocations','USB_opened','services_modified','documents_accessed','Windows_execution','driver_complete'))
    assert sha((HERE/'pi-native/vectors.expected').read_bytes())==pi['vector_output_sha256']
    assert len((HERE/'pi-native/vectors.input').read_bytes())==7581*16
    for row in pi['commands']:
        if row['label'].startswith('vectors-'):assert row['stdout']['sha256']==pi['vector_output_sha256'] and row['stdout']['bytes']==7581*16
    sources=read(HERE/'pi-native/source-pins.json');assert sources==pi['source_pins']
    for n,h in sources.items():assert sha((ROOT/n).read_bytes())==h==sha((HERE/'pi-native/sources'/n).read_bytes())
    collection=read(HERE/'pi-collection/ssh.stdout');assert collection['result']=='read-only-three-owned-math-ELFs' and collection['executions']==0
    assert set(collection['files'])==set(pi['artifacts'])
    elf_output=HERE/'pi-ELF-evidence';elf_output.mkdir(mode=0o700,exist_ok=True);needed={}
    for n,p in collection['files'].items():
        raw=base64.b64decode(p['base64'],validate=True);assert pin(raw)==pi['artifacts'][n];needed[n]=elf(raw);path=elf_output/n
        if path.exists():assert path.read_bytes()==raw
        else:path.write_bytes(raw)
        path.chmod(0o600)
    audits=read(HERE/'pe-audits.json')
    for row in read(HERE/'windows-final-results.json'):
        assert row['wait']==0 and not row['stderr'];work=HERE/'windows-final'/row['arch'];build=read(work/'build-result.json')
        assert all(r['wait']==0 for r in build['commands']) and build['Windows_executions']==0 and not build['original_CIpow_ABI'] and not build['original_FPU_environment']
        for n,h in build['sources'].items():
            current=ROOT/n if (ROOT/n).is_file() else ROOT/'driver_reimplementation/native'/n
            assert sha(current.read_bytes())==h==sha((work/n).read_bytes())
        for n,p in build['artifacts'].items():
            check(work/n,p);check(work/n,audits[row['arch']][n]);pe=pefile.PE(data=(work/n).read_bytes())
            assert pe.FILE_HEADER.Machine==(0x14c if row['arch']=='x86' else 0x8664)
            if n.endswith('.dll'):assert not getattr(pe,'DIRECTORY_ENTRY_IMPORT',[]) and {e.name.decode():e.ordinal for e in pe.DIRECTORY_ENTRY_EXPORT.symbols}=={'npm_power':1,'npm_gamma':2}
    delivery=read(HERE/'source-rebuild-result.json');assert delivery['files']==23 and delivery['isolated_tests']==29 and delivery['Windows_executions']==0
    check(ROOT/delivery['path'],delivery['archive'])
    assert b'Ran 29 tests' in (HERE/'source-tests.stderr').read_bytes() and b'\nOK\n' in (HERE/'source-tests.stderr').read_bytes()
    with zipfile.ZipFile(ROOT/delivery['path']) as z:
        assert len(z.namelist())==23 and not any(n.lower().endswith(('.dll','.exe','.sys','.lib','.so','.dylib','.iso')) for n in z.namelist())
        for n,p in json.loads(z.read('SOURCE-PINS.json')).items():
            raw=z.read(n);assert pin(raw)==p and raw==(HERE/'source-only-rebuild'/n).read_bytes()
            if n not in ('README.md','BUILD.md'):assert raw==(ROOT/n).read_bytes()
    for row in delivery['build_groups']:
        assert row['wait']==0 and row['source_pins_match'] and row['PE_byte_identical']
        for n,p in row['artifacts'].items():check(HERE/'source-rebuild-builds'/row['arch']/n,p)
    media=read(HERE/'probe-media-v5-image.json');check(ROOT/media['path'],media)
    assert media['cases']==39 and media['files']==126 and not media['mounted_in_VM'] and not media['executed_cases']
    for n,p in read(HERE/'probe-media-v5-inputs.json').items():check(ROOT/'toolchain/windows-driver-lab/probe-media-v5'/n,p)
    old_media=read(ROOT/'analysis/reimplementation/language-monitor-launch/probe-media-v4-image.json');check(ROOT/old_media['path'],old_media)
    report=(HERE/'REPORT.md').read_text();assert delivery['archive']['sha256'] in report and media['sha256'] in report and '21' in report
    current={n:sha((ROOT/n).read_bytes()) for n in sorted(set(previous)|set(baseline['new_sources']))};assert len(current)==502
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and p.name not in ('evidence-pins.json','final-check.json')}
    (HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
    result=dict(result='PASS-print-numeric-and-explicit-gamma-integration-NOT-P03-or-full-driver-acceptance',previous_inputs=492,unchanged_inputs=492-len(modified),modified_inputs=modified,new_sources=baseline['new_sources'],current_inputs=502,host_methods=32,high_precision_vectors=8120,maximum_observed_ulp=1,emulated_gamma_tables=33,emulated_gamma_values=48048,emulated_special_value_cases=281,emulated_finite_differences=21,emulator_finite_precision_oracle=False,Pi_vector_pairs=7581,Pi_vector_runs=2,Pi_Python_tests=27,actual_Pi_so_loaded=True,Pi_ELFs_collected=3,ELF_needed=needed,PE_files=4,source_only_PE_rebuilds=4,isolated_source_tests=29,source_archive=delivery['archive'],Windows_probe_cases_queued=39,Windows_executions=0,USB_operations_this_stage=0,service_changes_this_stage=0,original_CIpow_ABI=False,original_FPU_environment=False,physical_gamma_output=False,driver_complete=False)
    (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
