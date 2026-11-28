#!/usr/bin/env python3
"""Real anonymous mappings/fork/local socketpair LAB, not a USB/Linux provider.
No historical validator is executed and no historical report is rewritten.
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
from validate_native_adapter import TESTS as OLD_TESTS
from validate_usb_sim_adapter import no_core

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from test_scanner_mapped_owner import CASES
OUT=ROOT/'analysis/reimplementation/mapped-owner'
NEW=['driver_reimplementation/native/scanner_mapped_owner.h','driver_reimplementation/native/scanner_mapped_owner.c',
     'test_scanner_mapped_owner.c','test_scanner_mapped_owner.py','tools/validate_mapped_owner.py']


def main():
    previous_path=ROOT/'analysis/reimplementation/usbmon-reader/validation.json'; previous=json.loads(previous_path.read_text())
    prior=previous['source_hashes']; original=originals(ROOT)
    history={**previous['historical_validation_hashes'],str(previous_path.relative_to(ROOT)):digest(previous_path)}
    for name,h in {**prior,**original,**history}.items(): assert digest(ROOT/name)==h,name
    for transition in previous['historical_source_transitions_checked']:
        stage=transition['stage']; path=ROOT/'analysis/reimplementation'/stage
        if not stage.endswith('/validation.json'): path=path/'validation.json'
        r=json.loads(path.read_text()); change=r['intentional_revisions'][transition['path']]
        assert digest(ROOT/change['previous_snapshot'])==change['previous_sha256']
        assert r['source_hashes'][transition['path']]==change['current_sha256']
    work=OUT/'runs'/datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'); work.mkdir(parents=True)
    env={**os.environ,'ASAN_OPTIONS':'halt_on_error=1:symbolize=0','UBSAN_OPTIONS':'halt_on_error=1','TSAN_OPTIONS':'halt_on_error=1:symbolize=0'}
    def run(args,name,*,cwd=ROOT,environment=None,required=True):
        args=[str(x) for x in args]
        p=subprocess.run(args,cwd=cwd,env=environment or env,capture_output=True,text=True,timeout=120,preexec_fn=no_core)
        (work/name).write_text(json.dumps({'command':args,'exit':p.returncode})+'\n--- stderr ---\n'+p.stderr+'\n--- stdout ---\n'+p.stdout)
        if required: assert p.returncode==0,(name,p.returncode)
        return p
    native_dir=ROOT/'driver_reimplementation/native'; binaries={}; native={}
    for mode,flags in [('normal',['-O2']),('asan_ubsan',['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])]:
        binary=work/('mapped-'+mode)
        run(['/usr/bin/clang','-std=c11','-g','-Wall','-Wextra','-Werror','-pthread',*flags,
             native_dir/'scanner_mapped_owner.c',ROOT/'test_scanner_mapped_owner.c','-o',binary],'compile-'+mode+'.log')
        binaries[str(binary.relative_to(ROOT))]=digest(binary); native[mode]={}
        for name in CASES:
            if mode!='normal' and name=='readonly': continue # Intentional fatal write only tested in normal child.
            p=run([binary,name],mode+'-'+name+'.log'); assert not p.stderr,(mode,name,p.stderr)
            facts=json.loads(p.stdout); assert facts['case']==name
            if name in ('stolen-reap','uncertain-close'):
                assert facts['retained_until_process_exit']==1 and facts['disposed']==0
            else: assert facts['reaped']==1 and facts['disposed']==1 and not facts['retained_until_process_exit']
            native[mode][name]=facts
    assert len(native['normal'])==24 and len(native['asan_ubsan'])==23
    # Build the first core with the SAME final harness. The two regression case
    # bodies match the saved before-fix harness, not an incompatible constructor.
    first=OUT/'source-first'; oldbin=work/'mapped-before-fix'
    def case_body(text,label):
        start=text.index('!strcmp(name,"'+label+'")'); end=text.index('} else if',start)
        return text[start:end]
    for label in ('foreign-lease','single-owner'):
        assert case_body((first/'regressions.c').read_text(),label)==case_body((ROOT/'test_scanner_mapped_owner.c').read_text(),label)
    run(['/usr/bin/clang','-std=c11','-g','-Wall','-Wextra','-Werror','-pthread',
         first/'driver_reimplementation/native/scanner_mapped_owner.c',ROOT/'test_scanner_mapped_owner.c','-o',oldbin],
        'compile-before-fix.log')
    binaries[str(oldbin.relative_to(ROOT))]=digest(oldbin); regression={}
    for label,needle in [('foreign-lease','a!=b'),('single-owner','mm_open(&other)==MM_STATE')]:
        p=run([oldbin,label],'before-fix-'+label+'.log',required=False)
        assert p.returncode==-6 and needle in p.stderr,(label,p.stderr)
        regression[label]={'exit':p.returncode,'assertion':needle}
    close_baseline=OUT/'source-before-close-result'; closebin=work/'mapped-before-close-result'
    assert case_body((close_baseline/'test_scanner_mapped_owner.c').read_text(),'uncertain-close')==case_body((ROOT/'test_scanner_mapped_owner.c').read_text(),'uncertain-close')
    run(['/usr/bin/clang','-std=c11','-g','-Wall','-Wextra','-Werror','-pthread',
         close_baseline/'driver_reimplementation/native/scanner_mapped_owner.c',ROOT/'test_scanner_mapped_owner.c','-o',closebin],
        'compile-before-close-result.log')
    binaries[str(closebin.relative_to(ROOT))]=digest(closebin)
    p=run([closebin,'uncertain-close'],'before-close-result.log',required=False)
    assert p.returncode==-6 and 'mm_dispose(&o)==MM_STATE' in p.stderr
    regression['uncertain-close-result']={'exit':p.returncode,'assertion':'mm_dispose(&o)==MM_STATE',
        'finding':'old core already refused reclose but incorrectly collapsed STATE into SYSTEM'}
    oldbinaries={**previous['prior_binary_hashes'],**previous['binary_hashes']}
    for name,h in oldbinaries.items(): assert digest(ROOT/name)==h,name
    bridge=json.loads((ROOT/'analysis/reimplementation/usb-bridge/validation.json').read_text()); oldwork=ROOT/bridge['run_directory']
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
    mono=json.loads((ROOT/'analysis/reimplementation/usbmon-offline/validation.json').read_text()); artifacts=ROOT/mono['run_directory']
    suffix='.dylib' if platform.system()=='Darwin' else '.so'; normal=work/'mapped-normal'
    pyenv={**env,'M1136_USB_SIM_LIB':str(artifacts/('libsim-normal'+suffix)),
           'M1136_NATIVE_MEMORY_LIB':str(artifacts/('libmemory-normal'+suffix)),
           'M1136_MAPPED_TEST_BIN':str(normal),'M1136_MAPPED_TEST_SHA256':digest(normal)}
    modules=OLD_TESTS+['test_scanner_usb_packets','test_scanner_usb_sim','test_scanner_usb_backend','test_scanner_usbmon',
        'test_scanner_capture_io','test_scanner_usbmon_reader','test_scanner_mapped_owner']
    tests=json.loads(run([sys.executable,'-c',runner(modules)],'python-all.log',environment=pyenv).stdout)
    assert tests=={'tests':828,'failures':0,'errors':0,'skips':0}
    with tempfile.TemporaryDirectory(prefix='m1136-mapped-lab-isolated-') as temp:
        temp=Path(temp); shutil.copy2(ROOT/'test_scanner_mapped_owner.py',temp/'test_scanner_mapped_owner.py')
        prefix=f'import sys; sys.path.insert(0,{str(temp)!r}); '
        isoenv={k:v for k,v in pyenv.items() if k not in ('M1136_USB_SIM_LIB','M1136_NATIVE_MEMORY_LIB')}
        iso=json.loads(run([sys.executable,'-I','-c',runner(['test_scanner_mapped_owner'],prefix)],'isolated.log',cwd=temp,environment=isoenv).stdout)
        assert iso=={'tests':8,'failures':0,'errors':0,'skips':0}
    sources={name:digest(ROOT/name) for name in sorted(set(prior)|set(NEW))}
    for name,h in sources.items():
        if name.endswith('.py'): ast.parse((ROOT/name).read_text(),feature_version=(3,11))
        dst=work/'source-snapshot'/name; dst.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(ROOT/name,dst)
    for name,h in {**sources,**history,**original,**oldbinaries,**previous['reference_hashes']}.items(): assert digest(ROOT/name)==h,name
    report={'time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),'run_directory':str(work.relative_to(ROOT)),
        'scope':'Real anonymous MAP_SHARED, forked synthetic writer, read-only parent, AF_UNIX socketpair IPC, leases and waitpid; no device/provider',
        'environment':{'system':platform.system(),'machine':platform.machine(),'python':platform.python_version()},
        'python_tests':tests,'new_python_integration_methods':8,'new_native_cases':24,'isolated_python_tests':iso,
        'isolated_requirements':'One test module plus explicitly selected hash-checked self-built executable; no runtime package or vendor files',
        'native_results':native,'native_asan_ubsan_exclusion':{'readonly':'Intentional SIGSEGV/SIGBUS child write is verified in normal binary only; not silently skipped'},
        'new_native_tsan_built':False,'cross_process_race_freedom_proved':False,'whole_cpython_sanitized':False,
        'old_core_expected_failures':regression,'regression_case_bodies_unchanged':True,
        'source_hashes':sources,'binary_hashes':binaries,'prior_binary_hashes':oldbinaries,'reference_hashes':previous['reference_hashes'],
        'prior_native_tests':legacy,'sanitizer_controls':controls,'intentional_revisions':{},
        'prior_sources_checked':len(prior),'prior_sources_unchanged':len(prior),'original_files_checked':len(original),
        'historical_validation_hashes':history,'historical_source_transitions_checked':previous['historical_source_transitions_checked'],
        'first_source_hashes':{str(p.relative_to(ROOT)):digest(p) for p in first.rglob('*') if p.is_file()},
        'close_baseline_hashes':{str(p.relative_to(ROOT)):digest(p) for p in close_baseline.rglob('*') if p.is_file()},
        'development_hashes':{str((OUT/n).relative_to(ROOT)):digest(OUT/n) for n in ('first-native-results.json','regressions-before-fix.json','reviewed-asan-results.json','python-reviewed.log','first-native','before-fix-native','reviewed-native','reviewed-asan')},
        'pi_contacted':False,'usb_or_usbmon_opened':False,'netlink_or_sysfs_accessed':False,'lan_network_io':False,
        'local_socketpair_ipc':True,'scan_or_service_changes':False,'linux_provider_implemented':False,
        'linux_pi_windows_runtime_tested':False,'kernel_usbmon_writer_quiescence_proved':False,
        'capture_complete':False,'no_automatic_gate_release_or_force_kill':True,
        'test_only_kill':'Explicit SIGKILL targets only the fixture\'s owned synthetic child; it is not a device recovery mechanism',
        'retention':'ECHILD without owned receipt and failed close retain owner metadata until test process exit; no global leak-free claim'}
    text=json.dumps(report,indent=2)+'\n'; (work/'validation.json').write_text(text)
    if not (OUT/'validation-first.json').exists(): (OUT/'validation-first.json').write_text(text)
    (OUT/'validation.json').write_text(text); print(text)


if __name__=='__main__': main()
