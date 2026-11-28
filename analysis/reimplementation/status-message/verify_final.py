"""Verify current source, ordinary-user Pi evidence and reproducible partial package."""
from pathlib import Path
import difflib,hashlib,json,sys,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from test_status_message import CASES
from test_status_message_win32 import CASES as CLIENT_CASES
def read(path):return json.loads(path.read_text())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def pi_evidence():
    directories=sorted((HERE/'pi-validation').iterdir());passed=[];failed=[]
    for directory in directories:
        receipt=read(directory/'ssh-result.json')
        assert receipt['ssh_wait'] in (0,1)
        for n in ('ssh.stdout','ssh.stderr'):
            assert receipt[n]==dict(bytes=(directory/n).stat().st_size,sha256=sha(directory/n))
        if receipt['ssh_wait']:
            assert b'-Werror=misleading-indentation' in (directory/'ssh.stderr').read_bytes()
            failed.append(str(directory.relative_to(ROOT)));continue
        record=read(directory/'ssh.stdout');assert receipt['ssh.stderr']['bytes']==0
        assert record['core_scenarios']==len(CASES)==36 and record['client_scenarios']==len(CLIENT_CASES)==48
        assert record['additional_client_runs']==76 and len(record['commands'])==162
        assert all(not c['wait'] and not c['timed_out'] for c in record['commands'])
        assert record['pointer_bytes']==4 and record['real_pthreads']
        assert not any(record[n] for n in ('root_invocations','usb_opened','services_modified','queue_modified','pe_executions','physical_printing','driver_complete'))
        assert record['source_pins']==read(directory/'source-pins.json')
        for name,pin in record['source_pins'].items():assert sha(ROOT/name)==sha(directory/'sources'/name)==pin,name
        for name,pin in read(directory/'validation-input-pins.json').items():assert sha(ROOT/name)==pin,name
        assert len(record['source_pins'])==15
        assert all(r['ELF_bits']==32 and r['machine']=='ARM' for r in record['binaries'].values())
        passed.append((directory,receipt,record))
    assert len(passed)==1 and len(failed)==2
    directory,receipt,record=passed[0]
    return dict(result='current-status-message-Pi-dependencies-verified',evidence=str(directory.relative_to(ROOT)),
                commands=162,core_scenarios=36,client_scenarios=48,additional_client_runs=76,current_source_files=15,
                failed_compile_attempts=failed,remote_seconds=record['seconds'],ssh_seconds=receipt['seconds'],
                pointer_bytes=4,real_pthreads=True,named_pipe_APIs='synthetic',pe_executions=0,physical_printing=False,driver_complete=False)
