#!/usr/bin/env python3
"""Compile/run our own POSIX code only; no USB, vendor DLL/plugin, or Pi access."""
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
import reimplementation_provenance as provenance
from validate_scan_completion import TESTS

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'analysis/reimplementation/native-owner'
FLAGS=['-std=c11','-Wall','-Wextra','-Werror','-pedantic','-pthread','-g','-O1']
SOURCES=['driver_reimplementation/native/scanner_owner.c','test_scanner_owner_native.c']
MODES={'normal':[], 'asan_ubsan':['-fsanitize=address,undefined','-fno-omit-frame-pointer'],
       'tsan':['-fsanitize=thread']}
ENV={**os.environ,'ASAN_OPTIONS':'halt_on_error=1:symbolize=0',
     'UBSAN_OPTIONS':'halt_on_error=1:print_stacktrace=0','TSAN_OPTIONS':'halt_on_error=1:symbolize=0'}


def no_core(): resource.setrlimit(resource.RLIMIT_CORE,(0,0))
def text(value): return value.decode(errors='replace') if isinstance(value,bytes) else value or ''


def run(command,log,timeout=60,required=True,cwd=ROOT):
    try:
        p=subprocess.run([str(c) for c in command],cwd=cwd,env=ENV,capture_output=True,text=True,
                         timeout=timeout,preexec_fn=no_core)
        result={'exit':p.returncode,'stdout':p.stdout,'stderr':p.stderr}
    except subprocess.TimeoutExpired as e:
        result={'exit':'timeout','stdout':text(e.stdout),'stderr':text(e.stderr)}
    (OUT/log).write_text(json.dumps({'command':[str(c) for c in command],'exit':result['exit']},indent=2)+
                         '\n--- stderr ---\n'+result['stderr']+'\n--- stdout ---\n'+result['stdout'])
    if required: assert result['exit']==0,(log,result['exit'])
    return result


