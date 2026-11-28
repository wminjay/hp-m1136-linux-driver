"""Verify current options/receiver ownership, original static facts and delivery."""
from pathlib import Path
import difflib,hashlib,json,sys,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
def read(path):return json.loads(path.read_text())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def pi_evidence():
    runs=[]
    for directory in sorted((HERE/'pi-validation').iterdir()):
        receipt=read(directory/'ssh-result.json');assert receipt['ssh_wait']==0
        for n in ('ssh.stdout','ssh.stderr'):assert receipt[n]==dict(bytes=(directory/n).stat().st_size,sha256=sha(directory/n))
        assert not receipt['ssh.stderr']['bytes']
        r=read(directory/'ssh.stdout')
        assert r['core_scenarios']==26 and r['owner_scenarios']==33 and r['message_scenarios']==36 and r['client_scenarios']==48
        assert r['additional_owner_runs']==76 and len(r['commands'])==223
        assert all(not c['wait'] and not c['timed_out'] for c in r['commands'])
        assert r['pointer_bytes']==4 and r['real_pthreads'] and len(r['source_pins'])==21
        assert not any(r[n] for n in ('root_invocations','usb_opened','services_modified','queue_modified','pe_executions','physical_printing','driver_complete'))
        assert r['source_pins']==read(directory/'source-pins.json')
        for n,pin in r['source_pins'].items():assert sha(directory/'sources'/n)==pin,n
        for n,pin in read(directory/'validation-input-pins.json').items():assert sha(ROOT/n)==pin,n
        assert len(r['binaries'])==4 and all(b['ELF_bits']==32 and b['machine']=='ARM' for b in r['binaries'].values())
        runs.append((directory,receipt,r))
    assert len(runs)==2
    first,current=runs
    changed={n for n,pin in first[2]['source_pins'].items() if sha(ROOT/n)!=pin}
    assert changed=={'test_status_runtime_win32.c'}
    before=(first[0]/'sources/test_status_runtime_win32.c').read_text()
    after=(ROOT/'test_status_runtime_win32.c').read_text()
    assert before.replace('while(!stop_attempt)pause_ms(1);','while(!stop_attempt) {assert(!stop_done);pause_ms(1);}')==after
    for n,pin in current[2]['source_pins'].items():assert sha(ROOT/n)==pin,n
    return dict(result='current-status-runtime-Pi-source-verified',evidence=str(current[0].relative_to(ROOT)),
                prior_successful_run=str(first[0].relative_to(ROOT)),executed_commands=446,current_commands=223,
                core_scenarios=26,owner_scenarios=33,message_scenarios=36,client_scenarios=48,additional_owner_runs=76,
                current_source_files=21,remote_seconds=current[2]['seconds'],ssh_seconds=current[1]['seconds'],
                prior_revision='only test assertion strengthened; all four groups fully rebuilt and rerun for current revision',
                pointer_bytes=4,real_pthreads=True,named_pipe_APIs='synthetic',pe_executions=0,physical_printing=False,driver_complete=False)
