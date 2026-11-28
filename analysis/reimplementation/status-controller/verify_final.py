"""Verify source identity, model results, static contracts and partial delivery."""
from pathlib import Path
import ast,base64,difflib,hashlib,json,sys,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT))
from test_status_controller import CASES as CORE_CASES
from test_status_controller_win32 import CASES as SERVICES_CASES
from test_status_gui_win32 import CASES as GUI_CASES
from test_status_application_win32 import CASES as APP_CASES
def read(path):return json.loads(path.read_text())
def digest(blob):return hashlib.sha256(blob).hexdigest()
def sha(path):return digest(path.read_bytes())
def save(name,value):(HERE/name).write_text(json.dumps(value,indent=2)+'\n')
def pi_evidence():
    runs=[];current=[]
    groups=(('core','CORE_CASES',CORE_CASES),('services','SERVICES_CASES',SERVICES_CASES),
            ('GUI','GUI_CASES',GUI_CASES),('application','APP_CASES',APP_CASES))
    for directory in sorted((HERE/'pi-validation').iterdir()):
        receipt=read(directory/'ssh-result.json');assert receipt['ssh_wait']==0
        for n in ('ssh.stdout','ssh.stderr'):
            assert receipt[n]==dict(bytes=(directory/n).stat().st_size,sha256=sha(directory/n))
        assert not receipt['ssh.stderr']['bytes']
        intent=read(directory/'ssh-intent.json')
        assert intent['payload_sha256']==sha(directory/'remote.py')
        program=(directory/'remote.py').read_bytes()
        assert program.endswith((HERE/'pi_remote.py').read_bytes())
        tree=ast.parse(program);variables={}
        for node in tree.body[:7]:
            assert isinstance(node,ast.Assign) and len(node.targets)==1
            variables[node.targets[0].id]=ast.literal_eval(node.value)
        r=read(directory/'ssh.stdout');pins=read(directory/'source-pins.json')
        assert r['source_pins']==variables['PINS']==pins and len(pins)==30
        assert set(variables['FILES'])==set(pins)
        for n,pin in pins.items():
            assert sha(directory/'sources'/n)==pin==digest(base64.b64decode(variables['FILES'][n],validate=True)),n
        expected=[]
        for label,key,cases in groups:
            actual=tuple(variables[key])
            assert actual==tuple(cases) or (label=='application' and actual==tuple(c for c in cases if c!='eof'))
            expected.append('compile-'+label)
            expected.extend(label+'-'+str(i)+'-'+case for i,case in enumerate(actual))
        assert [c['label'] for c in r['commands']]==expected
        assert all(c['wait']==0 and not c['timed_out'] for c in r['commands'])
        assert r['controller_scenarios']==63 and r['services_scenarios']==22 and r['GUI_scenarios']==13
        assert r['application_scenarios']==len(variables['APP_CASES'])
        assert r['pointer_bytes']==4 and r['real_pthreads'] is False
        assert r['OS_and_runtime_boundary']=='synthetic' and r['named_pipe_APIs']=='synthetic'
        assert not any(r[n] for n in ('root_invocations','usb_opened','services_modified','queue_modified','pe_executions','physical_printing','driver_complete'))
        assert len(r['binaries'])==4 and all(b['ELF_bits']==32 and b['machine']=='ARM' for b in r['binaries'].values())
        source_changes=sorted(n for n,pin in pins.items() if sha(ROOT/n)!=pin)
        input_changes=sorted(n for n,pin in read(directory/'validation-input-pins.json').items() if sha(ROOT/n)!=pin)
        item=dict(evidence=str(directory.relative_to(ROOT)),commands=len(r['commands']),
                  source_differences_from_current=source_changes,validation_differences_from_current=input_changes,
                  remote_seconds=r['seconds'],ssh_seconds=receipt['seconds'],stdout_sha256=receipt['ssh.stdout']['sha256'])
        runs.append(item)
        if not source_changes and not input_changes:current.append((item,r))
    assert len(runs)==3 and len(current)==1
    item,r=current[0];assert len(r['commands'])==112 and r['application_scenarios']==10
    assert runs[0]['source_differences_from_current']==sorted((
        'driver_reimplementation/native/status_controller_win32.c','driver_reimplementation/native/status_controller_win32.h',
        'driver_reimplementation/native/status_gui_win32.h','test_status_application_win32.c','test_status_controller_fakes.h'))
    assert runs[1]['source_differences_from_current']==['test_status_application_win32.c','test_status_controller_fakes.h']
    assert all(v['validation_differences_from_current']==['test_status_application_win32.py'] for v in runs[:2])
    return dict(result='current-status-controller-Pi-source-verified',evidence=item['evidence'],
        current_commands=112,new_scenarios=108,controller_scenarios=63,services_scenarios=22,GUI_scenarios=13,application_scenarios=10,
        current_source_files=30,executed_commands=sum(v['commands'] for v in runs),runs=runs,
        pointer_bytes=4,real_pthreads=False,OS_and_runtime_boundary='synthetic',named_pipe_APIs='synthetic',
        root_invocations=0,usb_opened=False,services_modified=False,queue_modified=False,
        pe_executions=0,physical_printing=False,driver_complete=False)
