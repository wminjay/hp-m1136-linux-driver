#!/usr/bin/env python3
"""Interrupt-window validation. Does not invoke historical validators' main()."""
import ast
import datetime
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
from reimplementation_provenance import digest,originals
from validate_process_provider import RUNTIME,OLD_TESTS,no_core
from inspect_monitor_lifetime import inspect
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'analysis/reimplementation/process-boundary'
CHANGED='driver_reimplementation/scanner_process_provider.py'
BASELINE='analysis/reimplementation/process-boundary/baseline/'+CHANGED
NEW=['test_scanner_process_boundary.py','tools/validate_process_boundary.py',BASELINE]


def main():
    previous_path=ROOT/'analysis/reimplementation/process-provider/validation.json'
    previous=json.loads(previous_path.read_text()); prior=previous['source_hashes']; original=originals(ROOT)
    history={**previous['historical_validation_hashes'],str(previous_path.relative_to(ROOT)):digest(previous_path)}
    for name,h in {**prior,**original,**history}.items():
        assert digest(ROOT/(BASELINE if name==CHANGED else name))==h,name
    transition={'previous_snapshot':BASELINE,'previous_sha256':prior[CHANGED],'current_sha256':digest(ROOT/CHANGED),
                'reason':'Quarantine destructive read/append uncertainty; mark close unknown before attempt bookkeeping; recheck deadline after select'}
    assert transition['previous_sha256']!=transition['current_sha256']
    for change in previous['historical_source_transitions_checked']:
        stage=change['stage']; path=ROOT/'analysis/reimplementation'/stage
        if not stage.endswith('/validation.json'): path=path/'validation.json'
        r=json.loads(path.read_text()); c=r['intentional_revisions'][change['path']]
        assert digest(ROOT/c['previous_snapshot'])==c['previous_sha256'] and r['source_hashes'][change['path']]==c['current_sha256']
    work=OUT/'runs'/datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'); work.mkdir(parents=True)
    env={**os.environ,'ASAN_OPTIONS':'halt_on_error=1:symbolize=0','UBSAN_OPTIONS':'halt_on_error=1','TSAN_OPTIONS':'halt_on_error=1:symbolize=0'}
    def run(args,name,*,cwd=ROOT,environment=None,required=True):
        args=[str(x) for x in args]
        p=subprocess.run(args,cwd=cwd,env=environment or env,capture_output=True,text=True,timeout=120,preexec_fn=no_core)
        (work/name).write_text(json.dumps({'command':args,'exit':p.returncode})+'\n--- stderr ---\n'+p.stderr+'\n--- stdout ---\n'+p.stdout)
        if required: assert p.returncode==0,(name,p.returncode)
        return p
    contract=inspect(); assert contract['reference_hashes']==previous['reference_hashes']
    (work/'static-evidence.json').write_text(json.dumps(contract,indent=2)+'\n')
    binaries=previous['prior_binary_hashes']
    for name,h in binaries.items(): assert digest(ROOT/name)==h,name
    mapped_report=json.loads((ROOT/'analysis/reimplementation/mapped-owner/validation.json').read_text()); mapped=ROOT/mapped_report['run_directory']
    mapped_results={}
    for mode,cases in previous['mapped_native_rerun'].items():
        mapped_results[mode]={}
        for case,expected in cases.items():
            p=run([mapped/('mapped-'+mode),case],'mapped-'+mode+'-'+case+'.log')
            facts=json.loads(p.stdout); assert not p.stderr and facts==expected,(mode,case)
            mapped_results[mode][case]=facts
    oldwork=ROOT/json.loads((ROOT/'analysis/reimplementation/usb-bridge/validation.json').read_text())['run_directory']
    legacy={}; controls={}
    for mode in ('normal','asan_ubsan','tsan'):
        legacy[mode]={}
        for prefix,expected in [('sim-abi-','10 ABI scenarios'),('old-usb-','20 native async scenarios'),('old-memory-abi-',None),('old-owner-',None)]:
            text=run([oldwork/(prefix+mode)],prefix+mode+'.log').stdout
            if expected: assert text.startswith(expected)
            else:
                f=json.loads(text)
                if prefix=='old-memory-abi-': assert f['native_abi_cases']==15 and not f['owners_remaining']
                else: assert f['native_cases']==22 and all(not f[k] for k in ('live_transfers','live_buffers','live_receipts'))
            legacy[mode][prefix]=text
    for name,needle in [('asan','heap-use-after-free'),('ubsan','signed integer overflow'),('tsan','ThreadSanitizer: data race')]:
        path=oldwork/('expected-'+name); assert digest(path)==previous['sanitizer_controls'][name]['binary_sha256']
        p=run([path],'expected-'+name+'.log',required=False); assert p.returncode!=0 and needle in p.stderr
        controls[name]={'exit':p.returncode,'diagnostic':needle,'binary_sha256':digest(path)}
    def runner(names,prefix=''):
        return (prefix+'import unittest,json,sys; '+f's=unittest.defaultTestLoader.loadTestsFromNames({names!r}); '
                'r=unittest.TextTestRunner(verbosity=2).run(s); '
                'print(json.dumps({"tests":r.testsRun,"failures":len(r.failures),"errors":len(r.errors),"skips":len(r.skipped)})); '
                'sys.exit(not r.wasSuccessful() or bool(r.skipped))')
    artifacts=ROOT/json.loads((ROOT/'analysis/reimplementation/usbmon-offline/validation.json').read_text())['run_directory']
    suffix='.dylib' if platform.system()=='Darwin' else '.so'; normal=mapped/'mapped-normal'
    pyenv={**env,'M1136_USB_SIM_LIB':str(artifacts/('libsim-normal'+suffix)),
           'M1136_NATIVE_MEMORY_LIB':str(artifacts/('libmemory-normal'+suffix)),
           'M1136_MAPPED_TEST_BIN':str(normal),'M1136_MAPPED_TEST_SHA256':digest(normal)}
    modules=OLD_TESTS+['test_scanner_usb_packets','test_scanner_usb_sim','test_scanner_usb_backend','test_scanner_usbmon',
        'test_scanner_capture_io','test_scanner_usbmon_reader','test_scanner_mapped_owner','test_scanner_process_provider','test_scanner_process_boundary']
    tests=json.loads(run([sys.executable,'-c',runner(modules)],'python-all.log',environment=pyenv).stdout)
    assert tests=={'tests':867,'failures':0,'errors':0,'skips':0}
    with tempfile.TemporaryDirectory(prefix='m1136-boundary-isolated-') as temp:
        temp=Path(temp)
        for name in ['test_scanner_process_provider.py','test_scanner_usbmon.py','test_scanner_process_boundary.py']+['driver_reimplementation/'+n for n in RUNTIME]:
            target=temp/name; target.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(ROOT/name,target)
        prefix=f'import sys; sys.path.insert(0,{str(temp)!r}); '
        isoenv={k:v for k,v in env.items() if not k.startswith('M1136_') and k not in ('PYTHONPATH','PYTHONHOME')}
        iso=json.loads(run([sys.executable,'-I','-c',runner(['test_scanner_process_provider','test_scanner_process_boundary'],prefix)],
                          'isolated.log',cwd=temp,environment=isoenv).stdout)
        assert iso=={'tests':39,'failures':0,'errors':0,'skips':0}
        first=OUT/'source-first/test_scanner_process_boundary.py'
        assert ast.dump(ast.parse(first.read_text()),include_attributes=False)==ast.dump(ast.parse((ROOT/'test_scanner_process_boundary.py').read_text()),include_attributes=False)
        shutil.copy2(ROOT/BASELINE,temp/CHANGED)
        p=run([sys.executable,'-I','-c',runner(['test_scanner_process_boundary'],prefix)],'old-source-expected-failures.log',
              cwd=temp,environment=isoenv,required=False)
        regression=json.loads(p.stdout); assert p.returncode==1 and regression=={'tests':8,'failures':5,'errors':0,'skips':0}
    sources={name:digest(ROOT/name) for name in sorted(set(prior)|set(NEW))}
    for name,h in sources.items():
        if name.endswith('.py'): ast.parse((ROOT/name).read_text(),feature_version=(3,11))
        target=work/'source-snapshot'/name; target.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(ROOT/name,target)
    for name,h in {**sources,**history,**original,**binaries,**contract['reference_hashes'],**previous['synthetic_file_hashes']}.items(): assert digest(ROOT/name)==h,name
    transitions=previous['historical_source_transitions_checked']+[{'stage':'process-boundary','path':CHANGED,
        'old':transition['previous_sha256'],'new':transition['current_sha256']}]
    report={'time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),'run_directory':str(work.relative_to(ROOT)),
      'scope':'Synthetic worker interrupt-window correction; no launcher or Linux device provider added',
      'python_tests':tests,'new_python_tests':8,'isolated_python_tests':iso,'isolated_runtime_files':RUNTIME,
      'old_source_expected_failures':regression,'whole_new_test_module_ast_unchanged':True,
      'environment':{'system':platform.system(),'machine':platform.machine(),'python':platform.python_version()},
      'source_hashes':sources,'reference_hashes':contract['reference_hashes'],'prior_binary_hashes':binaries,
      'mapped_native_rerun':mapped_results,'prior_native_tests':legacy,'sanitizer_controls':controls,
      'fresh_native_or_sanitizer_builds':False,'python_process_proxy_sanitized':False,
      'intentional_revisions':{CHANGED:transition},'prior_sources_checked':len(prior),'prior_sources_unchanged':len(prior)-1,
      'original_files_checked':len(original),'historical_validation_hashes':history,'historical_source_transitions_checked':transitions,
      'first_source_hashes':{str(first.relative_to(ROOT)):digest(first)},
      'development_hashes':{str((OUT/n).relative_to(ROOT)):digest(OUT/n) for n in ('tests-before-fix.log','tests-after-fix.log')},
      'prior_synthetic_file_hashes':previous['synthetic_file_hashes'],
      'pi_contacted':False,'usb_usbmon_netlink_sysfs_accessed':False,'scan_or_service_changes':False,
      'new_public_source_downloads':False,'linux_pi_windows_runtime_tested':False,'capture_complete':False,
      'remaining':'Prestarted-Popen ownership remains a caller precondition; no partial-Popen-launch recovery or kernel reader release oracle'}
    text=json.dumps(report,indent=2)+'\n'; (work/'validation.json').write_text(text)
    if not (OUT/'validation-first.json').exists(): (OUT/'validation-first.json').write_text(text)
    (OUT/'validation.json').write_text(text); print(text)


if __name__=='__main__': main()
