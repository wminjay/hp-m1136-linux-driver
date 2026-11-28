"""Check EndDoc increment sources, evidence and four source-only PE rebuilds."""
from pathlib import Path
import ast,difflib,hashlib,json,re,zipfile
import pefile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
DOCS={'GOAL.md','driver_reimplementation/README.md','driver_reimplementation/native/README.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md'}
CORE={'driver_reimplementation/native/language_monitor_stream.c'}
NEW={'driver_reimplementation/native/language_monitor_end.h','driver_reimplementation/native/language_monitor_end.c','test_language_monitor_end.c','test_language_monitor_end.py','test_language_monitor_end_windows.c','tools/build_language_monitor_end_win32.py','tools/language_monitor_end_pi_validate.py','tools/language_monitor_end_pi_validate_remote.py'}
STAGE={'analysis/reimplementation/language-monitor-end/'+n for n in ('audit.py','delivery.py','verify_final.py','BUILD.md')}
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def main():
    previous=read(HERE/'previous-source-pins.json');assert len(previous)==252
    changed={n for n,h in previous.items() if sha((ROOT/n).read_bytes())!=h};assert changed==DOCS|CORE,changed
    diff=''.join(''.join(difflib.unified_diff((HERE/'before'/n).read_text().splitlines(keepends=True),(ROOT/n).read_text().splitlines(keepends=True),fromfile='before/'+n,tofile='current/'+n)) for n in sorted(changed));(HERE/'existing-source-changes.diff').write_text(diff)
    host=read(HERE/'host-final-result.json');assert host['wait']==0 and 'Ran 8 tests' in host['stderr'] and host['stderr'].rstrip().endswith('OK')
    original=read(HERE/'original-contract.json');assert original['original_executions']==0 and original['code_blocks']==24 and len(original['originals'])==2
    expected={'x86':'f6ada9fbe1a9b09c833dbc9e8fc26eaf5e468fca8c999126fc1c6581d694983f','x64':'45b4c7342154213e5b6664c6bdd9b98cdc8572e50c4bbf21d929decf88ba7287'}
    for r in original['originals']:
        data=(ROOT/r['path']).read_bytes();assert len(data)==r['bytes'] and sha(data)==r['sha256']==expected[r['arch']];pe=pefile.PE(data=data)
        for f in r['functions']:
            assert sha(pe.get_data(f['rva'],f['bytes']))==f['sha256']
            for line in (HERE/f['disassembly']).read_text().splitlines():
                address,raw,*_=line.split('\t');b=bytes.fromhex(raw);assert pe.get_data(int(address,16)-pe.OPTIONAL_HEADER.ImageBase,len(b))==b
        for s in r['strings']:
            b=bytes.fromhex(s['bytes']);assert pe.get_data(s['rva'],len(b))==b and data[s['file_offset']:s['file_offset']+len(b)]==b
        for s in r['constants']:
            b=bytes.fromhex(s['bytes']);assert pe.get_data(s['rva'],len(b))==b and pe.get_string_at_rva(s['name_rva']).decode()==s['name']
        assert len(r['constants'])==(16 if r['arch']=='x64' else 0)
    reference=read(HERE/'windows-reference.json');assert reference['constants']==dict(JOB_STATUS_DELETING=4,JOB_STATUS_OFFLINE=32,JOB_CONTROL_SENT_TO_PRINTER=6,JOB_CONTROL_LAST_PAGE_EJECTED=7)
    pi=read(HERE/'pi-summary.json');assert (pi['ssh_wait'],pi['commands'],pi['end_scenarios'],pi['stream_scenarios'],pi['base_scenarios'],pi['PJL_vectors'],pi['EOJ_vectors'],pi['source_files'])==(0,177,70,53,49,1600,1600,14)
    for n in ('usb_opened','services_modified','queue_modified','physical_printing','original_monitor_exports','upper_factory','status_workers','default_lifecycle_services','driver_complete'):assert not pi[n],n
    assert pi['root_invocations']==pi['pe_executions']==0 and pi['PJL_startup'] and pi['upper_EndDoc_core']
    directory=ROOT/pi['evidence'];remote=read(directory/'ssh.stdout');receipt=read(directory/'ssh-result.json');assert len(remote['commands'])==177 and all(c['wait']==0 for c in remote['commands'])
    for n in ('ssh.stdout','ssh.stderr'):
        b=(directory/n).read_bytes();assert receipt[n]==dict(bytes=len(b),sha256=sha(b))
    pins=read(directory/'source-pins.json');assert pins==remote['source_pins']
    vector_hashes={'vectors.bin':'26c8f9c6f5495d8705fac13b297ab02c54e54588c1161857a8383d593a69331c','end-vectors.bin':'985619e0bfb26a895a9f013573665e137a643504cd27f3637f7ec3ed24af95bc'}
    for n,h in pins.items():
        b=(directory/'sources'/n).read_bytes();assert sha(b)==h
        if n in vector_hashes:assert h==vector_hashes[n]
        else:assert (ROOT/n).read_bytes()==b
    for n,h in read(directory/'validation-input-pins.json').items():assert sha((ROOT/n).read_bytes())==h,n
    assert (directory/'remote.py').read_bytes().endswith((ROOT/'tools/language_monitor_end_pi_validate_remote.py').read_bytes())
    audit=read(HERE/'windows-audit.json');assert len(audit['artifacts'])==4 and sum(r['unwind_entries'] for r in audit['artifacts'])==47
    for r in audit['artifacts']:
        blob=(HERE/('windows-'+r['arch'])/r['name']).read_bytes();assert len(blob)==r['bytes'] and sha(blob)==r['sha256'];dll=r['name'].endswith('.dll')
        assert sum(map(len,r['imports'].values()))==(8 if dll else 7) and len(r['exports'])==(14 if dll else 0)
        if r['arch']=='x64':assert len(r['coverage'])==r['x64_initial_targets']==(27 if dll else 13)
        build=read(HERE/('windows-'+r['arch'])/'build-result.json');assert all(c['wait']==0 for c in build['commands'])
        for n,h in build['sources'].items():
            p=ROOT/n if n.startswith('test_') else ROOT/'driver_reimplementation/native'/n;assert sha(p.read_bytes())==h
    package=read(HERE/'package-result.json');archive=ROOT/package['path'];assert sha(archive.read_bytes())==package['sha256'] and archive.stat().st_size==package['bytes']
    rebuilt=read(HERE/'source-only-rebuild/result.json');assert rebuilt['archive_sha256']==package['sha256'] and len(rebuilt['artifacts'])==4 and rebuilt['host_checks']==8
    assert all(c['wait']==0 for c in rebuilt['commands']) and all(r['byte_identical'] for r in rebuilt['artifacts'])
    stderr=(HERE/'source-only-rebuild/host.stderr').read_text();assert 'Ran 8 tests' in stderr and stderr.rstrip().endswith('OK')
    with zipfile.ZipFile(archive) as z:
        manifest=json.loads(z.read('manifest.json'));assert set(z.namelist())==set(manifest['files'])|{'manifest.json'} and len(z.namelist())==package['files']==33 and package['source_files']==21 and package['pe_files']==4
        assert not any(manifest[n] for n in ('original_monitor_exports','upper_factory','status_workers','default_lifecycle_services','driver_complete','physical_printing')) and manifest['PJL_startup'] and manifest['upper_EndDoc_core']
        for n,fact in manifest['files'].items():
            b=z.read(n);assert len(b)==fact['bytes'] and sha(b)==fact['sha256']
            if n.startswith('source/'):
                p=HERE/'BUILD.md' if n=='source/BUILD.md' else ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt' if n=='source/GPL-2.0.txt' else ROOT/n[7:];assert p.read_bytes()==b,n
            elif n.startswith('windows/'):
                _,arch,name=n.split('/');assert (HERE/('windows-'+arch)/name).read_bytes()==b and (HERE/'source-only-rebuild'/arch/name).read_bytes()==b
            elif n.startswith('evidence/') and n.split('/')[-1] in ('host-final-result.json','pi-summary.json','windows-audit.json','original-contract.json'):assert (HERE/n.split('/')[-1]).read_bytes()==b
    assert len(NEW)==8 and not NEW&set(previous);names=set(previous)|NEW|STAGE;current={n:sha((ROOT/n).read_bytes()) for n in sorted(names)};assert len(current)==264
    for n in current:
        if n.endswith('.py'):ast.parse((ROOT/n).read_bytes())
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n');report=HERE/'REPORT.md'
    for link in re.findall(r'\]\(([^)]+)\)',report.read_text()):
        if '://' not in link and link!='final-check.json':assert (HERE/link).exists(),link
    result=dict(result='language-monitor-EndDoc-core-increment-verified',previous_inputs=252,unchanged_previous_inputs=247,modified_existing_core_files=1,new_root_inputs=8,current_inputs_pinned=len(current),host_checks=8,new_scenarios_per_configuration=70,stream_regression_scenarios=53,base_regression_scenarios=49,independent_EOJ_vectors=1600,independent_startup_vectors=1600,Pi_commands=177,Pi_source_files=14,original_code_blocks=24,original_language_rows=16,windows_PE_files=4,x64_unwind_entries=47,x64_DLL_code_targets=27,x64_client_targets=13,source_files=21,source_only_PE_rebuilds_byte_identical=4,archive_sha256=package['sha256'],report_sha256=sha(report.read_bytes()),upper_EndDoc_core=True,default_lifecycle_services=False,original_monitor_exports=False,status_workers=False,IPC=False,pe_executions=0,physical_printing=False,driver_complete=False)
    (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
if __name__=='__main__':main()