def lineage():
    prior,history,transitions=provenance.previous_sources(ROOT)
    path=ROOT/'analysis/reimplementation/scan-completion/validation.json'
    report=json.loads(path.read_text()); history[str(path.relative_to(ROOT))]=provenance.digest(path)
    changes=report['intentional_revisions']
    for name,change in changes.items():
        assert prior[name]==change['previous_sha256']
        assert report['source_hashes'][name]==change['current_sha256']
        assert provenance.digest(ROOT/change['previous_snapshot'])==change['previous_sha256']
    for name,expected in report['source_hashes'].items():
        if name in prior and prior[name]!=expected:
            assert name in changes,name
            transitions.append({'stage':'scan-completion/validation.json','path':name,'old':prior[name],'new':expected})
        prior[name]=expected
    return prior,history,transitions


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    prior,history,transitions=lineage(); original=provenance.originals(ROOT)
    for name,expected in {**prior,**original,**history}.items(): assert provenance.digest(ROOT/name)==expected,name
    compiler=os.environ.get('CC','/usr/bin/clang' if platform.system()=='Darwin' else shutil.which('clang'))
    assert compiler
    version=run([compiler,'--version'],'compiler-final.log')['stdout']
    suites={}; executables={}
    for mode,flags in MODES.items():
        exe=OUT/('final-'+mode)
        run([compiler,*FLAGS,*flags,*SOURCES,'-o',exe],'build-'+mode+'-final.log')
        r=run([exe],'run-'+mode+'-final.log')
        suite=json.loads(r['stdout'])
        assert suite=={'native_cases':22,'stress_transfers':200,'live_transfers':0,
                       'live_buffers':0,'live_receipts':0,'device_calls':0},suite
        suites[mode]=suite; executables[str(exe.relative_to(ROOT))]=provenance.digest(exe)
    controls={}
    for name,flag,needle in [('asan','address','AddressSanitizer: heap-use-after-free'),
                             ('ubsan','undefined','runtime error: signed integer overflow'),
                             ('tsan','thread','ThreadSanitizer: data race')]:
        exe=OUT/('control-'+name)
        source=ROOT/'tools/native_controls'/f'{name}_expected_failure.c'
        run([compiler,'-std=c11','-pthread','-g','-O0','-fsanitize='+flag,source,'-o',exe],f'control-{name}-build.log')
        result=run([exe],f'control-{name}-expected-failure.log',required=False)
        assert isinstance(result['exit'],int) and result['exit']!=0,(name,result['exit'])
        assert needle in result['stderr'],(name,'instrumentation did not detect intentional defect')
        controls[name]={'expected_nonzero_exit':result['exit'],'diagnostic_found':needle}
    smoke={}
    # Preserve/characterize earlier Homebrew runtime failures using a program
    # with NO scanner code. Never silently turn these failed attempts into passes.
    brew=Path('/opt/homebrew/opt/llvm/bin/clang')
    if platform.system()=='Darwin' and brew.exists():
        run([brew,'--version'],'homebrew-compiler.log')
        for mode in ('asan_ubsan','tsan'):
            exe=OUT/('homebrew-smoke-'+mode)
            build=run([brew,*FLAGS,*MODES[mode],'tools/native_controls/smoke.c','-o',exe],
                      f'homebrew-smoke-{mode}-build.log',required=False)
            result=run([exe],f'homebrew-smoke-{mode}-run.log',timeout=8,required=False) if build['exit']==0 else build
            smoke[mode]={'exit':result['exit'],'main_reached':'main reached' in result['stdout']}
    # Run the two new regression cases against the preserved FIRST C/header,
    # compiling both translation units with the SAME old struct definitions.
    with tempfile.TemporaryDirectory(prefix='m1136-native-baseline-') as tmp:
        tmp=Path(tmp); native=tmp/'driver_reimplementation/native'; native.mkdir(parents=True)
        for name in ('scanner_owner.c','scanner_owner.h'):
            shutil.copy2(OUT/'source-first/driver_reimplementation/native'/name,native/name)
        shutil.copy2(ROOT/'test_scanner_owner_native.c',tmp/'test_scanner_owner_native.c')
        exe=tmp/'old-core-new-regressions'
        run([compiler,*FLAGS,*SOURCES,'-o',exe],'regression-before-fix-build.log',cwd=tmp)
        regressions={}
        for index,name,needle in [(15,'reinitialization','ns_owner_init'),(16,'early-thread-exit','r.result.status==NS_RESULT')]:
            result=run([exe,str(index)],f'regression-before-fix-{name}.log',required=False,cwd=tmp)
            assert isinstance(result['exit'],int) and result['exit']!=0
            assert 'CHECK failed' in result['stderr'] and needle in result['stderr']
            regressions[name]={'expected_failure_exit':result['exit'],'assertion_found':needle}
    # Native isolation: exactly our header/C/test, no vendor files or Python package.
    with tempfile.TemporaryDirectory(prefix='m1136-native-isolation-') as tmp:
        tmp=Path(tmp)
        for name in [*SOURCES,'driver_reimplementation/native/scanner_owner.h']:
            target=tmp/name; target.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(ROOT/name,target)
        run([compiler,*FLAGS,*MODES['asan_ubsan'],*SOURCES,'-o',tmp/'isolated-tests'],'isolated-build.log',cwd=tmp)
        isolated=json.loads(run([tmp/'isolated-tests'],'isolated-run.log',cwd=tmp)['stdout'])
        assert isolated==suites['asan_ubsan']
    runner=('import unittest,json,sys; '
            f's=unittest.defaultTestLoader.loadTestsFromNames({TESTS!r}); '
            'r=unittest.TextTestRunner(verbosity=2).run(s); '
            'print(json.dumps({"tests":r.testsRun,"failures":len(r.failures),"errors":len(r.errors),"skips":len(r.skipped)})); '
            'sys.exit(not r.wasSuccessful() or bool(r.skipped))')
    tests=json.loads(run([sys.executable,'-c',runner],'python-511.log')['stdout'])
    assert tests=={'tests':511,'failures':0,'errors':0,'skips':0}
    names=sorted(set(prior)|set(SOURCES)|{'driver_reimplementation/native/scanner_owner.h',
          'tools/validate_native_owner.py'}|{str(p.relative_to(ROOT)) for p in (ROOT/'tools/native_controls').glob('*.c')})
    hashes={name:provenance.digest(ROOT/name) for name in names}
    for name in names:
        if name.endswith('.py'): ast.parse((ROOT/name).read_text(),feature_version=(3,11))
        target=OUT/'source-snapshot'/name; target.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(ROOT/name,target)
    for name,expected in {**prior,**original,**history}.items(): assert provenance.digest(ROOT/name)==expected,name
    report={'time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),
        'scope':'native POSIX ownership prototype, real malloc/pthreads/join, synthetic resource and work providers; NO USB backend',
        'environment':{'system':platform.system(),'machine':platform.machine(),'python':platform.python_version(),'compiler':version},
        'python_unit_tests':tests,'native_suites':suites,'native_isolation':isolated,
        'sanitizer_expected_failure_controls':controls,'old_source_expected_failures':regressions,
        'homebrew_minimal_startup_controls':smoke,
        'original_files_checked':len(original),'original_hashes_unchanged':True,
        'prior_sources_checked':len(prior),'prior_sources_unchanged':len(prior),'intentional_revisions':{},
        'historical_validation_hashes':history,'historical_source_transitions_checked':transitions,
        'our_native_code_executed':True,'vendor_binary_executed':False,'usb_library_linked':False,
        'printer_contacted':False,'pi_contacted':False,'linux_branch_executed':False,'windows_abi_implemented':False,
        'python_bridge_native_adapter_implemented':False,'full_native_usb_buffer_safety_proven':False,
        'source_hashes':hashes,'executable_hashes':executables}
    (OUT/'validation.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__': main()