def main():
    pi=pi_evidence()
    if sys.argv[1:]==['--pi-only']:
        (HERE/'pi-summary.json').write_text(json.dumps(pi,indent=2)+'\n');print(json.dumps(pi));return
    assert read(HERE/'pi-summary.json')==pi
    previous=read(HERE.parent/'status-message/current-source-pins.json');assert len(previous)==387
    changed={n for n,pin in previous.items() if sha(ROOT/n)!=pin}
    expected=set(read(HERE/'baseline.json')['planned_changes']);assert len(expected)==4 and changed==expected
    diffs=[]
    for n in sorted(changed):
        assert sha(HERE/'before'/n)==previous[n]
        diffs.extend(difflib.unified_diff((HERE/'before'/n).read_text().splitlines(True),(ROOT/n).read_text().splitlines(True),fromfile='before/'+n,tofile='current/'+n))
    (HERE/'changes.diff').write_text(''.join(diffs))
    additions=('driver_reimplementation/native/status_runtime.h','driver_reimplementation/native/status_runtime.c',
               'driver_reimplementation/native/status_runtime_win32.h','driver_reimplementation/native/status_runtime_win32.c',
               'test_status_runtime.c','test_status_runtime.py','test_status_runtime_win32.c','test_status_runtime_win32.py',
               'test_status_runtime_windows.c','tools/build_status_runtime_win32.py')
    stages=tuple(str((HERE/n).relative_to(ROOT)) for n in ('BUILD.md','audit.py','validate.py','pi.py','pi_remote.py','delivery.py','wake_proof.py','verify_final.py'))
    current={n:sha(ROOT/n) for n in (*previous,*additions,*stages)}
    for name,checks in (('host-final',8),('thread-sanitizer',2)):
        r=read(HERE/(name+'-result.json'));assert not r['wait'] and r['checks']==checks
        assert r['core_scenarios']==26 and r['owner_scenarios']==33 and r['message_scenarios']==36 and r['client_scenarios']==48
        for n,pin in r['input_pins'].items():assert sha(ROOT/n)==pin,n
        stderr=(HERE/(name+'.stderr')).read_bytes();assert ('Ran '+str(checks)+' test').encode() in stderr and stderr.rstrip().endswith(b'OK')
    proof=read(HERE/'wake-proof.json');assert proof['result']=='controlled-before-fails-fixed-passes' and proof['fixed_runs']==20
    assert len(proof['records'])==23 and proof['records'][2]['wait']!=0 and all(not r['wait'] for r in proof['records'][3:])
    for n,pin in proof['input_pins'].items():assert sha(ROOT/n)==pin,n
    assert proof['fixed_source_sha256']==sha(ROOT/'driver_reimplementation/native/status_runtime_win32.c')
    audit=read(HERE/'windows-audit.json');assert len(audit['artifacts'])==4 and not audit['pe_executions']
    for arch in ('x86','x64'):
        directory=HERE/('windows-'+arch);r=read(directory/'build-result.json')
        assert r['provisional_C_ABI'] and not r['GUI'] and not r['launcher'] and not r['pe_executions']
        assert all(not c['wait'] for c in r['commands'])
        for n,pin in r['sources'].items():assert sha(ROOT/n if n.startswith('test_') else ROOT/'driver_reimplementation/native'/n)==pin,n
        for n,fact in r['artifacts'].items():
            assert sha(directory/n)==fact['sha256'] and (directory/n).stat().st_size==fact['bytes']
            a=next(a for a in audit['artifacts'] if a['arch']==arch and a['name']==n);assert a['sha256']==fact['sha256'] and a['bytes']==fact['bytes']
    original=read(HERE/'original-contract.json');assert original['code_blocks']==13
    assert sum(len(r['functions']) for r in original['originals'])==13
    for r in original['originals']:assert sha(ROOT/r['path'])==r['sha256']
    package=read(HERE/'package-result.json');archive=ROOT/package['path']
    assert sha(archive)==package['sha256'] and archive.stat().st_size==package['bytes']
    with zipfile.ZipFile(archive) as z:
        manifest=json.loads(z.read('manifest.json'));assert not manifest['driver_complete'] and not manifest['GUI'] and not manifest['pe_executions']
        assert set(z.namelist())==set(manifest['files'])|{'manifest.json'}
        for n,fact in manifest['files'].items():
            b=z.read(n);assert len(b)==fact['bytes'] and hashlib.sha256(b).hexdigest()==fact['sha256']
        for n,pin in read(HERE/'source-pins.json').items():assert sha(ROOT/n)==hashlib.sha256(z.read('source/'+n)).hexdigest()==pin,n
    rebuild=read(HERE/'source-only-rebuild/result.json')
    assert rebuild['archive_sha256']==package['sha256'] and len(rebuild['artifacts'])==4 and all(not r['wait'] for r in rebuild['commands'])
    assert rebuild['host_status_checks']==8
    for r in rebuild['artifacts']:assert r['byte_identical'] and sha(HERE/'source-only-rebuild'/r['arch']/r['name'])==r['sha256']
    result=dict(result='status-runtime-current-source-verified',previous_inputs=len(previous),unchanged_previous_inputs=len(previous)-len(changed),
        modified_existing_inputs=len(changed),new_root_inputs=len(additions),current_inputs_pinned=len(current),
        host_checks=8,core_scenarios=26,owner_scenarios=33,message_scenarios=36,client_scenarios=48,thread_sanitizer_checks=2,
        controlled_stop_before_fails=True,controlled_stop_fixed_runs=20,Pi_current_commands=223,Pi_additional_owner_runs=76,
        original_code_blocks=13,windows_PE_files=4,x64_unwind_entries=sum(r['unwind_entries'] for r in audit['artifacts']),
        source_only_PE_rebuilds_byte_identical=4,archive_sha256=package['sha256'],report_sha256=sha(HERE/'REPORT.md'),
        provisional_C_ABI=True,original_CPP_ABI=False,GUI=False,launcher=False,pe_executions=0,physical_printing=False,driver_complete=False)
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
if __name__=='__main__':main()
