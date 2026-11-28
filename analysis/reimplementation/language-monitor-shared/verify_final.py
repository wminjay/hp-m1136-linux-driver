"""Verify current dependency sets, two Pi revisions and source-only rebuilds."""
from pathlib import Path
import hashlib,json,sys,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT))
def read(path):return json.loads(path.read_text())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def pi_evidence():
    directories=list((HERE/'pi-validation').iterdir())
    initial=[p for p in directories if not p.name.startswith('focus-')]
    focused=[p for p in directories if p.name.startswith('focus-')]
    assert len(initial)==len(focused)==1
    initial,focused=initial[0],focused[0]
    first,current=read(initial/'ssh.stdout'),read(focused/'ssh.stdout')
    receipts=[read(p/'ssh-result.json') for p in (initial,focused)]
    assert all(r['ssh_wait']==0 and r['ssh.stderr']['bytes']==0 for r in receipts)
    assert len(first['commands'])==378 and len(current['commands'])==142
    assert current['validation_profile']=='shared-factory-only'
    for directory,record in ((initial,first),(focused,current)):
        assert all(c['wait']==0 and not c['timed_out'] for c in record['commands'])
        assert not record['root_invocations'] and not record['usb_opened'] and not record['pe_executions']
        assert not record['services_modified'] and not record['queue_modified'] and not record['physical_printing']
        for n,h in record['source_pins'].items():assert sha(directory/'sources'/n)==h
        for n,h in read(directory/'validation-input-pins.json').items():assert sha(ROOT/n)==h,n
    assert first['source_pins'].keys()==current['source_pins'].keys()
    for n,h in current['source_pins'].items():assert sha(ROOT/n)==h,n
    changed={n for n,h in first['source_pins'].items() if sha(ROOT/n)!=h}
    expected={'driver_reimplementation/native/language_monitor_shared.c','test_language_monitor_shared.c'}
    assert changed==expected
    for n in changed:assert sha(HERE/'before-peer-exit-fix'/n)==first['source_pins'][n]
    # The four reused groups never compile either revised C file. All uploaded
    # headers, their included fixture sources and every other C input are equal.
    from test_language_monitor_workers import SOURCES as workers
    from test_language_monitor_ipc import SOURCES as ipc
    from test_language_monitor_system import SOURCES as system
    groups={'queue-stop':(workers,'test_language_monitor_queue_stop.c'),
            'workers':(workers,'test_language_monitor_workers.c'),
            'ipc':(ipc,'test_language_monitor_ipc.c'),
            'system':((*system,'language_monitor_end.c','language_monitor_system.c'),'test_language_monitor_system.c')}
    for sources,fixture in groups.values():
        dependencies={fixture,*('driver_reimplementation/native/'+n for n in sources)}
        assert not dependencies&changed
        assert all(first['source_pins'][n]==current['source_pins'][n] for n in dependencies)
    selected=[c for c in first['commands'] if any(c['label']=='compile-'+g or c['label'].startswith(g+'-') for g in groups)]
    assert len(selected)==236
    assert all(c['label'] in ('compile-shared','compile-factory') or c['label'].startswith(('shared-','factory-')) for c in current['commands'])
    assert current['factory_scenarios']==46 and current['shared_scenarios']==56
    assert first['system_scenarios']==94 and first['ipc_scenarios']==36 and first['worker_scenarios']==44
    assert first['queue_stop_scenarios']==1 and first['additional_queue_stop_runs']==19
    return dict(result='current-monitor-Pi-dependencies-verified-across-two-revisions',
        evidence_runs=dict(initial=str(initial.relative_to(ROOT)),focused=str(focused.relative_to(ROOT))),
        initial_commands=378,focused_commands=142,executed_commands=520,current_relevant_commands=378,
        reused_groups=list(groups),reused_commands=236,revised_groups=['shared','factory'],
        revised_inputs={n:dict(initial=first['source_pins'][n],current=current['source_pins'][n]) for n in sorted(changed)},
        current_source_files=len(current['source_pins']),factory_scenarios=46,shared_scenarios=56,
        system_scenarios=94,IPC_scenarios=36,worker_scenarios=44,queue_stop_scenarios=1,
        additional_factory_deferred_runs=19,additional_shared_stress_runs=19,
        additional_IPC_concurrency_runs=19,additional_worker_stress_runs=19,additional_queue_stop_runs=19,
        remote_seconds=first['seconds']+current['seconds'],ssh_seconds=sum(r['seconds'] for r in receipts),
        all_current_dependencies_verified=True,pointer_bytes=4,real_pthreads=True,
        named_mapping_APIs='synthetic',pe_executions=0,physical_printing=False,driver_complete=False)
