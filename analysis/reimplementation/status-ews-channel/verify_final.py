"""Verify native EWS default wiring, model evidence and partial source delivery."""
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
    from test_status_ews_win32 import CASES as NATIVE
    cases=dict(EWS=EWS,Linux=LINUX,controller=CONTROLLER,services=SERVICES,GUI=GUI,application=APPLICATION,native=NATIVE)
    runs=[];good=[]
    for directory in sorted((HERE/'pi-validation').iterdir()):
        receipt=read(directory/'ssh-result.json')
        for n in ('ssh.stdout','ssh.stderr'):
            assert receipt[n]==dict(bytes=(directory/n).stat().st_size,sha256=sha(directory/n))
        program=(directory/'remote.py').read_bytes()
        assert read(directory/'ssh-intent.json')['payload_sha256']==digest(program)
        variables={}
        for node in ast.parse(program).body[:4]:
            assert isinstance(node,ast.Assign) and len(node.targets)==1
            variables[node.targets[0].id]=ast.literal_eval(node.value)
        assert variables['CASES']==cases
        pins=read(directory/'source-pins.json');assert pins==variables['PINS'] and len(pins)==47
        for n,pin in pins.items():
            assert sha(directory/'sources'/n)==pin==digest(base64.b64decode(variables['FILES'][n],validate=True))
        inputs=read(directory/'validation-input-pins.json');assert len(inputs)==9
        runner=str((HERE/'pi_remote.py').relative_to(ROOT));assert digest(b''.join(program.splitlines(keepends=True)[4:]))==inputs[runner]
        item=dict(evidence=str(directory.relative_to(ROOT)),wait=receipt['ssh_wait'],seconds=receipt['seconds'],
            stdout_sha256=receipt['ssh.stdout']['sha256'],stderr_sha256=receipt['ssh.stderr']['sha256'])
        runs.append(item)
        assert receipt['ssh_wait']==0 and not receipt['ssh.stderr']['bytes']
        assert program.endswith((HERE/'pi_remote.py').read_bytes())
        for n,pin in {**pins,**inputs}.items():assert sha(ROOT/n)==pin,n
        r=read(directory/'ssh.stdout');assert r['source_pins']==pins
        common=('status_ews','status_ews_linux','status_controller','status_controller_win32','status_ews_win32','status_gui_win32','status_runtime','status_application_win32')
        expected=['compile-'+n for n in common]
        for label,values in cases.items():
            expected.extend(('compile-fixture-'+label,'link-fixture-'+label))
            expected.extend(label+'-'+str(i)+'-'+case for i,case in enumerate(values))
        expected+=['original-request-oracles',*('captured-'+str(step) for step in (1,7,512,4096)),'compile-real-du','link-real-Linux-EWS']
        assert len(expected)==274 and [c['label'] for c in r['commands']]==expected
        assert all(c['wait']==0 and not c['timed_out'] for c in r['commands'])
        assert r['scenarios']=={n:len(v) for n,v in cases.items()} and sum(r['scenarios'].values())==245
        assert r['pointer_bytes']==4 and r['OS_and_runtime_boundary']=='synthetic'
        assert len(r['binaries'])==8 and all(b['ELF_bits']==32 and b['machine']=='ARM' for b in r['binaries'].values())
        assert all(b['executed']==(n!='real_Linux_EWS') for n,b in r['binaries'].items())
        assert r['captured_reply_checks']==4 and r['original_request_oracles']==2
        assert not any(r[n] for n in ('root_invocations','usb_opened','services_modified','queue_modified','pe_executions','physical_printing','driver_complete'))
        item['remote_seconds']=r['seconds'];good.append((item,r))
    assert len(runs)==len(good)==1
    item,r=good[0]
    return dict(result='current-default-EWS-Pi-source-verified',evidence=item['evidence'],commands=274,
        scenarios=r['scenarios'],native_model_scenarios=245,new_native_scenarios=72,captured_reply_checks=4,original_request_oracles=2,
        source_files=47,validation_inputs=9,runs=runs,real_Linux_EWS_library='compiled-linked-not-executed',pointer_bytes=4,
        Windows_EWS_channel_binding='implemented; synthetic API execution only',root_invocations=0,usb_opened=False,
        services_modified=False,queue_modified=False,pe_executions=0,physical_printing=False,driver_complete=False)
