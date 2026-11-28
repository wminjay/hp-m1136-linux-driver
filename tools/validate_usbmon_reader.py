#!/usr/bin/env python3
"""Injected reader validation only. No Linux source opening, capture or deployment."""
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
from validate_capture_io import OLD_TESTS,RUNTIME
from validate_usb_sim_adapter import no_core
from inspect_usbmon_reader import inspect

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'analysis/reimplementation/usbmon-reader'
STORE='driver_reimplementation/scanner_capture_store.py'
BASE='analysis/reimplementation/usbmon-reader/baseline/'+STORE
NEW=['driver_reimplementation/scanner_usbmon_ioctl.py','driver_reimplementation/scanner_usbmon_reader.py',
     'test_scanner_usbmon_reader.py','test_usbmon_ioctl_layout.c','tools/inspect_usbmon_reader.py','tools/validate_usbmon_reader.py',BASE]
REGRESSIONS=['test_mutable_header_reread_refused','test_finish_late_after_seal_not_logical_success','test_directory_checkpoint_failure_blocks_flush']


def main():
    previous_path=ROOT/'analysis/reimplementation/capture-io/validation.json'; previous=json.loads(previous_path.read_text())
    prior=previous['source_hashes']; original=originals(ROOT)
    history={**previous['historical_validation_hashes'],str(previous_path.relative_to(ROOT)):digest(previous_path)}
    baseline=ROOT/BASE; assert digest(baseline)==prior[STORE]
    old='            os.fsync(self._data.fd); self._time()\n            return self._size'
    new=('            os.fsync(self._data.fd)\n'
         '            # A new file\'s data sync alone does not sync its naming directories.\n'
         '            # Complete these checkpoints before the caller may discard a batch.\n'
         '            os.fsync(self._directory.fd); os.fsync(self._parent.fd); self._time()\n            return self._size')
    assert baseline.read_text().count(old)==1 and baseline.read_text().replace(old,new)==(ROOT/STORE).read_text()
    revisions={STORE:{'previous_sha256':prior[STORE],'current_sha256':digest(ROOT/STORE),'previous_snapshot':BASE,
                      'reason':'checkpoint must sync file and both naming directories before batch discard; API unchanged'}}
    for name,h in {**prior,**history,**original}.items():
        if name!=STORE: assert digest(ROOT/name)==h,name
    for transition in previous['historical_source_transitions_checked']:
        # Historical validators already encode the transitions; verify their
        # declared source/baseline hashes as well as the unchanged report bytes.
        stage=transition['stage']
        report_path=ROOT/'analysis/reimplementation'/stage
        if not stage.endswith('/validation.json'): report_path=report_path/'validation.json'
        report=json.loads(report_path.read_text())
        change=report['intentional_revisions'][transition['path']]
        assert digest(ROOT/change['previous_snapshot'])==change['previous_sha256']
        assert report['source_hashes'][transition['path']]==change['current_sha256']
    transitions=previous['historical_source_transitions_checked']+[{'stage':'usbmon-reader','path':STORE,'old':prior[STORE],'new':digest(ROOT/STORE)}]
    work=OUT/'runs'/datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'); work.mkdir(parents=True)
    env={**os.environ,'ASAN_OPTIONS':'halt_on_error=1:symbolize=0','UBSAN_OPTIONS':'halt_on_error=1','TSAN_OPTIONS':'halt_on_error=1:symbolize=0'}
    def run(args,name,*,cwd=ROOT,environment=None,required=True):
        args=[str(x) for x in args]
        p=subprocess.run(args,cwd=cwd,env=environment or env,capture_output=True,text=True,timeout=120,preexec_fn=no_core)
        (work/name).write_text(json.dumps({'command':args,'exit':p.returncode})+'\n--- stderr ---\n'+p.stderr+'\n--- stdout ---\n'+p.stdout)
        if required: assert p.returncode==0,(name,p.returncode)
        return p
    contract=inspect(); (work/'static-evidence.json').write_text(json.dumps(contract,indent=2)+'\n')
    probe=work/'ioctl-layout'
    run(['/usr/bin/clang','-std=c11','-Wall','-Wextra','-Werror',ROOT/'test_usbmon_ioctl_layout.c','-o',probe],'compile-probe.log')
    layout=json.loads(run([probe],'probe.log').stdout)
    assert layout=={'get32':0x400c920a,'get64':0x4018920a,'fetch32':0xc00c9207,'fetch64':0xc0109207,'flush':0x9208}
    binary_hashes=previous['prior_binary_hashes']
    for name,h in binary_hashes.items(): assert digest(ROOT/name)==h,name
    bridge=json.loads((ROOT/'analysis/reimplementation/usb-bridge/validation.json').read_text()); oldwork=ROOT/bridge['run_directory']
    native={}; controls={}
    for mode in ('normal','asan_ubsan','tsan'):
        native[mode]={}
        for prefix,expected in [('sim-abi-','10 ABI scenarios'),('old-usb-','20 native async scenarios'),('old-memory-abi-',None),('old-owner-',None)]:
            text=run([oldwork/(prefix+mode)],prefix+mode+'.log').stdout
            if expected: assert text.startswith(expected)
            else:
                facts=json.loads(text)
                if prefix=='old-memory-abi-': assert facts['native_abi_cases']==15 and not facts['owners_remaining']
                else: assert facts['native_cases']==22 and all(not facts[k] for k in ('live_transfers','live_buffers','live_receipts'))
            native[mode][prefix]=text
    for name,needle in [('asan','heap-use-after-free'),('ubsan','signed integer overflow'),('tsan','ThreadSanitizer: data race')]:
        path=oldwork/('expected-'+name); assert digest(path)==previous['sanitizer_controls'][name]['binary_sha256']
        p=run([path],'expected-'+name+'.log',required=False); assert p.returncode!=0 and needle in p.stderr
        controls[name]={'exit':p.returncode,'diagnostic':needle,'binary_sha256':digest(path)}
    def runner(names,prefix=''):
        return (prefix+'import unittest,json,sys; '+f's=unittest.defaultTestLoader.loadTestsFromNames({names!r}); '
                'r=unittest.TextTestRunner(verbosity=2).run(s); '
                'print(json.dumps({"tests":r.testsRun,"failures":len(r.failures),"errors":len(r.errors),"skips":len(r.skipped)})); '
                'sys.exit(not r.wasSuccessful() or bool(r.skipped))')
    mono=json.loads((ROOT/'analysis/reimplementation/usbmon-offline/validation.json').read_text()); artifacts=ROOT/mono['run_directory']
    suffix='.dylib' if platform.system()=='Darwin' else '.so'
    pyenv={**env,'M1136_USB_SIM_LIB':str(artifacts/('libsim-normal'+suffix)),
           'M1136_NATIVE_MEMORY_LIB':str(artifacts/('libmemory-normal'+suffix))}
    modules=OLD_TESTS+['test_scanner_usb_packets','test_scanner_usb_sim','test_scanner_usb_backend','test_scanner_usbmon','test_scanner_capture_io','test_scanner_usbmon_reader']
    tests=json.loads(run([sys.executable,'-c',runner(modules)],'python-all.log',environment=pyenv).stdout)
    assert tests=={'tests':820,'failures':0,'errors':0,'skips':0}
    runtime=RUNTIME+['scanner_usbmon_ioctl.py','scanner_usbmon_reader.py']
    with tempfile.TemporaryDirectory(prefix='m1136-reader-isolated-') as temp:
        temp=Path(temp)
        for name in ['test_scanner_usbmon_reader.py','test_scanner_usbmon.py','test_scanner_capture_io.py']+['driver_reimplementation/'+x for x in runtime]:
            dst=temp/name; dst.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(ROOT/name,dst)
        prefix=f'import sys; sys.path.insert(0,{str(temp)!r}); '
        isolated_env={k:v for k,v in env.items() if k not in ('M1136_USB_SIM_LIB','M1136_NATIVE_MEMORY_LIB')}
        iso=json.loads(run([sys.executable,'-I','-c',runner(['test_scanner_usbmon_reader'],prefix)],'isolated.log',cwd=temp,environment=isolated_env).stdout)
        assert iso=={'tests':44,'failures':0,'errors':0,'skips':0}
        def methods(p):
            c=next(x for x in ast.parse(p.read_text()).body if isinstance(x,ast.ClassDef) and x.name=='ReaderTests')
            return {x.name:ast.dump(x,include_attributes=False) for x in c.body if isinstance(x,ast.FunctionDef)}
        a=methods(OUT/'source-first/tests-regressions.py'); b=methods(ROOT/'test_scanner_usbmon_reader.py')
        for name in REGRESSIONS: assert a[name]==b[name]
        shutil.copy2(OUT/'source-first/driver_reimplementation/scanner_usbmon_reader.py',temp/'driver_reimplementation/scanner_usbmon_reader.py')
        shutil.copy2(baseline,temp/STORE)
        p=run([sys.executable,'-I','-c',runner(['test_scanner_usbmon_reader.ReaderTests.'+n for n in REGRESSIONS],prefix)],
              'old-source-expected-failure.log',cwd=temp,environment=isolated_env,required=False)
        regression=json.loads(p.stdout); assert p.returncode==1 and regression=={'tests':3,'failures':3,'errors':0,'skips':0}
    sources={name:digest(ROOT/name) for name in sorted(set(prior)|set(NEW))}
    for name,h in sources.items():
        if name.endswith('.py'): ast.parse((ROOT/name).read_text(),feature_version=(3,11))
        dst=work/'source-snapshot'/name; dst.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(ROOT/name,dst)
    for name,h in {**sources,**history,**original,**binary_hashes,**contract['reference_hashes']}.items(): assert digest(ROOT/name)==h,name
    report={'time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),'run_directory':str(work.relative_to(ROOT)),
        'scope':'Injected fetch/selective read/checkpoint/flush; real private regular files, no Linux provider or live capture',
        'environment':{'system':platform.system(),'machine':platform.machine(),'python':platform.python_version()},
        'python_tests':tests,'new_python_tests':44,'isolated_python_tests':iso,'isolated_runtime_files':runtime,
        'old_source_expected_failures':regression,'regression_methods_ast_unchanged':True,
        'source_hashes':sources,'reference_hashes':contract['reference_hashes'],'static_checks':contract['checks'],
        'layout_probe':layout,'binary_hashes':{str(probe.relative_to(ROOT)):digest(probe)},'prior_binary_hashes':binary_hashes,
        'prior_native_tests':native,'sanitizer_controls':controls,'fresh_sanitizer_builds':False,'python_reader_sanitized':False,
        'intentional_revisions':revisions,'prior_sources_checked':len(prior),'prior_sources_unchanged':len(prior)-1,
        'original_files_checked':len(original),'original_hashes_unchanged':True,'historical_validation_hashes':history,
        'historical_source_transitions_checked':transitions,
        'first_source_hashes':{str(p.relative_to(ROOT)):digest(p) for p in (OUT/'source-first').rglob('*') if p.is_file()},
        'development_log_hashes':{str((OUT/n).relative_to(ROOT)):digest(OUT/n) for n in ('tests-first.log','regressions-before-fix.log','tests-reviewed.log')},
        'pi_contacted':False,'device_opened':False,'netlink_or_sysfs_accessed':False,'service_changes':False,'new_scan':False,
        'linux_provider_implemented':False,'real_mapping_lifetime_proved':False,'arm_header_selection_verified':False,
        'linux_or_pi_or_windows_execution':False,'capture_complete':False,'power_loss_durability_proved':False}
    text=json.dumps(report,indent=2)+'\n'; (work/'validation.json').write_text(text)
    if not (OUT/'validation-first.json').exists(): (OUT/'validation-first.json').write_text(text)
    (OUT/'validation.json').write_text(text); print(text)


if __name__=='__main__': main()
