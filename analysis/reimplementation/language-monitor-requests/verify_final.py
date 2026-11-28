"""Verify original-entry assembly against current source pins and raw evidence."""
from pathlib import Path
import hashlib,json,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(path):return json.loads(path.read_text())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def main():
    previous=read(HERE.parent/'language-monitor-counting/current-source-pins.json')
    changed=[n for n,h in previous.items() if sha(ROOT/n)!=h]
    expected={'GOAL.md','driver_reimplementation/README.md','driver_reimplementation/native/README.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md','driver_reimplementation/native/language_monitor_factory.c','test_language_monitor_factory.c','test_language_monitor_factory.py','tools/build_language_monitor_factory_win32.py'}
    assert set(changed)==expected,changed
    for n in changed:assert sha(HERE/'before'/n)==previous[n]
    additions=()
    stage=tuple(str((HERE/n).relative_to(ROOT)) for n in ('BUILD.md','audit.py','validate.py','delivery.py','verify_final.py','pi.py'))
    current={n:sha(ROOT/n) for n in (*previous,*additions,*stage)}
    for filename in ('host-final-result.json','thread-sanitizer-result.json'):
        record=read(HERE/filename);assert record['wait']==0 and record['factory_scenarios']==34
        for n,h in record['input_pins'].items():assert sha(ROOT/n)==h,n
    host=read(HERE/'host-final-result.json');assert host['checks']==25
    assert b'Ran 25 tests' in (HERE/'host-final.stderr').read_bytes()
    assert (HERE/'host-final.stderr').read_bytes().rstrip().endswith(b'OK')
    pi=read(HERE/'pi-summary.json');directory=ROOT/pi['evidence'];raw=read(directory/'ssh.stdout')
    assert read(directory/'ssh-result.json')['ssh_wait']==0
    assert len(raw['commands'])==269 and all(c['wait']==0 and not c['timed_out'] for c in raw['commands'])
    assert raw['factory_scenarios']==34 and raw['system_scenarios']==94 and raw['additional_factory_deferred_runs']==19 and raw['ipc_scenarios']==36 and raw['worker_scenarios']==44
    assert raw['additional_IPC_concurrency_runs']==19 and raw['additional_worker_race_runs']==19
    for n,h in raw['source_pins'].items():assert sha(ROOT/n)==h,n
    for n,h in read(directory/'validation-input-pins.json').items():assert sha(ROOT/n)==h,n
    audit=read(HERE/'windows-audit.json');assert len(audit['artifacts'])==4
    contract=read(HERE/'original-contract.json')['request_dispatch']
    assert contract['prefixes']==['ZlmsPJLPass','ZlmsAppRequest']
    assert contract['case_sensitive'] and contract['suffix_allowed'] and contract['port_probe_skipped']
    for record in contract['originals']:
        assert sha(ROOT/record['path'])==record['sha256']
    http=read(HERE/'http-shared-contract.json')
    assert not http['implemented'] and not http['Windows_execution'] and http['code_blocks']==10
    for record in http['originals']:
        assert sha(ROOT/record['path'])==record['sha256']
    peer_search=read(HERE/'http-peer-search.json');assert peer_search['groups']==71
    for record in peer_search['module_inputs']:
        assert sha(ROOT/record['path'])==record['sha256']
    for arch in ('x86','x64'):
        d=HERE/('windows-'+arch);build=read(d/'build-result.json')
        assert all(c['wait']==0 for c in build['commands'])
        assert build['special_request_paths']==contract['prefixes'] and not build['HTTP_shared_request']
        for n,h in build['sources'].items():
            path=ROOT/n if n.startswith('test_') else ROOT/'driver_reimplementation/native'/n
            assert sha(path)==h,n
        for n,fact in build['artifacts'].items():assert (d/n).stat().st_size==fact['bytes'] and sha(d/n)==fact['sha256']
    package=read(HERE/'package-result.json');archive=ROOT/package['path']
    assert sha(archive)==package['sha256'] and archive.stat().st_size==package['bytes']
    with zipfile.ZipFile(archive) as z:
        manifest=json.loads(z.read('manifest.json'))
        for n,fact in manifest['files'].items():
            data=z.read(n);assert len(data)==fact['bytes'] and hashlib.sha256(data).hexdigest()==fact['sha256']
        for n,h in read(HERE/'source-pins.json').items():
            assert sha(ROOT/n)==h and hashlib.sha256(z.read('source/'+n)).hexdigest()==h,n
    rebuild=read(HERE/'source-only-rebuild/result.json')
    assert rebuild['archive_sha256']==package['sha256'] and len(rebuild['artifacts'])==4
    assert all(c['wait']==0 for c in rebuild['commands'])
    for r in rebuild['artifacts']:
        assert r['byte_identical'] and sha(HERE/'source-only-rebuild'/r['arch']/r['name'])==r['sha256']
    result=dict(result='factory-PJLPass-AppRequest-lifecycle-verified',previous_inputs=len(previous),
        unchanged_previous_inputs=len(previous)-len(changed),modified_existing_core_files=1,modified_existing_fixture_files=2,modified_existing_builder_files=1,
        new_root_inputs=len(additions),current_inputs_pinned=len(current),host_checks=25,
        factory_scenarios=34,new_request_scenarios=11,system_scenarios=94,additional_Pi_factory_deferred_runs=19,IPC_scenarios=36,additional_Pi_IPC_concurrency_runs=19,worker_regression_scenarios=44,
        additional_Pi_worker_race_runs=19,thread_sanitizer_passed=True,Pi_commands=269,
        original_code_blocks=30,next_HTTP_static_code_blocks=10,windows_PE_files=4,x64_unwind_entries=sum(r['unwind_entries'] for r in audit['artifacts']),
        source_only_PE_rebuilds_byte_identical=4,archive_sha256=package['sha256'],
        report_sha256=sha(HERE/'REPORT.md'),native_IPC_broker=True,original_status_server=False,
        original_monitor_exports=True,standard_lifecycle_services=True,factory_kind3_counter_open=False,raw_compatibility_counting=True,completion_policy='once per admitted state',request_prefixes=['ZlmsPJLPass','ZlmsAppRequest'],HTTP_shared_request=False,pe_executions=0,
        physical_printing=False,driver_complete=False)
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
if __name__=='__main__':main()
