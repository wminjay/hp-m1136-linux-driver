#!/usr/bin/env python3
"""Own compiled memory provider + ctypes + bridge; strictly NO device access."""
import ast
import datetime
import json
import os
from pathlib import Path
import platform
import resource
import shutil
import subprocess
import sys
import tempfile
from reimplementation_provenance import digest,originals
from validate_native_owner import lineage,FLAGS,MODES
from validate_scan_completion import TESTS as PRIOR_TESTS

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'analysis/reimplementation/native-adapter'
TESTS=PRIOR_TESTS+['test_scanner_native_adapter']
NATIVE=['driver_reimplementation/native/scanner_owner.c','driver_reimplementation/native/scanner_memory_abi.c']
HEADERS=['driver_reimplementation/native/scanner_owner.h','driver_reimplementation/native/scanner_memory_abi.h']
RUNTIME=['__init__.py','loader.py','scanner_settings.py','scanner_wire.py','scanner_rows.py',
         'scanner_session.py','scanner_transport.py','scanner_transport_simulation.py','scanner_completion.py',
         'scanner_bridge.py','scanner_bridge_demo.py','scanner_native_memory.py','scanner_native_demo.py']
NEW=[NATIVE[1],HEADERS[1],'driver_reimplementation/scanner_native_memory.py',
     'driver_reimplementation/scanner_native_demo.py','test_scanner_native_adapter.py','test_scanner_memory_abi.c',
     'tools/validate_native_adapter.py']


def no_core(): resource.setrlimit(resource.RLIMIT_CORE,(0,0))


