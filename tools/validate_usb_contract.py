#!/usr/bin/env python3
"""Offline contract/packet tests. Never initializes libusb or contacts a device."""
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
from validate_native_adapter import TESTS as PRIOR_TESTS,NATIVE as MEMORY_SOURCES,RUNTIME
from inspect_usb_contract import inspect

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'analysis/reimplementation/usb-contract'
USB='driver_reimplementation/native/scanner_usb_async'
NEW=[USB+'.h',USB+'.c','driver_reimplementation/scanner_usb_packets.py','test_scanner_usb_async.c',
     'test_scanner_usb_packets.py','tools/inspect_usb_contract.py','tools/validate_usb_contract.py']


def no_core(): resource.setrlimit(resource.RLIMIT_CORE,(0,0))


def main():
    prior,history,transitions=lineage()
    for stage in ('native-owner','native-adapter'):
        p=ROOT/f'analysis/reimplementation/{stage}/validation.json'; old=json.loads(p.read_text())
        assert not old['intentional_revisions']
        for name,expected in old['source_hashes'].items():
            if name in prior: assert prior[name]==expected,name
            prior[name]=expected
        history[str(p.relative_to(ROOT))]=digest(p)
    original=originals(ROOT)
    protected={**original,**prior,**history}
    for name,expected in protected.items(): assert digest(ROOT/name)==expected,name
    work=OUT/'runs'/datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'); work.mkdir(parents=True)
    compiler='/usr/bin/clang' if platform.system()=='Darwin' else shutil.which('clang'); assert compiler
    env={**os.environ,'ASAN_OPTIONS':'halt_on_error=1:symbolize=0','UBSAN_OPTIONS':'halt_on_error=1','TSAN_OPTIONS':'halt_on_error=1:symbolize=0'}
    def run(args,name,*,cwd=ROOT,environment=None,required=True,seconds=120):
        args=[str(x) for x in args]
        try:
            p=subprocess.run(args,cwd=cwd,env=environment or env,capture_output=True,text=True,timeout=seconds,preexec_fn=no_core)
            result={'exit':p.returncode,'stdout':p.stdout,'stderr':p.stderr}
        except subprocess.TimeoutExpired as e:
            def text(x): return x.decode(errors='replace') if isinstance(x,bytes) else x or ''
            result={'exit':'timeout','stdout':text(e.stdout),'stderr':text(e.stderr)}
        (work/name).write_text(json.dumps({'command':args,'exit':result['exit']},indent=2)+'\n--- stderr ---\n'+result['stderr']+'\n--- stdout ---\n'+result['stdout'])
        if required: assert result['exit']==0,(name,result['exit'])
        return result
    version=run([compiler,'--version'],'compiler.log')['stdout']
    evidence=inspect(); (work/'static-evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
    include=['-Idriver_reimplementation/native','-Ianalysis/reference-source/libusb-1.0.26/libusb']
    suffix='.dylib' if platform.system()=='Darwin' else '.so'
    shared=['-dynamiclib'] if platform.system()=='Darwin' else ['-shared','-fPIC']
    dl=[] if platform.system()=='Darwin' else ['-ldl']
    binaries={}; native={}; libraries={}; previous={}
    for mode,flags in MODES.items():
        exe=work/('usb-'+mode)
        run([compiler,*FLAGS,*flags,*include,USB+'.c','test_scanner_usb_async.c','-o',exe],f'usb-build-{mode}.log')
        output=run([exe],f'usb-{mode}.log')['stdout']
        assert output.startswith('20 native async scenarios passed; 40 status/count combinations; 200 serial transfers;')
        native[mode]={'scenarios':20,'deliberately_retained_anomaly_slots':1,'status_count_combinations':40,'stress_transfers':200,'stdout':output}
        binaries[str(exe.relative_to(ROOT))]=digest(exe)
        # Rerun existing native suites directly; NEVER rerun their fixed-output validators.
        lib=work/('libmemory-'+mode+suffix); libraries[mode]=lib
        run([compiler,*FLAGS,*flags,*shared,*MEMORY_SOURCES,*dl,'-o',lib],f'old-memory-build-{mode}.log')
        abi=work/('old-abi-'+mode)
        run([compiler,*FLAGS,*flags,'test_scanner_memory_abi.c',lib,f'-Wl,-rpath,{work}',*dl,'-o',abi],f'old-abi-build-{mode}.log')
        abi_result=json.loads(run([abi],f'old-abi-{mode}.log')['stdout']); assert abi_result['native_abi_cases']==15 and abi_result['owners_remaining']==0
        owner=work/('old-owner-'+mode)
        run([compiler,*FLAGS,*flags,'driver_reimplementation/native/scanner_owner.c','test_scanner_owner_native.c','-o',owner],f'old-owner-build-{mode}.log')
        owner_result=json.loads(run([owner],f'old-owner-{mode}.log')['stdout']); assert owner_result['native_cases']==22
        assert all(owner_result[k]==0 for k in ('live_transfers','live_buffers','live_receipts'))
        previous[mode]={'abi':abi_result,'owner':owner_result}
        for path in (lib,abi,owner): binaries[str(path.relative_to(ROOT))]=digest(path)
    controls={}
    for label,sanitizer,needle in [('asan','address','heap-use-after-free'),('ubsan','undefined','signed integer overflow'),('tsan','thread','ThreadSanitizer: data race')]:
        exe=work/('expected-'+label)
        run([compiler,'-std=c11','-pthread','-O0','-g','-fsanitize='+sanitizer,'tools/native_controls/'+label+'_expected_failure.c','-o',exe],f'control-{label}-build.log')
        result=run([exe],f'control-{label}-expected-failure.log',required=False)
        assert isinstance(result['exit'],int) and result['exit']!=0 and needle in result['stderr']
        controls[label]={'exit':result['exit'],'diagnostic':needle}
    # New test against the first complete snapshot must reject the old follow-up
    # call. The fake cancel asserts before dereferencing the freed transfer.
    first_path=OUT/'validation-first.json'; first=json.loads(first_path.read_text()); first_hash=digest(first_path)
    baseline=ROOT/first['run_directory']/'source-snapshot'
    for name in (USB+'.c',USB+'.h'):
        assert digest(baseline/name)==first['source_hashes'][name]
    exe=work/'before-fix'
    run([compiler,*FLAGS,'-I'+str(baseline/'driver_reimplementation/native'),include[1],baseline/(USB+'.c'),'test_scanner_usb_async.c','-o',exe],'before-fix-build.log')
    failure=run([exe],'before-fix-expected-failure.log',required=False)
    assert failure['exit']==-6 and 't==f->transfer' in failure['stderr']
    assert digest(first_path)==first_hash
    tests=PRIOR_TESTS+['test_scanner_usb_packets']
    def python_runner(names,prefix=''):
        return (prefix+'import unittest,json,sys; '+f's=unittest.defaultTestLoader.loadTestsFromNames({names!r}); '
                'r=unittest.TextTestRunner(verbosity=2).run(s); '
                'print(json.dumps({"tests":r.testsRun,"failures":len(r.failures),"errors":len(r.errors),"skips":len(r.skipped)})); '
                'sys.exit(not r.wasSuccessful() or bool(r.skipped))')
    pyenv={**env,'M1136_NATIVE_MEMORY_LIB':str(libraries['normal'])}
    pytests=json.loads(run([sys.executable,'-c',python_runner(tests)],'python-all.log',environment=pyenv)['stdout'])
    assert pytests=={'tests':579,'failures':0,'errors':0,'skips':0}
    with tempfile.TemporaryDirectory(prefix='m1136-usb-contract-isolated-') as temp:
        temp=Path(temp)
        files=[USB+'.c',USB+'.h','test_scanner_usb_async.c','driver_reimplementation/scanner_usb_packets.py','test_scanner_usb_packets.py']
        files += ['driver_reimplementation/'+n for n in RUNTIME if n not in ('scanner_native_memory.py','scanner_native_demo.py')]
        for name in files:
            target=temp/name; target.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(ROOT/name,target)
        shutil.copy2(ROOT/'analysis/reference-source/libusb-1.0.26/libusb/libusb.h',temp/'libusb.h')
        run([compiler,*FLAGS,*MODES['asan_ubsan'],'-Idriver_reimplementation/native','-I.',USB+'.c','test_scanner_usb_async.c','-o',temp/'isolated-usb'],'isolated-native-build.log',cwd=temp)
        run([temp/'isolated-usb'],'isolated-native.log',cwd=temp)
        prefix=f'import sys; sys.path.insert(0,{str(temp)!r}); '
        iso=json.loads(run([sys.executable,'-I','-c',python_runner(['test_scanner_usb_packets'],prefix)],'isolated-python.log',cwd=temp)['stdout'])
        assert iso=={'tests':29,'failures':0,'errors':0,'skips':0}
    linkage={}
    if platform.system()=='Darwin':
        for mode in MODES:
            exe=work/('usb-'+mode); text=run(['/usr/bin/otool','-L',exe],f'usb-linkage-{mode}.log')['stdout']; linkage[mode]=text
            assert not any(x in text.lower() for x in ('libusb','hpmud','bb_marvell'))
    sources={name:digest(ROOT/name) for name in sorted(set(prior)|set(NEW))}
    for name in sources:
        if name.endswith('.py'): ast.parse((ROOT/name).read_text(),feature_version=(3,11))
        target=work/'source-snapshot'/name; target.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(ROOT/name,target)
    for name,expected in {**protected,**evidence['references']}.items(): assert digest(ROOT/name)==expected,name
    report={'time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),
            'run_directory':str(work.relative_to(ROOT)), 'scope':'Version-pinned libusb static review + injected C async lifecycle + Python packet staging; NO real USB backend',
            'environment':{'python':platform.python_version(),'system':platform.system(),'machine':platform.machine(),'compiler':version},
            'python_tests':pytests,'new_packet_tests':29,'native_async_suites':native,'prior_native_regression':previous,
            'isolated_python_tests':iso,'isolated_native_asan_ubsan':True,'sanitizer_controls':controls,
            'static_checks':len(evidence['checks']),'reference_hashes':evidence['references'],
            'first_validation_sha256':first_hash,
            'old_snapshot_regression':{'expected_exit':failure['exit'],'assertion':'t==f->transfer','cause':'unexpected follow-up cancel after terminal callback with altered auto-free flags'},
            'anomaly_fixture':'one malformed-provider slot/buffer intentionally retained until test-process exit; no forced cleanup',
            'source_hashes':sources,'binary_hashes':binaries,'dynamic_linkage':linkage,
            'original_files_checked':len(original),'original_hashes_unchanged':True,
            'prior_sources_checked':len(prior),'prior_sources_unchanged':len(prior),'intentional_revisions':{},
            'historical_validation_hashes':history,'historical_source_transitions_checked':transitions,
            'native_async_core_executed':True,'libusb_header_used':True,'libusb_library_executed':False,
            'native_async_core_connected_to_python':False,'live_usb_backend_implemented':False,
            'python_ctypes_process_sanitized':False,'linux_runtime_tested':False,'windows_runtime_tested':False,
            'printer_contacted':False,'pi_contacted':False,'service_changes':False,'new_scan_performed':False,
            'new_hardware_capture_authorized':False,'dsc_pgp_signature_verified':False}
    text=json.dumps(report,indent=2)+'\n'; (work/'validation.json').write_text(text)
    if not (OUT/'validation-first.json').exists(): (OUT/'validation-first.json').write_text(text)
    (OUT/'validation.json').write_text(text); print(text)

if __name__=='__main__': main()
