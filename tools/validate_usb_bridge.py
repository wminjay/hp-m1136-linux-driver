#!/usr/bin/env python3
"""Fresh native builds + ticket/channel/bridge regression. NO USB/Pi access."""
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
from validate_native_owner import lineage,FLAGS,MODES
from validate_native_adapter import TESTS as OLD_TESTS,NATIVE as MEMORY
from validate_usb_sim_adapter import CORE,ABI,RUNTIME as PREVIOUS_RUNTIME,no_core
from inspect_usb_contract import inspect

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'analysis/reimplementation/usb-bridge'
NEW=['driver_reimplementation/scanner_usb_backend.py','driver_reimplementation/scanner_usb_bridge_demo.py',
     'test_scanner_usb_backend.py','tools/validate_usb_bridge.py']
REVISED='driver_reimplementation/scanner_usb_sim.py'
BASELINE='analysis/reimplementation/usb-bridge/baseline/'+REVISED
NEW.append(BASELINE)
RUNTIME=PREVIOUS_RUNTIME+['scanner_rows.py','scanner_bridge.py','scanner_bridge_demo.py','scanner_usb_backend.py','scanner_usb_bridge_demo.py']


def main():
    prior,history,transitions=lineage()
    for stage in ('native-owner','native-adapter','usb-contract','usb-sim-adapter'):
        path=ROOT/f'analysis/reimplementation/{stage}/validation.json'; old=json.loads(path.read_text())
        assert not old['intentional_revisions']
        for name,h in old['source_hashes'].items():
            if name in prior: assert prior[name]==h,name
            prior[name]=h
        history[str(path.relative_to(ROOT))]=digest(path)
    old_text=(ROOT/BASELINE).read_text()
    assert digest(ROOT/BASELINE)==prior[REVISED]
    expected=old_text.replace('            if self.forgotten: return\n',
        '            if self.forgotten:\n                _LIVE.pop(id(self),None) # Finish a previously interrupted metadata removal.\n                return\n')
    expected=expected.replace('            if self.closed: return\n',
        '            if self.closed:\n                _LINKS.pop(id(self),None) # Already quiescent; no new native operation.\n                return\n')
    assert expected!=old_text and (ROOT/REVISED).read_text()==expected
    changes={REVISED:{'previous_sha256':prior[REVISED],'current_sha256':digest(ROOT/REVISED),
                      'previous_snapshot':BASELINE,'reason':'Only two close early-return branches: explicitly finish interrupted removal of already-retired Python metadata; no new native calls or API changes'}}
    original=originals(ROOT); protected={**prior,**history,**original,BASELINE:prior[REVISED],REVISED:digest(ROOT/REVISED)}
    for name,h in protected.items(): assert digest(ROOT/name)==h,name
    work=OUT/'runs'/datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'); work.mkdir(parents=True)
    compiler='/usr/bin/clang' if platform.system()=='Darwin' else shutil.which('clang'); assert compiler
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
    version=run([compiler,'--version'],'compiler.log')['stdout']
    references=inspect(); (work/'reference-check.json').write_text(json.dumps(references,indent=2)+'\n')
    include=['-Idriver_reimplementation/native','-Ianalysis/reference-source/libusb-1.0.26/libusb']
    suffix='.dylib' if platform.system()=='Darwin' else '.so'
    shared=['-dynamiclib'] if platform.system()=='Darwin' else ['-shared','-fPIC']; dl=[] if platform.system()=='Darwin' else ['-ldl']
    libs={}; oldlibs={}; binaries={}; native={}
    for mode,flags in MODES.items():
        lib=work/('libsim-'+mode+suffix); exe=work/('sim-abi-'+mode); libs[mode]=lib
        run([compiler,*FLAGS,*flags,*include,*shared,CORE+'.c',ABI+'.c',*dl,'-o',lib],f'build-sim-{mode}.log')
        run([compiler,*FLAGS,*flags,include[0],'test_scanner_usb_sim_abi.c',lib,f'-Wl,-rpath,{work}',*dl,'-o',exe],f'build-sim-test-{mode}.log')
        s=run([exe],f'sim-{mode}.log')['stdout']; assert s.startswith('10 ABI scenarios; 200 serial transfers; registry empty;')
        files=[lib,exe]
        oldlib=work/('libmemory-'+mode+suffix); oldlibs[mode]=oldlib
        run([compiler,*FLAGS,*flags,*shared,*MEMORY,*dl,'-o',oldlib],f'build-old-memory-{mode}.log'); files.append(oldlib)
        oldabi=work/('old-memory-abi-'+mode)
        run([compiler,*FLAGS,*flags,'test_scanner_memory_abi.c',oldlib,f'-Wl,-rpath,{work}',*dl,'-o',oldabi],f'build-old-abi-{mode}.log')
        a=json.loads(run([oldabi],f'old-abi-{mode}.log')['stdout']); assert a['native_abi_cases']==15 and not a['owners_remaining']; files.append(oldabi)
        owner=work/('old-owner-'+mode)
        run([compiler,*FLAGS,*flags,MEMORY[0],'test_scanner_owner_native.c','-o',owner],f'build-old-owner-{mode}.log')
        o=json.loads(run([owner],f'old-owner-{mode}.log')['stdout']); assert o['native_cases']==22
        assert all(not o[k] for k in ('live_transfers','live_buffers','live_receipts')); files.append(owner)
        usb=work/('old-usb-'+mode)
        run([compiler,*FLAGS,*flags,*include,CORE+'.c','test_scanner_usb_async.c','-o',usb],f'build-old-usb-{mode}.log')
        u=run([usb],f'old-usb-{mode}.log')['stdout']; assert u.startswith('20 native async scenarios'); files.append(usb)
        native[mode]={'simulation_abi_scenarios':10,'simulation_stress_transfers':200,'simulation_registry_empty':True,
                      'memory_abi':a,'owner':o,'async_scenarios':20,'async_deliberately_retained_anomaly_slots':1,'simulation_stdout':s}
        for path in files: binaries[str(path.relative_to(ROOT))]=digest(path)
    controls={}
    for label,san,needle in [('asan','address','heap-use-after-free'),('ubsan','undefined','signed integer overflow'),('tsan','thread','ThreadSanitizer: data race')]:
        exe=work/('expected-'+label)
        run([compiler,'-std=c11','-pthread','-O0','-g','-fsanitize='+san,'tools/native_controls/'+label+'_expected_failure.c','-o',exe],f'build-control-{label}.log')
        r=run([exe],f'control-{label}-expected-failure.log',required=False)
        assert isinstance(r['exit'],int) and r['exit']!=0 and needle in r['stderr']; controls[label]={'exit':r['exit'],'diagnostic':needle}
    def runner(names,prefix=''):
        return (prefix+'import unittest,json,sys; '+f's=unittest.defaultTestLoader.loadTestsFromNames({names!r}); '
                'r=unittest.TextTestRunner(verbosity=2).run(s); '
                'print(json.dumps({"tests":r.testsRun,"failures":len(r.failures),"errors":len(r.errors),"skips":len(r.skipped)})); '
                'sys.exit(not r.wasSuccessful() or bool(r.skipped))')
    pyenv={**env,'M1136_USB_SIM_LIB':str(libs['normal']),'M1136_NATIVE_MEMORY_LIB':str(oldlibs['normal'])}
    tests=json.loads(run([sys.executable,'-c',runner(OLD_TESTS+['test_scanner_usb_packets','test_scanner_usb_sim','test_scanner_usb_backend'])],'python-all.log',environment=pyenv)['stdout'])
    assert tests=={'tests':663,'failures':0,'errors':0,'skips':0}
    demos=json.loads(run([sys.executable,'-m','driver_reimplementation.scanner_usb_bridge_demo','--library',libs['normal']],'demos.log',environment=pyenv)['stdout'])
    with tempfile.TemporaryDirectory(prefix='m1136-usb-bridge-isolated-') as temp:
        temp=Path(temp)
        names=[CORE+'.c',CORE+'.h',ABI+'.c',ABI+'.h','test_scanner_usb_backend.py']+['driver_reimplementation/'+n for n in RUNTIME]
        for name in names:
            target=temp/name; target.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(ROOT/name,target)
        shutil.copy2(ROOT/'analysis/reference-source/libusb-1.0.26/libusb/libusb.h',temp/'libusb.h')
        lib=temp/('libsim-isolated'+suffix)
        run([compiler,*FLAGS,include[0],'-I.',*shared,CORE+'.c',ABI+'.c',*dl,'-o',lib],'isolated-build.log',cwd=temp)
        prefix=f'import sys; sys.path.insert(0,{str(temp)!r}); '
        isolated_env={**env,'M1136_USB_SIM_LIB':str(lib)}
        iso=json.loads(run([sys.executable,'-I','-c',runner(['test_scanner_usb_backend'],prefix)],'isolated-tests.log',cwd=temp,environment=isolated_env)['stdout'])
        assert iso=={'tests':47,'failures':0,'errors':0,'skips':0}
        # Same native ABI/core; only this stage's initial Python adapter is old.
        name='driver_reimplementation/scanner_usb_backend.py'; shutil.copy2(OUT/'source-first'/name,temp/name)
        names=['test_scanner_usb_backend.UsbBackendTests.test_backend_deadline_includes_native_retirement',
               'test_scanner_usb_backend.UsbBackendTests.test_snapshot_delay_does_not_extend_native_pump_budget',
               'test_scanner_usb_backend.UsbBackendTests.test_interrupted_retention_removal_can_finish_on_explicit_dispose']
        r=run([sys.executable,'-I','-c',runner(names,prefix)],'before-fix-expected-failure.log',cwd=temp,environment=isolated_env,required=False)
        regression=json.loads(r['stdout']); assert r['exit']==1 and regression=={'tests':3,'failures':3,'errors':0,'skips':0}
        shutil.copy2(ROOT/name,temp/name)
        shutil.copy2(ROOT/BASELINE,temp/REVISED)
        names=['test_scanner_usb_backend.UsbBackendTests.test_native_transfer_retention_removal_can_resume',
               'test_scanner_usb_backend.UsbBackendTests.test_packet_link_retention_removal_can_resume']
        r=run([sys.executable,'-I','-c',runner(names,prefix)],'legacy-before-fix-expected-failure.log',cwd=temp,environment=isolated_env,required=False)
        legacy=json.loads(r['stdout']); assert r['exit']==1 and legacy=={'tests':2,'failures':2,'errors':0,'skips':0}
    linkage={}
    if platform.system()=='Darwin':
        for mode,lib in libs.items():
            text=run(['/usr/bin/otool','-L',lib],f'linkage-{mode}.log')['stdout']; linkage[mode]=text
            assert not any(n in text.lower() for n in ('libusb','hpmud','bb_marvell'))
    hashes={name:digest(ROOT/name) for name in sorted(set(prior)|set(NEW))}
    for name in hashes:
        if name.endswith('.py'): ast.parse((ROOT/name).read_text(),feature_version=(3,11))
        target=work/'source-snapshot'/name; target.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(ROOT/name,target)
    for name,h in {**protected,**references['references']}.items(): assert digest(ROOT/name)==h,name
    report={'time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),'run_directory':str(work.relative_to(ROOT)),
            'scope':'Native async simulation + packet reservoir + exact CallTicket + unchanged BoundedChannel/ScanBridge/rows; NO live USB',
            'environment':{'python':platform.python_version(),'system':platform.system(),'machine':platform.machine(),'compiler':version},
            'python_tests':tests,'new_python_tests':47,'prior_native_regression':native,'demos':demos,
            'sanitizer_controls':controls,'isolated_python_tests':iso,'isolated_runtime_files':RUNTIME,
            'before_fix_expected_failures':regression,'prior_layer_expected_failures':legacy,
            'revision_check':'Exact source comparison: only two explicit idempotent Python metadata-removal branches added',
            'source_hashes':hashes,'binary_hashes':binaries,
            'reference_hashes':references['references'],'dynamic_linkage':linkage,
            'first_source_hashes':{str(p.relative_to(ROOT)):digest(p) for p in (OUT/'source-first').rglob('*') if p.is_file()},
            'development_evidence_hashes':{str((OUT/n).relative_to(ROOT)):digest(OUT/n) for n in ('tests-first.log','deadline-before-fix.log','tests-reviewed.log','retention-before-fix.log','legacy-retention-before-fix.log')},
            'original_files_checked':len(original),'original_hashes_unchanged':True,'prior_sources_checked':len(prior),'prior_sources_unchanged':len(prior)-len(changes),
            'intentional_revisions':changes,'historical_validation_hashes':history,'historical_source_transitions_checked':transitions,
            'actual_sigint_tested_in_test_process':True,'libusb_header_used':True,'libusb_library_executed':False,
            'python_ctypes_process_sanitized':False,'native_shim_and_core_sanitized':True,
            'linux_runtime_tested':False,'windows_runtime_tested':False,'pi_contacted':False,'printer_contacted':False,
            'new_scan_performed':False,'service_changes':False,'claim_close_channel_reconciliation_implemented':False,
            'pre_bind_entry_interrupt_recovery_implemented':False,
            'library_lifetime':'intentional process-lifetime dlopen reference; no finalizer or forced cleanup'}
    text=json.dumps(report,indent=2)+'\n'; (work/'validation.json').write_text(text)
    if not (OUT/'validation-first.json').exists(): (OUT/'validation-first.json').write_text(text)
    (OUT/'validation.json').write_text(text); print(text)


if __name__=='__main__': main()
