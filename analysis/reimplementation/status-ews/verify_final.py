"""Verify the EWS/current-status source, historical failure and partial delivery."""
from pathlib import Path
import ast,base64,difflib,hashlib,json,sys,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
def read(path):return json.loads(path.read_text())
def digest(b):return hashlib.sha256(b).hexdigest()
def sha(path):return digest(path.read_bytes())
def save(name,value):(HERE/name).write_text(json.dumps(value,indent=2)+'\n')
def pi_evidence():
    from test_status_ews import CASES as EWS
    from test_status_ews_linux import CASES as LINUX
    from test_status_controller import CASES as CONTROLLER
    from test_status_controller_win32 import CASES as SERVICES
    from test_status_gui_win32 import CASES as GUI
    from test_status_application_win32 import CASES as APPLICATION
    cases=dict(EWS=EWS,Linux=LINUX,controller=CONTROLLER,services=SERVICES,GUI=GUI,application=APPLICATION)
    runs=[];good=[]
    for directory in sorted((HERE/'pi-validation').iterdir()):
        receipt=read(directory/'ssh-result.json')
        for n in ('ssh.stdout','ssh.stderr'):
            assert receipt[n]==dict(bytes=(directory/n).stat().st_size,sha256=sha(directory/n))
        assert read(directory/'ssh-intent.json')['payload_sha256']==sha(directory/'remote.py')
        program=(directory/'remote.py').read_bytes()
        variables={}
        for node in ast.parse(program).body:
            if not isinstance(node,ast.Assign):break
            assert len(node.targets)==1
            variables[node.targets[0].id]=ast.literal_eval(node.value)
        pins=read(directory/'source-pins.json');assert variables['PINS']==pins and len(pins) in (41,43)
        assert set(variables['FILES'])==set(pins)
        for n,pin in pins.items():assert sha(directory/'sources'/n)==pin==digest(base64.b64decode(variables['FILES'][n],validate=True)),n
        inputs=read(directory/'validation-input-pins.json');assert len(inputs)==8
        tail=b''.join(program.splitlines(keepends=True)[len(variables):])
        runner=str((HERE/'pi_remote.py').relative_to(ROOT));assert digest(tail)==inputs[runner]
        for n,pin in inputs.items():
            if not n.startswith(str(HERE.relative_to(ROOT))+'/'):assert sha(ROOT/n)==pin,n
        item=dict(evidence=str(directory.relative_to(ROOT)),wait=receipt['ssh_wait'],seconds=receipt['seconds'],
                  stdout_sha256=receipt['ssh.stdout']['sha256'],stderr_sha256=receipt['ssh.stderr']['sha256'])
        runs.append(item)
        if receipt['ssh_wait']:
            stderr=(directory/'ssh.stderr').read_bytes()
            assert receipt['ssh_wait']==1 and receipt['ssh.stdout']['bytes']==0
            if b"('compile-EWS', 1," in stderr:
                assert b'-Werror=sign-compare' in stderr and b'-Werror=misleading-indentation' in stderr
                item['result']='retained-GCC-compile-failure-before-scenarios'
            else:
                assert b'xml.etree.ElementTree.ParseError: syntax error: line 1, column 0' in stderr
                item['result']='retained-reference-oracle-framing-failure-after-C-models'
            continue
        assert not receipt['ssh.stderr']['bytes']
        assert len(pins)==43 and program.endswith((HERE/'pi_remote.py').read_bytes())
        for n,pin in inputs.items():assert sha(ROOT/n)==pin,n
        r=read(directory/'ssh.stdout');assert r['source_pins']==pins
        for n,pin in pins.items():assert sha(ROOT/n)==pin,n
        expected=[]
        for label,values in cases.items():
            expected.append('compile-'+label);expected.extend(label+'-'+str(i)+'-'+case for i,case in enumerate(values))
        expected+=['original-request-oracles',*('captured-'+str(step) for step in (1,7,512,4096)),'compile-real-Linux-EWS']
        assert [c['label'] for c in r['commands']]==expected and len(expected)==185
        assert all(c['wait']==0 and not c['timed_out'] for c in r['commands'])
        assert r['scenarios']=={n:len(v) for n,v in cases.items()}
        assert r['pointer_bytes']==4 and r['OS_and_runtime_boundary']=='synthetic'
        assert len(r['binaries'])==7 and all(b['ELF_bits']==32 and b['machine']=='ARM' for b in r['binaries'].values())
        assert all(b['executed']==(n!='real_Linux_EWS') for n,b in r['binaries'].items())
        assert r['captured_reply_checks']==4 and r['captured_reply_sha256']==sha(ROOT/variables['CAPTURED'])
        prior=r['prior_partial_results_verified'];assert prior['commands']==180 and prior['model_scenarios']==173 and prior['source_files']==41
        assert prior['directory']=='/home/jamie/m1136-driver-builds/status-ews-20261127-045810-f3ff23'
        assert not any(r[n] for n in ('root_invocations','usb_opened','services_modified','queue_modified','pe_executions','physical_printing','driver_complete'))
        item.update(result=r['result'],remote_seconds=r['seconds'],commands=len(expected));good.append((item,r))
    assert len(runs)==3 and len(good)==1
    item,r=good[0]
    return dict(result='current-status-EWS-Pi-source-verified',evidence=item['evidence'],commands=185,
        native_model_scenarios=173,scenarios=r['scenarios'],captured_reply_checks=4,original_request_oracles=2,
        source_files=43,validation_inputs=8,runs=runs,prior_partial_commands_verified=180,
        real_Linux_EWS_library='compiled-linked-not-executed',
        pointer_bytes=4,OS_and_runtime_boundary='synthetic',root_invocations=0,usb_opened=False,
        services_modified=False,queue_modified=False,pe_executions=0,physical_printing=False,driver_complete=False)