def main():
    pi=pi_evidence()
    if sys.argv[1:]==['--pi-only']:
        (HERE/'pi-summary.json').write_text(json.dumps(pi,indent=2)+'\n');print(json.dumps(pi));return
    assert read(HERE/'pi-summary.json')==pi
    previous=read(HERE.parent/'language-monitor-requests/current-source-pins.json')
    changed={n for n,h in previous.items() if sha(ROOT/n)!=h}
    expected=set(read(HERE/'baseline.json')['planned_changes']);assert len(expected)==11 and changed==expected
    for n in changed:assert sha(HERE/'before'/n)==previous[n]
    additions=('driver_reimplementation/native/language_monitor_shared.h','driver_reimplementation/native/language_monitor_shared.c',
        'test_language_monitor_shared.c','test_language_monitor_shared.py','test_language_monitor_shared_fakes.h',
        'test_language_monitor_queue_stop.c','test_language_monitor_queue_stop.py')
    stages=tuple(str((HERE/n).relative_to(ROOT)) for n in ('BUILD.md','audit.py','validate.py','pi.py','pi_remote.py','pi_focus.py','delivery.py','queue_stop_proof.py','verify_final.py'))
    current={n:sha(ROOT/n) for n in (*previous,*additions,*stages)}
    for name in ('host-final-result.json','thread-sanitizer-result.json'):
        r=read(HERE/name);assert r['wait']==0 and r['factory_scenarios']==46 and r['shared_scenarios']==56
        for n,h in r['input_pins'].items():assert sha(ROOT/n)==h,n
    assert read(HERE/'host-final-result.json')['checks']==29
    assert b'Ran 29 tests' in (HERE/'host-final.stderr').read_bytes() and (HERE/'host-final.stderr').read_bytes().rstrip().endswith(b'OK')
    assert b'Ran 3 tests' in (HERE/'thread-sanitizer.stderr').read_bytes()
    proof=read(HERE/'queue-stop-proof.json')
    assert proof['result']=='controlled-before-fails-fixed-passes' and proof['records'][0]['wait']!=0
    assert len(proof['records'])==21 and all(not r['wait'] for r in proof['records'][1:])
    assert proof['fixed_worker_sha256']==sha(ROOT/'driver_reimplementation/native/language_monitor_workers.c')
    assert proof['fixture_sha256']==sha(ROOT/'test_language_monitor_queue_stop.c')
    stress=read(HERE/'factory-stress-result.json');assert len(stress['records'])==1000 and all(not r['wait'] for r in stress['records'])
    for n,h in stress['inputs'].items():assert sha(ROOT/'driver_reimplementation/native'/n)==h,n
    audit=read(HERE/'windows-audit.json');assert len(audit['artifacts'])==4
    for arch in ('x86','x64'):
        directory=HERE/('windows-'+arch);r=read(directory/'build-result.json')
        assert r['HTTP_shared_request'] and r['special_request_paths']==['ZlmsPJLPass','ZlmsAppRequest','ZlmsHttpServer']
        assert all(not c['wait'] for c in r['commands'])
        for n,h in r['sources'].items():assert sha(ROOT/n if n.startswith('test_') else ROOT/'driver_reimplementation/native'/n)==h,n
        for n,fact in r['artifacts'].items():assert sha(directory/n)==fact['sha256'] and (directory/n).stat().st_size==fact['bytes']
    original=read(HERE/'original-contract.json');assert original['code_blocks']==44
    for record in original['artifacts']:assert sha(ROOT/record['path'])==record['sha256']
    package=read(HERE/'package-result.json');archive=ROOT/package['path']
    assert sha(archive)==package['sha256'] and archive.stat().st_size==package['bytes']
    with zipfile.ZipFile(archive) as z:
        manifest=json.loads(z.read('manifest.json'))
        for n,fact in manifest['files'].items():
            data=z.read(n);assert len(data)==fact['bytes'] and hashlib.sha256(data).hexdigest()==fact['sha256']
        for n,h in read(HERE/'source-pins.json').items():assert sha(ROOT/n)==h and hashlib.sha256(z.read('source/'+n)).hexdigest()==h,n
    rebuild=read(HERE/'source-only-rebuild/result.json')
    assert rebuild['archive_sha256']==package['sha256'] and len(rebuild['artifacts'])==4 and all(not r['wait'] for r in rebuild['commands'])
    for r in rebuild['artifacts']:assert r['byte_identical'] and sha(HERE/'source-only-rebuild'/r['arch']/r['name'])==r['sha256']
    result=dict(result='HTTP-shared-consumer-and-queue-stop-current-source-verified',
        previous_inputs=len(previous),unchanged_previous_inputs=len(previous)-len(changed),
        modified_existing_inputs=len(changed),new_root_inputs=len(additions),current_inputs_pinned=len(current),
        host_checks=29,factory_scenarios=46,shared_scenarios=56,controlled_queue_before_failure=True,
        controlled_queue_fixed_runs=20,additional_start_failure_close_runs=1000,thread_sanitizer_passed=True,
        Pi_executed_commands=520,Pi_current_relevant_commands=378,Pi_revision_handling='exact unchanged compilation dependency sets plus focused current shared/factory rerun',
        original_code_blocks=44,windows_PE_files=4,x64_unwind_entries=sum(r['unwind_entries'] for r in audit['artifacts']),
        source_only_PE_rebuilds_byte_identical=4,archive_sha256=package['sha256'],report_sha256=sha(HERE/'REPORT.md'),
        HTTP_shared_consumer=True,mapping_producer=False,original_status_server=False,original_monitor_exports=True,
        pe_executions=0,physical_printing=False,driver_complete=False)
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
if __name__=='__main__':main()