def main():
    pi=pi_evidence()
    if sys.argv[1:]==['--pi-only']:
        save('pi-summary.json',pi);print(json.dumps(pi));return
    assert read(HERE/'pi-summary.json')==pi
    baseline=read(HERE/'baseline.json');previous=read(HERE.parent/'status-ews/current-source-pins.json')
    assert baseline['previous_stage']=='status-ews' and baseline['previous_inputs']==len(previous)==452
    changed={n for n,pin in previous.items() if sha(ROOT/n)!=pin}
    assert changed==set(baseline['planned_changes']) and len(changed)==13
    diffs=[]
    for n in sorted(changed):
        assert sha(HERE/'before'/n)==previous[n]
        diffs.extend(difflib.unified_diff((HERE/'before'/n).read_text().splitlines(True),(ROOT/n).read_text().splitlines(True),fromfile='before/'+n,tofile='current/'+n))
    (HERE/'changes.diff').write_text(''.join(diffs))
    additions=('driver_reimplementation/native/status_ews_win32.h','driver_reimplementation/native/status_ews_win32.c',
        'test_status_ews_win32.c','test_status_ews_win32.py','test_status_ews_win32_fakes.h')
    stages=tuple(str((HERE/n).relative_to(ROOT)) for n in ('BUILD.md','audit.py','validate.py','pi.py','pi_remote.py','delivery.py','verify_final.py'))
    assert not set(additions)&set(previous)
    current={n:sha(ROOT/n) for n in (*previous,*additions,*stages)};assert len(current)==464
    host=read(HERE/'host-final-result.json')
    assert host['wait']==0 and host['checks']==22 and host['scenarios_per_mode']==388 and host['new_scenarios']==72
    assert len(host['input_pins'])==62
    for n,pin in host['input_pins'].items():assert sha(ROOT/n)==pin,n
    stderr=(HERE/'host-final.stderr').read_bytes();assert b'Ran 22 tests' in stderr and stderr.rstrip().endswith(b'OK')
    import pefile
    from tools.build_status_gui_win32 import EXPORTS
    old=read(HERE.parent/'status-ews/windows-audit.json')
    old_exports=next(a['exports'] for a in old['artifacts'] if a['arch']=='x86' and a['name'].endswith('.dll'))
    audit=read(HERE/'windows-audit.json');assert len(audit['artifacts'])==6 and not audit['pe_executions']
    assert audit['SDK_layout_offsets_per_architecture']==39 and audit['SDK_sizes_per_architecture']==8
    for arch in ('x86','x64'):
        directory=HERE/('windows-'+arch);build=read(directory/'build-result.json')
        assert len(build['sources'])==30 and all(c['wait']==0 for c in build['commands'])
        assert not build['pe_executions'] and not build['driver_complete']
        for n,pin in build['sources'].items():assert sha(ROOT/n if n.startswith('test_') else ROOT/'driver_reimplementation/native'/n)==pin,n
        for n,fact in build['artifacts'].items():
            assert sha(directory/n)==fact['sha256'] and (directory/n).stat().st_size==fact['bytes']
            a=next(a for a in audit['artifacts'] if a['arch']==arch and a['name']==n)
            assert a['sha256']==fact['sha256'] and a['bytes']==fact['bytes']
            pe=pefile.PE(str(directory/n));assert pe.FILE_HEADER.Machine==(0x14c if arch=='x86' else 0x8664)
            if n.endswith('.dll'):
                assert {name:f['ordinal'] for name,f in a['exports'].items()}=={e[0]:i for i,e in enumerate(EXPORTS,1)}
                assert len(a['exports'])==40 and all(a['exports'][name]['ordinal']==f['ordinal'] for name,f in old_exports.items())
            else:assert not a['exports']
            if n=='test-status-gui.exe':assert sha(directory/n)==sha(HERE.parent/'status-ews'/('windows-'+arch)/n)
    assert sum(a['unwind_entries'] for a in audit['artifacts'])==167
    assert sum(len(a['coverage']) for a in audit['artifacts'])==88
    original=read(HERE/'original-contract.json');assert original['code_blocks']==29 and not original['original_executions']
    assert sum(len(r['functions']) for r in original['originals'])==29
    for r in original['originals']:
        assert sha(ROOT/r['path'])==r['sha256'];pe=pefile.PE(str(ROOT/r['path']))
        for f in r['functions']:assert digest(pe.get_data(f['rva'],f['bytes']))==f['sha256']
    package=read(HERE/'package-result.json');archive=ROOT/package['path']
    assert sha(archive)==package['sha256'] and archive.stat().st_size==package['bytes']
    assert package['source_files']==67 and package['pe_files']==6 and package['files']==82
    assert not package['driver_complete'] and not package['pe_executions']
    with zipfile.ZipFile(archive) as z:
        manifest=json.loads(z.read('manifest.json'))
        assert manifest['Windows_EWS_channel_binding'] and not manifest['kernel_reimplementation']
        assert not manifest['driver_complete'] and not manifest['pe_executions']
        assert set(z.namelist())==set(manifest['files'])|{'manifest.json'} and len(z.namelist())==package['files']
        for n,fact in manifest['files'].items():
            b=z.read(n);assert len(b)==fact['bytes'] and digest(b)==fact['sha256']
        for n,pin in read(HERE/'source-pins.json').items():assert sha(ROOT/n)==digest(z.read('source/'+n))==pin,n
        assert z.read('source/BUILD.md')==(HERE/'BUILD.md').read_bytes()
        assert z.read('source/GPL-2.0.txt')==(ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt').read_bytes()
    rebuild=read(HERE/'source-only-rebuild/result.json')
    assert rebuild['archive_sha256']==package['sha256'] and len(rebuild['artifacts'])==6 and rebuild['host_status_checks']==22
    assert all(c['wait']==0 for c in rebuild['commands']) and len(rebuild['commands'])==3
    for f in rebuild['artifacts']:
        assert f['byte_identical'] and sha(HERE/'source-only-rebuild'/f['arch']/f['name'])==f['sha256']==sha(HERE/('windows-'+f['arch'])/f['name'])
    stderr=(HERE/'source-only-rebuild/host-status.stderr').read_bytes();assert b'Ran 22 tests' in stderr and stderr.rstrip().endswith(b'OK')
    repair=read(HERE/'integrity-repair.json');old_stage=HERE.parent/'status-controller'
    old_package=read(old_stage/'package-result.json');old_archive=ROOT/old_package['path']
    assert sha(old_archive)==old_package['sha256']==repair['source_package_sha256']
    checked=0
    with zipfile.ZipFile(old_archive) as z:
        for n in z.namelist():
            if n.startswith('evidence/'):
                tail=n.split('/',1)[1]
                relative=('windows-'+tail[:3]+'/build-result.json') if tail in ('x86-build.json','x64-build.json') else tail
                assert (old_stage/relative).read_bytes()==z.read(n);checked+=1
            elif n.startswith('windows/'):
                _,arch,name=n.split('/');assert (old_stage/('windows-'+arch)/name).read_bytes()==z.read(n);checked+=1
        assert sha(ROOT/repair['target'])==digest(z.read('evidence/windows-audit.json'))==repair['restored_sha256']
    assert checked==14 and repair['byte_identical_to_archive']
    result=dict(result='status-default-EWS-channel-current-source-verified',previous_inputs=452,unchanged_previous_inputs=439,
        modified_existing_inputs=13,new_root_inputs=5,current_inputs_pinned=464,host_checks=22,scenarios_per_mode=388,new_scenarios=72,
        Pi_commands=274,Pi_model_scenarios=245,original_code_blocks=29,windows_PE_files=6,existing_export_ordinals_preserved=38,
        new_exports=['NSWRun @39','NSWClose @40'],x64_unwind_entries=167,x64_code_target_coverage=88,
        SDK_offsets_per_architecture=39,SDK_sizes_per_architecture=8,source_only_PE_rebuilds_byte_identical=6,
        archive_sha256=package['sha256'],report_sha256=sha(HERE/'REPORT.md'),historical_evidence_and_PE_files_verified=checked,
        historical_audit_restored_from_archive=True,Windows_EWS_channel_binding=True,
        kernel_provider_required=True,kernel_reimplementation=False,network_SCSI=False,original_CPP_ABI=False,
        pe_executions=0,usb_opened=False,physical_cancellation=False,independent_scan_image=False,driver_complete=False)
    save('current-source-pins.json',current);save('final-check.json',result);print(json.dumps(result))
if __name__=='__main__':main()