def main():
    pi=pi_evidence()
    if sys.argv[1:]==['--pi-only']:
        save('pi-summary.json',pi);print(json.dumps(pi));return
    assert read(HERE/'pi-summary.json')==pi
    baseline=read(HERE/'baseline.json');previous=read(HERE.parent/'status-controller/current-source-pins.json')
    assert baseline['previous_stage']=='status-controller' and baseline['previous_inputs']==len(previous)==432
    changed={n for n,pin in previous.items() if sha(ROOT/n)!=pin}
    assert changed==set(baseline['planned_changes']) and len(changed)==14
    diffs=[]
    for n in sorted(changed):
        assert sha(HERE/'before'/n)==previous[n]
        diffs.extend(difflib.unified_diff((HERE/'before'/n).read_text().splitlines(True),(ROOT/n).read_text().splitlines(True),fromfile='before/'+n,tofile='current/'+n))
    (HERE/'changes.diff').write_text(''.join(diffs))
    additions=tuple('driver_reimplementation/native/'+n for n in ('status_ews.h','status_ews.c','status_ews_linux.h','status_ews_linux.c'))+(
        'test_status_ews.c','test_status_ews.py','test_status_ews_linux.c','test_status_ews_linux.py',
        'analysis/focused/fixtures/status-ews-serial-request.bin','analysis/focused/fixtures/status-ews-cancel-request.bin',
        'analysis/focused/fixtures/captured-consumables-http.bin','device_protocol.py','driver_reimplementation/management_protocol.py')
    stages=tuple(str((HERE/n).relative_to(ROOT)) for n in ('BUILD.md','audit.py','validate.py','pi.py','pi_remote.py','delivery.py','verify_final.py'))
    assert not set(additions)&set(previous)
    current={n:sha(ROOT/n) for n in (*previous,*additions,*stages)};assert len(current)==452
    host=read(HERE/'host-final-result.json')
    assert host['wait']==0 and host['checks']==20 and host['scenarios_per_mode']==316 and host['new_scenarios']==65
    assert len(host['input_pins'])==57
    for n,pin in host['input_pins'].items():assert sha(ROOT/n)==pin,n
    stderr=(HERE/'host-final.stderr').read_bytes();assert b'Ran 20 tests' in stderr and stderr.rstrip().endswith(b'OK')
    import pefile
    from tools.build_status_gui_win32 import EXPORTS
    old=read(HERE.parent/'status-controller/windows-audit.json')
    old_exports=next(a['exports'] for a in old['artifacts'] if a['arch']=='x86' and a['name'].endswith('.dll'))
    audit=read(HERE/'windows-audit.json');assert len(audit['artifacts'])==6 and not audit['pe_executions']
    for arch in ('x86','x64'):
        directory=HERE/('windows-'+arch);build=read(directory/'build-result.json')
        assert len(build['sources'])==28 and all(c['wait']==0 for c in build['commands'])
        assert not build['pe_executions'] and not build['driver_complete']
        for n,pin in build['sources'].items():assert sha(ROOT/n if n.startswith('test_') else ROOT/'driver_reimplementation/native'/n)==pin,n
        for n,fact in build['artifacts'].items():
            assert sha(directory/n)==fact['sha256'] and (directory/n).stat().st_size==fact['bytes']
            a=next(a for a in audit['artifacts'] if a['arch']==arch and a['name']==n)
            assert a['sha256']==fact['sha256'] and a['bytes']==fact['bytes']
            pe=pefile.PE(str(directory/n));assert pe.FILE_HEADER.Machine==(0x14c if arch=='x86' else 0x8664)
            if n.endswith('.dll'):
                assert {name:f['ordinal'] for name,f in a['exports'].items()}=={e[0]:i for i,e in enumerate(EXPORTS,1)}
                assert len(a['exports'])==38 and all(a['exports'][name]['ordinal']==f['ordinal'] for name,f in old_exports.items())
            else:assert not a['exports']
    assert sum(a['unwind_entries'] for a in audit['artifacts'])==135
    assert sum(len(a['coverage']) for a in audit['artifacts'])==80
    original=read(HERE/'original-contract.json');assert original['code_blocks']==40 and not original['original_executions']
    assert sum(len(r['functions']) for r in original['libraries']+original['status_programs'])==40
    for r in original['libraries']+original['status_programs']:
        assert sha(ROOT/r['path'])==r['sha256'];pe=pefile.PE(str(ROOT/r['path']))
        for f in r['functions']:assert digest(pe.get_data(f['rva'],f['bytes']))==f['sha256']
    for r in original['packets'].values():assert sha(ROOT/r['path'])==r['sha256'] and (ROOT/r['path']).stat().st_size==r['bytes']
    package=read(HERE/'package-result.json');archive=ROOT/package['path']
    assert sha(archive)==package['sha256'] and archive.stat().st_size==package['bytes']
    assert package['source_files']==62 and package['pe_files']==6 and package['files']==76
    assert not package['driver_complete'] and not package['pe_executions']
    with zipfile.ZipFile(archive) as z:
        manifest=json.loads(z.read('manifest.json'));assert not manifest['driver_complete'] and not manifest['pe_executions']
        assert set(z.namelist())==set(manifest['files'])|{'manifest.json'} and len(z.namelist())==package['files']
        for n,fact in manifest['files'].items():
            b=z.read(n);assert len(b)==fact['bytes'] and digest(b)==fact['sha256']
        for n,pin in read(HERE/'source-pins.json').items():assert sha(ROOT/n)==digest(z.read('source/'+n))==pin,n
        assert z.read('source/BUILD.md')==(HERE/'BUILD.md').read_bytes()
        assert z.read('source/GPL-2.0.txt')==(ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt').read_bytes()
    rebuild=read(HERE/'source-only-rebuild/result.json')
    assert rebuild['archive_sha256']==package['sha256'] and len(rebuild['artifacts'])==6 and rebuild['host_status_checks']==20
    assert all(c['wait']==0 for c in rebuild['commands']) and len(rebuild['commands'])==3
    for f in rebuild['artifacts']:
        assert f['byte_identical'] and sha(HERE/'source-only-rebuild'/f['arch']/f['name'])==f['sha256']==sha(HERE/('windows-'+f['arch'])/f['name'])
    stderr=(HERE/'source-only-rebuild/host-status.stderr').read_bytes();assert b'Ran 20 tests' in stderr and stderr.rstrip().endswith(b'OK')
    result=dict(result='status-EWS-current-source-verified',previous_inputs=432,unchanged_previous_inputs=418,
        modified_existing_inputs=14,newly_pinned_root_inputs=13,new_root_files=10,current_inputs_pinned=452,
        host_checks=20,scenarios_per_mode=316,new_scenarios=65,Pi_commands=185,Pi_model_scenarios=173,
        original_request_oracles=2,captured_reply_checks=4,original_code_blocks=40,windows_PE_files=6,
        existing_export_ordinals_preserved=37,new_export='NSCWin32EWS @38',x64_unwind_entries=135,x64_code_target_coverage=80,
        source_only_PE_rebuilds_byte_identical=6,archive_sha256=package['sha256'],report_sha256=sha(HERE/'REPORT.md'),
        serial_callback_ABI='revised provisional C callback; third uint32_t* output',Windows_EWS_channel_binding=False,
        original_CPP_ABI=False,pe_executions=0,usb_opened=False,physical_cancellation=False,independent_scan_image=False,driver_complete=False)
    save('current-source-pins.json',current);save('final-check.json',result);print(json.dumps(result))
if __name__=='__main__':main()