def main():
    pi=pi_evidence()
    if sys.argv[1:]==['--pi-only']:
        save('pi-summary.json',pi);print(json.dumps(pi));return
    assert read(HERE/'pi-summary.json')==pi
    baseline=read(HERE/'baseline.json');previous=read(HERE.parent/'status-runtime/current-source-pins.json')
    assert baseline['previous_stage']=='status-runtime' and len(previous)==baseline['previous_inputs']==405
    changed={n for n,pin in previous.items() if sha(ROOT/n)!=pin}
    assert len(changed)==4 and changed==set(baseline['planned_changes'])
    diffs=[]
    for n in sorted(changed):
        assert sha(HERE/'before'/n)==previous[n]
        diffs.extend(difflib.unified_diff((HERE/'before'/n).read_text().splitlines(True),(ROOT/n).read_text().splitlines(True),fromfile='before/'+n,tofile='current/'+n))
    (HERE/'changes.diff').write_text(''.join(diffs))
    native=('status_controller.h','status_controller.c','status_controller_win32.h','status_controller_win32.c',
            'status_gui_win32.h','status_gui_win32.c','status_application_win32.c')
    modules=('test_status_controller','test_status_controller_win32','test_status_gui_win32','test_status_application_win32')
    additions=tuple('driver_reimplementation/native/'+n for n in native)+tuple(m+x for m in modules for x in ('.c','.py'))+(
        'test_status_controller_fakes.h','test_status_gui_fakes.h','test_status_gui_windows.c','test_status_gui_layout.c','tools/build_status_gui_win32.py')
    stages=tuple(str((HERE/n).relative_to(ROOT)) for n in ('BUILD.md','audit.py','validate.py','pi.py','pi_remote.py','delivery.py','verify_final.py'))
    assert len(additions)==20 and not set(additions)&set(previous)
    current={n:sha(ROOT/n) for n in (*previous,*additions,*stages)};assert len(current)==432
    scenarios=dict(core_scenarios=26,owner_scenarios=33,message_scenarios=36,client_scenarios=48,
                   controller_scenarios=63,services_scenarios=22,GUI_scenarios=13,application_scenarios=10)
    for name,checks in (('host-final',16),('thread-sanitizer',2)):
        r=read(HERE/(name+'-result.json'));assert r['wait']==0 and r['checks']==checks
        assert all(r[k]==v for k,v in scenarios.items()) and len(r['input_pins'])==42
        for n,pin in r['input_pins'].items():assert sha(ROOT/n)==pin,n
        stderr=(HERE/(name+'.stderr')).read_bytes()
        assert ('Ran '+str(checks)+' tests').encode() in stderr and stderr.rstrip().endswith(b'OK')
        assert not r['pe_executions'] and not r['driver_complete']
    audit=read(HERE/'windows-audit.json')
    assert len(audit['artifacts'])==6 and not audit['pe_executions'] and not audit['driver_complete']
    assert audit['SDK_layout_offsets_per_architecture']==26 and audit['SDK_sizes_per_architecture']==4
    for arch in ('x86','x64'):
        directory=HERE/('windows-'+arch);r=read(directory/'build-result.json')
        assert r['provisional_C_ABI'] and r['GUI'] and r['standalone_application']
        assert not r['original_CPP_ABI'] and not r['launcher'] and not r['pe_executions'] and not r['driver_complete']
        assert all(c['wait']==0 for c in r['commands'])
        assert len([c for c in r['commands'] if c['label']=='compile-SDK-layout'])==1
        assert len(r['sources'])==26
        for n,pin in r['sources'].items():
            assert sha(ROOT/n if n.startswith('test_') else ROOT/'driver_reimplementation/native'/n)==pin,n
        for n,fact in r['artifacts'].items():
            assert sha(directory/n)==fact['sha256'] and (directory/n).stat().st_size==fact['bytes']
            a=next(a for a in audit['artifacts'] if a['arch']==arch and a['name']==n)
            assert a['sha256']==fact['sha256'] and a['bytes']==fact['bytes']
            assert len(a['exports'])==(37 if n.endswith('.dll') else 0)
    assert sum(a['unwind_entries'] for a in audit['artifacts'])==109
    assert sum(len(a['coverage']) for a in audit['artifacts'])==75
    original=read(HERE/'original-contract.json')
    assert original['code_blocks']==sum(len(r['functions']) for r in original['originals'])==56
    assert not original['original_executions'] and not original['driver_complete']
    import pefile
    for r in original['originals']:
        assert sha(ROOT/r['path'])==r['sha256']
        pe=pefile.PE(str(ROOT/r['path']))
        for function in r['functions']:
            assert digest(pe.get_data(function['rva'],function['bytes']))==function['sha256']
    package=read(HERE/'package-result.json');archive=ROOT/package['path']
    assert sha(archive)==package['sha256'] and archive.stat().st_size==package['bytes']
    assert package['pe_files']==6 and not package['pe_executions'] and not package['driver_complete']
    with zipfile.ZipFile(archive) as z:
        manifest=json.loads(z.read('manifest.json'))
        assert manifest['GUI'] and manifest['standalone_application']
        assert not manifest['driver_complete'] and not manifest['pe_executions'] and not manifest['launcher']
        assert set(z.namelist())==set(manifest['files'])|{'manifest.json'}
        assert len(z.namelist())==package['files']
        for n,fact in manifest['files'].items():
            b=z.read(n);assert len(b)==fact['bytes'] and digest(b)==fact['sha256']
            if n.startswith('windows/'):
                _,arch,name=n.split('/');assert b==(HERE/('windows-'+arch)/name).read_bytes()
        for n,pin in read(HERE/'source-pins.json').items():
            assert sha(ROOT/n)==digest(z.read('source/'+n))==pin,n
        assert z.read('source/BUILD.md')==(HERE/'BUILD.md').read_bytes()
    rebuild=read(HERE/'source-only-rebuild/result.json')
    assert rebuild['archive_sha256']==package['sha256'] and len(rebuild['artifacts'])==6
    assert len(rebuild['commands'])==3 and all(r['wait']==0 for r in rebuild['commands'])
    assert rebuild['host_status_checks']==16 and not rebuild['pe_executions'] and not rebuild['driver_complete']
    for r in rebuild['artifacts']:
        assert r['byte_identical'] and sha(HERE/'source-only-rebuild'/r['arch']/r['name'])==r['sha256']
        assert sha(HERE/('windows-'+r['arch'])/r['name'])==r['sha256']
    stderr=(HERE/'source-only-rebuild/host-status.stderr').read_bytes()
    assert b'Ran 16 tests' in stderr and stderr.rstrip().endswith(b'OK')
    result=dict(result='status-controller-current-source-verified',previous_inputs=len(previous),
        unchanged_previous_inputs=len(previous)-len(changed),modified_existing_inputs=len(changed),
        new_root_inputs=len(additions),current_inputs_pinned=len(current),host_checks=16,**scenarios,
        new_scenarios=108,prior_scenarios=143,thread_sanitizer_checks=2,Pi_current_commands=112,
        Pi_current_source_files=30,original_code_blocks=56,windows_PE_files=6,
        x64_unwind_entries=109,x64_code_target_coverage=75,SDK_offsets_per_architecture=26,SDK_sizes_per_architecture=4,
        source_only_PE_rebuilds_byte_identical=6,archive_sha256=package['sha256'],report_sha256=sha(HERE/'REPORT.md'),
        provisional_C_ABI=True,original_CPP_ABI=False,GUI='partial independent English text windows',
        standalone_application=True,launcher=False,pe_executions=0,visual_inspections=0,
        physical_printing=False,independent_scan_image=False,driver_complete=False)
    save('current-source-pins.json',current);save('final-check.json',result);print(json.dumps(result))
if __name__=='__main__':main()
