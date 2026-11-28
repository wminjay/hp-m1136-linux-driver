#!/usr/bin/env python3
"""Private regular-file persistence + synthetic capture boundary validation.
No USB/usbmon/netlink/sysfs access, service operations, or live capture.
"""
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
from validate_native_owner import lineage
from validate_native_adapter import TESTS as OLD_TESTS
from validate_usb_sim_adapter import no_core
from inspect_capture_boundary import inspect

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'analysis/reimplementation/capture-io'
NEW=['driver_reimplementation/scanner_capture_store.py','driver_reimplementation/scanner_capture_boundary.py',
     'driver_reimplementation/scanner_capture_pipeline.py','driver_reimplementation/scanner_capture_demo.py',
     'test_scanner_capture_io.py','tools/inspect_capture_boundary.py','tools/validate_capture_io.py']
RUNTIME=['__init__.py','loader.py','scanner_usbmon.py','scanner_capture_store.py','scanner_capture_boundary.py',
         'scanner_capture_pipeline.py','scanner_capture_demo.py']
REGRESSIONS=['test_gate_public_identity_and_cursor_readonly','test_large_summary_nan_refused',
             'test_public_writer_configuration_readonly','test_summary_record_count_must_match_journal']


def main():
    prior,history,transitions=lineage()
    for stage in ('native-owner','native-adapter','usb-contract','usb-sim-adapter','usb-bridge','usbmon-offline'):
        path=ROOT/f'analysis/reimplementation/{stage}/validation.json'; report=json.loads(path.read_text())
        changes=report['intentional_revisions']
        for name,change in changes.items():
            assert prior[name]==change['previous_sha256']
            assert report['source_hashes'][name]==change['current_sha256']
            assert digest(ROOT/change['previous_snapshot'])==change['previous_sha256']
        for name,h in report['source_hashes'].items():
            if name in prior and prior[name]!=h:
                assert name in changes
                transitions.append({'stage':stage,'path':name,'old':prior[name],'new':h})
            prior[name]=h
        history[str(path.relative_to(ROOT))]=digest(path)
    original=originals(ROOT); protected={**prior,**history,**original}
    for name,h in protected.items(): assert digest(ROOT/name)==h,name
    work=OUT/'runs'/datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'); work.mkdir(parents=True)
    env={**os.environ,'ASAN_OPTIONS':'halt_on_error=1:symbolize=0','UBSAN_OPTIONS':'halt_on_error=1','TSAN_OPTIONS':'halt_on_error=1:symbolize=0'}
    def run(args,name,*,cwd=ROOT,environment=None,required=True,seconds=120):
        args=[str(a) for a in args]
        try:
            p=subprocess.run(args,cwd=cwd,env=environment or env,capture_output=True,text=True,timeout=seconds,preexec_fn=no_core)
            r={'exit':p.returncode,'stdout':p.stdout,'stderr':p.stderr}
        except subprocess.TimeoutExpired as e:
            def text(x): return x.decode(errors='replace') if isinstance(x,bytes) else x or ''
            r={'exit':'timeout','stdout':text(e.stdout),'stderr':text(e.stderr)}
        (work/name).write_text(json.dumps({'command':args,'exit':r['exit']},indent=2)+'\n--- stderr ---\n'+r['stderr']+'\n--- stdout ---\n'+r['stdout'])
        if required: assert r['exit']==0,(name,r['exit'])
        return r
    contract=inspect(); (work/'static-evidence.json').write_text(json.dumps(contract,indent=2)+'\n')
    previous=json.loads((ROOT/'analysis/reimplementation/usbmon-offline/validation.json').read_text())
    bridge=json.loads((ROOT/'analysis/reimplementation/usb-bridge/validation.json').read_text())
    binaries={**previous['binary_hashes'],**previous['prior_binary_hashes']}
    for name,h in binaries.items(): assert digest(ROOT/name)==h,name
    oldwork=ROOT/bridge['run_directory']; native={}
    for mode in ('normal','asan_ubsan','tsan'):
        results={}
        for name,prefix in [('sim-abi-','10 ABI scenarios'),('old-usb-','20 native async scenarios'),('old-memory-abi-',None),('old-owner-',None)]:
            output=run([oldwork/(name+mode)],name+mode+'.log')['stdout']
            if prefix: assert output.startswith(prefix)
            else:
                facts=json.loads(output)
                if name=='old-memory-abi-': assert facts['native_abi_cases']==15 and not facts['owners_remaining']
                else: assert facts['native_cases']==22 and all(not facts[k] for k in ('live_transfers','live_buffers','live_receipts'))
            results[name]=output
        native[mode]=results
    controls={}
    for label,needle in [('asan','heap-use-after-free'),('ubsan','signed integer overflow'),('tsan','ThreadSanitizer: data race')]:
        path=oldwork/('expected-'+label); assert digest(path)==previous['sanitizer_controls'][label]['binary_sha256']
        r=run([path],label+'-expected-failure.log',required=False)
        assert isinstance(r['exit'],int) and r['exit']!=0 and needle in r['stderr']
        controls[label]={'exit':r['exit'],'diagnostic':needle,'binary_sha256':digest(path)}
    def runner(names,prefix=''):
        return (prefix+'import unittest,json,sys; '+f's=unittest.defaultTestLoader.loadTestsFromNames({names!r}); '
                'r=unittest.TextTestRunner(verbosity=2).run(s); '
                'print(json.dumps({"tests":r.testsRun,"failures":len(r.failures),"errors":len(r.errors),"skips":len(r.skipped)})); '
                'sys.exit(not r.wasSuccessful() or bool(r.skipped))')
    artifact=ROOT/previous['run_directory']; suffix='.dylib' if platform.system()=='Darwin' else '.so'
    pyenv={**env,'M1136_USB_SIM_LIB':str(artifact/('libsim-normal'+suffix)),
           'M1136_NATIVE_MEMORY_LIB':str(artifact/('libmemory-normal'+suffix))}
    modules=OLD_TESTS+['test_scanner_usb_packets','test_scanner_usb_sim','test_scanner_usb_backend','test_scanner_usbmon','test_scanner_capture_io']
    tests=json.loads(run([sys.executable,'-c',runner(modules)],'python-all.log',environment=pyenv)['stdout'])
    assert tests=={'tests':776,'failures':0,'errors':0,'skips':0}
    private=work/'demo-private'; private.mkdir(mode=0o700)
    demo=json.loads(run([sys.executable,'-m','driver_reimplementation.scanner_capture_demo','--output-parent',private],'demo.log')['stdout'])
    assert demo['inspection']['file_consistent'] and not demo['inspection']['capture_complete'] and not demo['foreign_payload_persisted']
    with tempfile.TemporaryDirectory(prefix='m1136-capture-io-isolated-') as temp:
        temp=Path(temp)
        for name in ['test_scanner_capture_io.py','test_scanner_usbmon.py']+['driver_reimplementation/'+n for n in RUNTIME]:
            dst=temp/name; dst.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(ROOT/name,dst)
        prefix=f'import sys; sys.path.insert(0,{str(temp)!r}); '
        isolated_env={k:v for k,v in env.items() if k not in ('M1136_USB_SIM_LIB','M1136_NATIVE_MEMORY_LIB')}
        iso=json.loads(run([sys.executable,'-I','-c',runner(['test_scanner_capture_io'],prefix)],'isolated-tests.log',cwd=temp,environment=isolated_env)['stdout'])
        assert iso=={'tests':57,'failures':0,'errors':0,'skips':0}
        baseline=OUT/'source-first'
        def methods(path):
            cls=next(n for n in ast.parse(path.read_text()).body if isinstance(n,ast.ClassDef) and n.name=='CaptureIOTests')
            return {n.name:ast.dump(n,include_attributes=False) for n in cls.body if isinstance(n,ast.FunctionDef)}
        first=methods(baseline/'test_scanner_capture_io.py'); current=methods(ROOT/'test_scanner_capture_io.py')
        for name in REGRESSIONS: assert first[name]==current[name],name
        for name in ('scanner_capture_store.py','scanner_capture_boundary.py','scanner_capture_pipeline.py'):
            shutil.copy2(baseline/'driver_reimplementation'/name,temp/'driver_reimplementation'/name)
        r=run([sys.executable,'-I','-c',runner(['test_scanner_capture_io.CaptureIOTests.'+n for n in REGRESSIONS],prefix)],
              'before-fix-expected-failure.log',cwd=temp,environment=isolated_env,required=False)
        regression=json.loads(r['stdout']); assert r['exit']==1 and regression=={'tests':4,'failures':4,'errors':0,'skips':0}
    hashes={name:digest(ROOT/name) for name in sorted(set(prior)|set(NEW))}
    for name,h in hashes.items():
        if name.endswith('.py'): ast.parse((ROOT/name).read_text(),feature_version=(3,11))
        dst=work/'source-snapshot'/name; dst.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(ROOT/name,dst)
    for name,h in {**protected,**contract['reference_hashes'],**binaries}.items(): assert digest(ROOT/name)==h,name
    evidence={str(p.relative_to(ROOT)):digest(p) for p in private.rglob('*') if p.is_file()}
    report={'time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),'run_directory':str(work.relative_to(ROOT)),
            'scope':'REAL private regular files, synthetic immutable rings/uevent observations; no live receiver or capture',
            'environment':{'python':platform.python_version(),'system':platform.system(),'machine':platform.machine()},
            'python_tests':tests,'new_python_tests':57,'isolated_python_tests':iso,'isolated_runtime_files':RUNTIME,
            'before_fix_expected_failures':regression,'regression_methods_ast_unchanged':True,
            'static_source_checks':contract['checks'],'reference_hashes':contract['reference_hashes'],'demo':demo,
            'prior_native_binaries_rerun':native,'prior_binary_hashes':binaries,'sanitizer_controls':controls,
            'fresh_native_builds':False,'fresh_sanitizer_builds':False,'python_ctypes_or_file_pipeline_sanitized':False,
            'source_hashes':hashes,'synthetic_file_hashes':evidence,
            'first_source_hashes':{str(p.relative_to(ROOT)):digest(p) for p in baseline.rglob('*') if p.is_file()},
            'development_evidence_hashes':{str((OUT/n).relative_to(ROOT)):digest(OUT/n) for n in ('tests-first.log','tests-reviewed.log')},
            'original_files_checked':len(original),'original_hashes_unchanged':True,'prior_sources_checked':len(prior),'prior_sources_unchanged':len(prior),
            'intentional_revisions':{},'historical_validation_hashes':history,'historical_source_transitions_checked':transitions,
            'real_private_file_io_tested':True,'real_test_child_sigkill_tested':True,'disk_full_fault_injected':True,'actual_disk_filled':False,
            'pi_contacted':False,'printer_contacted':False,'new_scan_performed':False,'service_changes':False,
            'live_usbmon_or_netlink_receiver_implemented':False,'usbmon_or_netlink_opened':False,'sysfs_accessed':False,
            'kernel_code_executed':False,'capture_completeness_proved':False,'power_loss_durability_proved':False,
            'linux_runtime_tested':False,'windows_runtime_tested':False,
            'descriptor_uncertainty_policy':'No blind retry/close or fd enumeration; unknown acquisition/close needs process-scope cleanup; no finalizer'}
    text=json.dumps(report,indent=2)+'\n'; (work/'validation.json').write_text(text)
    if not (OUT/'validation-first.json').exists(): (OUT/'validation-first.json').write_text(text)
    (OUT/'validation.json').write_text(text); print(text)


if __name__=='__main__': main()
