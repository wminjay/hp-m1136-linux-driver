#!/usr/bin/env python3
"""Offline usbmon selector/parser validation; no capture, /dev, sysfs or SSH."""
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
from validate_native_owner import lineage,FLAGS
from validate_native_adapter import TESTS as OLD_TESTS,NATIVE as MEMORY
from validate_usb_sim_adapter import CORE,ABI as SIM_ABI,no_core
from inspect_usbmon_contract import inspect

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'analysis/reimplementation/usbmon-offline'
NEW=['driver_reimplementation/scanner_usbmon.py','driver_reimplementation/scanner_usbmon_demo.py',
     'test_scanner_usbmon.py','test_usbmon_layout.c','tools/inspect_usbmon_contract.py','tools/validate_usbmon_offline.py']
RUNTIME=['__init__.py','loader.py','scanner_usbmon.py','scanner_usbmon_demo.py']
REGRESSIONS=['test_configuration_cannot_be_reassigned_mid_epoch','test_record_limit_preserves_selected_target_header',
             'test_stats_budget_reserves_final_observation','test_summary_does_not_expose_mutable_stats_storage']


def main():
    prior,history,transitions=lineage()
    for stage in ('native-owner','native-adapter','usb-contract','usb-sim-adapter','usb-bridge'):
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
    compiler='/usr/bin/clang' if platform.system()=='Darwin' else shutil.which('clang'); assert compiler
    version=run([compiler,'--version'],'compiler.log')['stdout']
    contract=inspect(); (work/'static-evidence.json').write_text(json.dumps(contract,indent=2)+'\n')
    suffix='.dylib' if platform.system()=='Darwin' else '.so'; shared=['-dynamiclib'] if platform.system()=='Darwin' else ['-shared','-fPIC']
    dl=[] if platform.system()=='Darwin' else ['-ldl']; include=['-Idriver_reimplementation/native','-Ianalysis/reference-source/libusb-1.0.26/libusb']
    lib=work/('libsim-normal'+suffix); memory=work/('libmemory-normal'+suffix)
    run([compiler,*FLAGS,*include,*shared,CORE+'.c',SIM_ABI+'.c',*dl,'-o',lib],'build-sim.log')
    run([compiler,*FLAGS,*shared,*MEMORY,*dl,'-o',memory],'build-memory.log')
    probe=work/'usbmon-layout'
    run([compiler,'-std=c11','-Wall','-Wextra','-Werror','-pedantic','test_usbmon_layout.c','-o',probe],'build-layout.log')
    layout=json.loads(run([probe],'layout.log')['stdout'])
    sys.path.insert(0,str(ROOT))
    from driver_reimplementation.scanner_usbmon import ABI,decode_header
    h=decode_header(bytes.fromhex(layout['header_hex']),ABI(layout['byteorder'],layout['pointer_bits'],'native-fixture-NOT-Pi'))
    assert layout['size']==64 and (h.urb,h.seconds,h.microseconds,h.status,h.length,h.captured)==(0x8877665544332211,-2,999999,-110,3,3)
    assert (h.endpoint,h.address,h.bus,h.setup_flag,h.data_flag)==(0x85,7,1,45,0)
    # Re-run the exact hash-checked prior C binaries. No old validator is run,
    # and no old report is rewritten. These are NOT fresh sanitizer builds.
    previous=json.loads((ROOT/'analysis/reimplementation/usb-bridge/validation.json').read_text())
    oldwork=ROOT/previous['run_directory']; old_native={}
    for name,hsh in previous['binary_hashes'].items(): assert digest(ROOT/name)==hsh,name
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
        old_native[mode]=results
    controls={}
    for label,needle in [('asan','heap-use-after-free'),('ubsan','signed integer overflow'),('tsan','ThreadSanitizer: data race')]:
        path=oldwork/('expected-'+label)
        r=run([path],label+'-expected-failure.log',required=False)
        assert isinstance(r['exit'],int) and r['exit']!=0 and needle in r['stderr']
        controls[label]={'exit':r['exit'],'diagnostic':needle,'binary_sha256':digest(path)}
    def runner(names,prefix=''):
        return (prefix+'import unittest,json,sys; '+f's=unittest.defaultTestLoader.loadTestsFromNames({names!r}); '
                'r=unittest.TextTestRunner(verbosity=2).run(s); '
                'print(json.dumps({"tests":r.testsRun,"failures":len(r.failures),"errors":len(r.errors),"skips":len(r.skipped)})); '
                'sys.exit(not r.wasSuccessful() or bool(r.skipped))')
    pyenv={**env,'M1136_USB_SIM_LIB':str(lib),'M1136_NATIVE_MEMORY_LIB':str(memory)}
    modules=OLD_TESTS+['test_scanner_usb_packets','test_scanner_usb_sim','test_scanner_usb_backend','test_scanner_usbmon']
    tests=json.loads(run([sys.executable,'-c',runner(modules)],'python-all.log',environment=pyenv)['stdout'])
    assert tests=={'tests':719,'failures':0,'errors':0,'skips':0}
    demo=json.loads(run([sys.executable,'-m','driver_reimplementation.scanner_usbmon_demo'],'demo.log')['stdout'])
    assert demo['observed_records_consistent'] and not demo['capture_complete']
    with tempfile.TemporaryDirectory(prefix='m1136-usbmon-offline-') as temp:
        temp=Path(temp)
        for name in ['test_scanner_usbmon.py']+['driver_reimplementation/'+n for n in RUNTIME]:
            dst=temp/name; dst.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(ROOT/name,dst)
        prefix=f'import sys; sys.path.insert(0,{str(temp)!r}); '
        isolated_env={k:v for k,v in env.items() if k not in ('M1136_USB_SIM_LIB','M1136_NATIVE_MEMORY_LIB')}
        iso=json.loads(run([sys.executable,'-I','-c',runner(['test_scanner_usbmon'],prefix)],'isolated-tests.log',cwd=temp,environment=isolated_env)['stdout'])
        assert iso=={'tests':56,'failures':0,'errors':0,'skips':0}
        # Four regression methods are unchanged. Use the matching first-pass
        # fixture metadata because this developing stage later added explicit
        # descriptor/configuration/endpoint identity fields, NOT to hide API errors.
        baseline=OUT/'source-first'
        def methods(path):
            tree=ast.parse(path.read_text()); cls=next(x for x in tree.body if isinstance(x,ast.ClassDef) and x.name=='UsbmonTests')
            return {x.name:ast.dump(x,include_attributes=False) for x in cls.body if isinstance(x,ast.FunctionDef)}
        oldmethods=methods(baseline/'test_scanner_usbmon.py'); newmethods=methods(ROOT/'test_scanner_usbmon.py')
        for name in REGRESSIONS: assert oldmethods[name]==newmethods[name],name
        for name in ('driver_reimplementation/scanner_usbmon.py','test_scanner_usbmon.py'): shutil.copy2(baseline/name,temp/name)
        r=run([sys.executable,'-I','-c',runner(['test_scanner_usbmon.UsbmonTests.'+n for n in REGRESSIONS],prefix)],
              'before-fix-expected-failure.log',cwd=temp,environment=isolated_env,required=False)
        regressions=json.loads(r['stdout']); assert r['exit']==1 and regressions=={'tests':4,'failures':4,'errors':0,'skips':0}
    hashes={name:digest(ROOT/name) for name in sorted(set(prior)|set(NEW))}
    for name,hsh in hashes.items():
        if name.endswith('.py'): ast.parse((ROOT/name).read_text(),feature_version=(3,11))
        dst=work/'source-snapshot'/name; dst.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(ROOT/name,dst)
    for name,hsh in {**protected,**contract['reference_hashes']}.items(): assert digest(ROOT/name)==hsh,name
    binaries={str(p.relative_to(ROOT)):digest(p) for p in (lib,memory,probe)}
    report={'time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),'run_directory':str(work.relative_to(ROOT)),
            'scope':'Offline copied usbmon 64-byte records, selective in-memory evidence, conservative URB pairing; NOT a live recorder',
            'environment':{'python':platform.python_version(),'system':platform.system(),'machine':platform.machine(),'compiler':version},
            'python_tests':tests,'new_python_tests':56,'isolated_python_tests':iso,'isolated_runtime_files':RUNTIME,
            'layout_probe':layout,'layout_probe_is_native_mac_not_pi':platform.system()=='Darwin','static_source_checks':contract['checks'],
            'before_fix_expected_failures':regressions,'regression_methods_ast_unchanged':True,'demo':demo,
            'prior_native_binaries_rerun':old_native,'fresh_sanitizer_builds':False,'sanitizer_controls':controls,
            'source_hashes':hashes,'binary_hashes':binaries,'prior_binary_hashes':previous['binary_hashes'],
            'reference_hashes':contract['reference_hashes'],
            'first_source_hashes':{str(p.relative_to(ROOT)):digest(p) for p in baseline.rglob('*') if p.is_file()},
            'development_evidence_hashes':{str((OUT/n).relative_to(ROOT)):digest(OUT/n) for n in ('tests-first.log','tests-reviewed.log')},
            'original_files_checked':len(original),'original_hashes_unchanged':True,'prior_sources_checked':len(prior),'prior_sources_unchanged':len(prior),
            'intentional_revisions':{},'historical_validation_hashes':history,'historical_source_transitions_checked':transitions,
            'pi_contacted':False,'printer_contacted':False,'new_scan_performed':False,'service_changes':False,
            'live_recorder_implemented':False,'usbmon_opened':False,'kernel_code_executed':False,
            'actual_capture_or_captured_scan_fixtures_used':False,'capture_completeness_proved':False,
            'drop_counter_blind_error_path_found':True,'python_ctypes_process_sanitized':False,
            'linux_runtime_tested':False,'windows_runtime_tested':False}
    text=json.dumps(report,indent=2)+'\n'; (work/'validation.json').write_text(text)
    if not (OUT/'validation-first.json').exists(): (OUT/'validation-first.json').write_text(text)
    (OUT/'validation.json').write_text(text); print(text)


if __name__=='__main__': main()