def main():
    prior,history,transitions=lineage()
    p=ROOT/'analysis/reimplementation/native-owner/validation.json'; old=json.loads(p.read_text())
    assert not old['intentional_revisions']
    for name,expected in old['source_hashes'].items():
        if name in prior: assert prior[name]==expected,name
        prior[name]=expected
    history[str(p.relative_to(ROOT))]=digest(p)
    original=originals(ROOT)
    for name,expected in {**prior,**history,**original}.items(): assert digest(ROOT/name)==expected,name
    stamp=datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    work=OUT/'runs'/stamp; work.mkdir(parents=True)
    compiler=os.environ.get('CC','/usr/bin/clang' if platform.system()=='Darwin' else shutil.which('clang'))
    assert compiler
    env={**os.environ,'ASAN_OPTIONS':'halt_on_error=1:symbolize=0',
         'UBSAN_OPTIONS':'halt_on_error=1','TSAN_OPTIONS':'halt_on_error=1:symbolize=0'}
    def run(args,name,*,cwd=ROOT,required=True,environment=None,seconds=90):
        args=[str(a) for a in args]
        try:
            r=subprocess.run(args,cwd=cwd,env=environment or env,capture_output=True,text=True,
                             timeout=seconds,preexec_fn=no_core)
            result={'exit':r.returncode,'stdout':r.stdout,'stderr':r.stderr}
        except subprocess.TimeoutExpired as e:
            def text(s): return s.decode(errors='replace') if isinstance(s,bytes) else s or ''
            result={'exit':'timeout','stdout':text(e.stdout),'stderr':text(e.stderr)}
        (work/name).write_text(json.dumps({'command':args,'exit':result['exit']},indent=2)+
                              '\n--- stderr ---\n'+result['stderr']+'\n--- stdout ---\n'+result['stdout'])
        if required: assert result['exit']==0,(name,result['exit'])
        return result
    version=run([compiler,'--version'],'compiler.log')['stdout']
    suffix='.dylib' if platform.system()=='Darwin' else '.so'
    shared=['-dynamiclib'] if platform.system()=='Darwin' else ['-shared','-fPIC']
    dl=[] if platform.system()=='Darwin' else ['-ldl']
    binaries={}; suites={}; libraries={}
    for mode,flags in MODES.items():
        lib=work/('libmemory-'+mode+suffix); exe=work/('abi-'+mode)
        run([compiler,*FLAGS,*flags,*shared,*NATIVE,*dl,'-o',lib],f'build-library-{mode}.log')
        run([compiler,*FLAGS,*flags,'test_scanner_memory_abi.c',lib,f'-Wl,-rpath,{work}',*dl,'-o',exe],
            f'build-abi-{mode}.log')
        suites[mode]=json.loads(run([exe],f'abi-{mode}.log')['stdout'])
        assert suites[mode]=={'native_abi_cases':15,'stress_transfers':200,'owners_remaining':0}
        libraries[mode]=lib
        for f in (lib,exe): binaries[str(f.relative_to(ROOT))]=digest(f)
    # The previous 22 native owner scenarios are rerun directly, WITHOUT
    # rerunning/overwriting their historical validation.json.
    exe=work/'owner-regression'
    run([compiler,*FLAGS,*MODES['asan_ubsan'],NATIVE[0],'test_scanner_owner_native.c','-o',exe],'owner-build.log')
    owner=json.loads(run([exe],'owner-regression.log')['stdout'])
    assert owner['native_cases']==22 and not owner['live_transfers'] and not owner['live_buffers'] and not owner['live_receipts']
    controls={}
    for label,flag,needle in [('asan','address','heap-use-after-free'),('ubsan','undefined','signed integer overflow'),
                             ('tsan','thread','ThreadSanitizer: data race')]:
        exe=work/('expected-'+label)
        run([compiler,'-std=c11','-pthread','-O0','-g','-fsanitize='+flag,
             ROOT/'tools/native_controls'/f'{label}_expected_failure.c','-o',exe],f'control-{label}-build.log')
        result=run([exe],f'control-{label}-expected-failure.log',required=False)
        assert isinstance(result['exit'],int) and result['exit']!=0 and needle in result['stderr']
        controls[label]={'expected_failure_exit':result['exit'],'diagnostic':needle}
    pyenv={**env,'M1136_NATIVE_MEMORY_LIB':str(libraries['normal'])}
    runner=('import unittest,json,sys; '
            f's=unittest.defaultTestLoader.loadTestsFromNames({TESTS!r}); '
            'r=unittest.TextTestRunner(verbosity=2).run(s); '
            'n=unittest.defaultTestLoader.loadTestsFromName("test_scanner_native_adapter").countTestCases(); '
            'print(json.dumps({"tests":r.testsRun,"new_native_adapter_tests":n,"failures":len(r.failures),'
            '"errors":len(r.errors),"skips":len(r.skipped)})); '
            'sys.exit(not r.wasSuccessful() or bool(r.skipped))')
    tests=json.loads(run([sys.executable,'-c',runner],'python-all.log',environment=pyenv)['stdout'])
    assert tests['tests']==511+tests['new_native_adapter_tests']
    demo=json.loads(run([sys.executable,'-m','driver_reimplementation.scanner_native_demo','--library',libraries['normal']],
                       'demo.log',environment=pyenv)['stdout'])
    assert demo['normal']['commands']==[0,7,2,1]
    assert demo['cancelled_write']['scanner_ownership']=='possible' and demo['cancelled_write']['local_lease']=='none'
    assert demo['late_read']['phase']=='failed' and not demo['late_read']['replayed_to_failed_session']
    (work/'demo.json').write_text(json.dumps(demo,indent=2)+'\n')
    with tempfile.TemporaryDirectory(prefix='m1136-native-adapter-isolated-') as temp:
        temp=Path(temp)
        for name in [*NATIVE,*HEADERS,'test_scanner_native_adapter.py']+[f'driver_reimplementation/{n}' for n in RUNTIME]:
            target=temp/name; target.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(ROOT/name,target)
        lib=temp/('libmemory-isolated'+suffix)
        run([compiler,*FLAGS,*shared,*NATIVE,*dl,'-o',lib],'isolated-build.log',cwd=temp)
        prefix=f'import sys; sys.path.insert(0,{str(temp)!r}); '
        code=(prefix+'import unittest,json; s=unittest.defaultTestLoader.loadTestsFromName("test_scanner_native_adapter"); '
              'r=unittest.TextTestRunner(verbosity=2).run(s); print(json.dumps({"tests":r.testsRun,"skips":len(r.skipped)})); '
              'sys.exit(not r.wasSuccessful() or bool(r.skipped))')
        iso=json.loads(run([sys.executable,'-I','-c',code],'isolated-tests.log',cwd=temp,
                          environment={**env,'M1136_NATIVE_MEMORY_LIB':str(lib)})['stdout'])
        assert iso=={'tests':tests['new_native_adapter_tests'],'skips':0}
        code=prefix+f'from driver_reimplementation.scanner_native_memory import load_memory_library; from driver_reimplementation.scanner_native_demo import run; import json; print(json.dumps(run(load_memory_library({str(lib)!r}))))'
        isolated_demo=json.loads(run([sys.executable,'-I','-c',code],'isolated-demo.log',cwd=temp)['stdout'])
        assert isolated_demo==demo
    first_path=OUT/'validation-first.json'
    first=json.loads(first_path.read_text()); first_hash=digest(first_path)
    first_sources=ROOT/first['run_directory']/'source-snapshot'
    with tempfile.TemporaryDirectory(prefix='m1136-native-adapter-before-fix-') as temp:
        temp=Path(temp)
        for name in RUNTIME:
            relative='driver_reimplementation/'+name
            assert digest(first_sources/relative)==first['source_hashes'][relative]
            target=temp/relative; target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(first_sources/relative,target)
        for relative in NATIVE+HEADERS:
            assert digest(first_sources/relative)==first['source_hashes'][relative]
            target=temp/relative; target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(first_sources/relative,target)
        baseline_lib=temp/('libmemory-baseline'+suffix)
        run([compiler,*FLAGS,*shared,*NATIVE,*dl,'-o',baseline_lib],'regression-baseline-build.log',cwd=temp)
        shutil.copy2(ROOT/'test_scanner_native_adapter.py',temp/'test_scanner_native_adapter.py')
        names=['test_scanner_native_adapter.NativeAdapterTests.test_native_deadline_fact_not_hidden_by_outer_clock',
               'test_scanner_native_adapter.NativeAdapterTests.test_native_error_survives_invalid_count',
               'test_scanner_native_adapter.NativeAdapterTests.test_controller_uses_thread_object_not_recyclable_numeric_id']
        code=(f'import sys; sys.path.insert(0,{str(temp)!r}); import unittest,json; '
              f's=unittest.defaultTestLoader.loadTestsFromNames({names!r}); '
              'r=unittest.TextTestRunner(verbosity=2).run(s); '
              'print(json.dumps({"tests":r.testsRun,"failures":len(r.failures),"errors":len(r.errors)})); '
              'sys.exit(not r.wasSuccessful())')
        result=run([sys.executable,'-I','-c',code],'regression-before-fix.log',cwd=temp,required=False,
                   environment={**env,'M1136_NATIVE_MEMORY_LIB':str(baseline_lib)})
        regression=json.loads(result['stdout'])
        assert result['exit']==1 and regression=={'tests':3,'failures':3,'errors':0}
    assert digest(first_path)==first_hash
    # Record dependencies. There is no libusb/HP plugin link, nor any native
    # callback from worker into Python. This is not a syscall/device audit.
    linkage={}
    if platform.system()=='Darwin':
        for mode,lib in libraries.items():
            value=run(['/usr/bin/otool','-L',lib],f'linkage-{mode}.log')['stdout']; linkage[mode]=value
            assert not any(s in value.lower() for s in ('libusb','hpmud','bb_marvell'))
    hashes={name:digest(ROOT/name) for name in sorted(set(prior)|set(NEW))}
    for name in hashes:
        if name.endswith('.py'): ast.parse((ROOT/name).read_text(),feature_version=(3,11))
        target=work/'source-snapshot'/name; target.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(ROOT/name,target)
    for name,expected in {**prior,**history,**original}.items(): assert digest(ROOT/name)==expected,name
    report={'time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),
        'scope':'Python bridge/ctypes to our native device-free C memory provider; NO USB backend',
        'run_directory':str(work.relative_to(ROOT)),'memory_library':str(libraries['normal'].relative_to(ROOT)),
        'environment':{'python':platform.python_version(),'system':platform.system(),'machine':platform.machine(),'compiler':version},
        'python_unit_tests':tests,'native_abi_suites':suites,'previous_native_owner_regression':owner,
        'first_validation_sha256':first_hash,'regression_before_fix_expected_failures':regression,
        'sanitizer_controls':controls,'python_ctypes_process_sanitized':False,
        'native_abi_harness_sanitized':True,'actual_sigint_tested_in_test_process':True,
        'isolated_python_tests':iso,'isolated_runtime_files':RUNTIME,
        'original_files_checked':len(original),'original_hashes_unchanged':True,
        'prior_sources_checked':len(prior),'prior_sources_unchanged':len(prior),'intentional_revisions':{},
        'historical_validation_hashes':history,'historical_source_transitions_checked':transitions,
        'source_hashes':hashes,'binary_hashes':binaries,'dynamic_linkage':linkage,
        'our_native_code_executed':True,'vendor_binary_executed':False,'printer_contacted':False,'pi_contacted':False,
        'usb_backend_implemented':False,'windows_abi_implemented':False,'linux_runtime_tested':False,
        'library_pin':'intentional process-lifetime dlopen reference, never claimed unloaded',
        'claim_close_interrupt_reconciliation_into_channel_implemented':False}
    (work/'validation.json').write_text(json.dumps(report,indent=2)+'\n')
    (OUT/'validation.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__': main()