def main():
    pi=pi_evidence()
    if sys.argv[1:]==['--pi-only']:
        (HERE/'pi-summary.json').write_text(json.dumps(pi,indent=2)+'\n');print(json.dumps(pi));return
    assert read(HERE/'pi-summary.json')==pi
    previous=read(HERE.parent/'language-monitor-shared/current-source-pins.json')
    changed={name for name,pin in previous.items() if sha(ROOT/name)!=pin}
    expected=set(read(HERE/'baseline.json')['planned_changes']);assert len(previous)==370 and len(expected)==4 and changed==expected
    diffs=[]
    for name in sorted(changed):
        assert sha(HERE/'before'/name)==previous[name]
        diffs.extend(difflib.unified_diff((HERE/'before'/name).read_text().splitlines(True),(ROOT/name).read_text().splitlines(True),fromfile='before/'+name,tofile='current/'+name))
    (HERE/'changes.diff').write_text(''.join(diffs))
    additions=('driver_reimplementation/native/status_message.h','driver_reimplementation/native/status_message.c',
               'driver_reimplementation/native/status_message_win32.h','driver_reimplementation/native/status_message_win32.c',
               'test_status_message.c','test_status_message.py','test_status_message_win32.c','test_status_message_win32.py',
               'test_status_message_windows.c','tools/build_status_message_win32.py')
    stages=tuple(str((HERE/n).relative_to(ROOT)) for n in ('BUILD.md','audit.py','validate.py','pi.py','pi_remote.py','delivery.py','verify_final.py'))
    current={name:sha(ROOT/name) for name in (*previous,*additions,*stages)}
    for name,checks in (('host-final',4),('thread-sanitizer',1)):
        r=read(HERE/(name+'-result.json'))
        assert not r['wait'] and r['checks']==checks and r['core_scenarios']==36 and r['client_scenarios']==48
        for n,pin in r['input_pins'].items():assert sha(ROOT/n)==pin,n
        stderr=(HERE/(name+'.stderr')).read_bytes()
        assert ('Ran '+str(checks)+' test').encode() in stderr and stderr.rstrip().endswith(b'OK')
    audit=read(HERE/'windows-audit.json');assert len(audit['artifacts'])==4 and not audit['pe_executions']
    for arch in ('x86','x64'):
        directory=HERE/('windows-'+arch);r=read(directory/'build-result.json')
        assert r['provisional_C_ABI'] and not r['GUI'] and not r['launcher'] and not r['pe_executions']
        assert all(not c['wait'] for c in r['commands'])
        for n,pin in r['sources'].items():assert sha(ROOT/n if n.startswith('test_') else ROOT/'driver_reimplementation/native'/n)==pin,n
        for n,fact in r['artifacts'].items():
            assert sha(directory/n)==fact['sha256'] and (directory/n).stat().st_size==fact['bytes']
            a=next(a for a in audit['artifacts'] if a['arch']==arch and a['name']==n)
            assert a['sha256']==fact['sha256'] and a['bytes']==fact['bytes']
    original=read(HERE/'original-contract.json');assert original['code_blocks']==30
    assert sum(len(r['functions']) for r in original['originals'])==30
    for r in original['originals']:assert sha(ROOT/r['path'])==r['sha256']
    package=read(HERE/'package-result.json');archive=ROOT/package['path']
    assert sha(archive)==package['sha256'] and archive.stat().st_size==package['bytes']
    with zipfile.ZipFile(archive) as z:
        manifest=json.loads(z.read('manifest.json'));assert not manifest['driver_complete'] and not manifest['GUI'] and not manifest['pe_executions']
        assert set(z.namelist())==set(manifest['files'])|{'manifest.json'}
        for name,fact in manifest['files'].items():
            blob=z.read(name);assert len(blob)==fact['bytes'] and hashlib.sha256(blob).hexdigest()==fact['sha256']
        for name,pin in read(HERE/'source-pins.json').items():assert sha(ROOT/name)==hashlib.sha256(z.read('source/'+name)).hexdigest()==pin,name
    rebuild=read(HERE/'source-only-rebuild/result.json')
    assert rebuild['archive_sha256']==package['sha256'] and len(rebuild['artifacts'])==4 and all(not r['wait'] for r in rebuild['commands'])
    assert rebuild['host_status_checks']==4
    for r in rebuild['artifacts']:assert r['byte_identical'] and sha(HERE/'source-only-rebuild'/r['arch']/r['name'])==r['sha256']
    result=dict(result='status-message-layer-current-source-verified',previous_inputs=len(previous),unchanged_previous_inputs=len(previous)-len(changed),
        modified_existing_inputs=len(changed),new_root_inputs=len(additions),current_inputs_pinned=len(current),
        host_checks=4,core_scenarios=36,client_scenarios=48,thread_sanitizer_checks=1,thread_sanitizer_passed=True,
        Pi_current_commands=162,Pi_additional_client_runs=76,original_code_blocks=30,windows_PE_files=4,
        x64_unwind_entries=sum(r['unwind_entries'] for r in audit['artifacts']),source_only_PE_rebuilds_byte_identical=4,
        archive_sha256=package['sha256'],report_sha256=sha(HERE/'REPORT.md'),provisional_C_ABI=True,
        original_CPP_ABI=False,GUI=False,launcher=False,pe_executions=0,physical_printing=False,driver_complete=False)
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
if __name__=='__main__':main()
