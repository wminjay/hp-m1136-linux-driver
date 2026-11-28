#!/usr/bin/env python3
"""Real synthetic worker IPC + private persistence; never opens Linux sources."""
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
from inspect_monitor_lifetime import inspect
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
OUT=ROOT/'analysis/reimplementation/process-provider'
NEW=['driver_reimplementation/scanner_process_worker.py','driver_reimplementation/scanner_process_provider.py',
     'test_scanner_process_provider.py','tools/inspect_monitor_lifetime.py','tools/validate_process_provider.py']
RUNTIME=['__init__.py','scanner_usbmon.py','scanner_capture_boundary.py','scanner_capture_store.py',
         'scanner_usbmon_reader.py','scanner_process_worker.py','scanner_process_provider.py']
REGRESSION='test_gate_control_does_not_change_original_request_count'


def main():
    previous_path=ROOT/'analysis/reimplementation/mapped-owner/validation.json'; previous=json.loads(previous_path.read_text())
    prior=previous['source_hashes']; original=originals(ROOT)
    history={**previous['historical_validation_hashes'],str(previous_path.relative_to(ROOT)):digest(previous_path)}
    for name,h in {**prior,**original,**history}.items(): assert digest(ROOT/name)==h,name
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
    contract=inspect(); (work/'static-evidence.json').write_text(json.dumps(contract,indent=2)+'\n')
    binaries={**previous['prior_binary_hashes'],**previous['binary_hashes']}
    for name,h in binaries.items(): assert digest(ROOT/name)==h,name
    mapped=ROOT/previous['run_directory']; mapped_results={}
    for mode,cases in previous['native_results'].items():
        mapped_results[mode]={}
        for case,expected in cases.items():
            p=run([mapped/('mapped-'+mode),case],'mapped-'+mode+'-'+case+'.log'); assert not p.stderr
            facts=json.loads(p.stdout); assert facts==expected,(mode,case)
            mapped_results[mode][case]=facts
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
    suffix='.dylib' if platform.system()=='Darwin' else '.so'; normal=mapped/'mapped-normal'
    pyenv={**env,'M1136_USB_SIM_LIB':str(artifacts/('libsim-normal'+suffix)),
           'M1136_NATIVE_MEMORY_LIB':str(artifacts/('libmemory-normal'+suffix)),
           'M1136_MAPPED_TEST_BIN':str(normal),'M1136_MAPPED_TEST_SHA256':digest(normal)}
    modules=OLD_TESTS+['test_scanner_usb_packets','test_scanner_usb_sim','test_scanner_usb_backend','test_scanner_usbmon',
        'test_scanner_capture_io','test_scanner_usbmon_reader','test_scanner_mapped_owner','test_scanner_process_provider']
    tests=json.loads(run([sys.executable,'-c',runner(modules)],'python-all.log',environment=pyenv).stdout)
    assert tests=={'tests':859,'failures':0,'errors':0,'skips':0}
    with tempfile.TemporaryDirectory(prefix='m1136-process-isolated-') as temp:
        temp=Path(temp)
        for name in ['test_scanner_process_provider.py','test_scanner_usbmon.py']+['driver_reimplementation/'+n for n in RUNTIME]:
            target=temp/name; target.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(ROOT/name,target)
        prefix=f'import sys; sys.path.insert(0,{str(temp)!r}); '
        isoenv={k:v for k,v in env.items() if not k.startswith('M1136_') and k not in ('PYTHONPATH','PYTHONHOME')}
        iso=json.loads(run([sys.executable,'-I','-c',runner(['test_scanner_process_provider'],prefix)],'isolated.log',cwd=temp,environment=isoenv).stdout)
        assert iso=={'tests':31,'failures':0,'errors':0,'skips':0}
        def method(path):
            c=next(n for n in ast.parse(path.read_text()).body if isinstance(n,ast.ClassDef) and n.name=='ProcessProviderTests')
            return ast.dump(next(n for n in c.body if isinstance(n,ast.FunctionDef) and n.name==REGRESSION),include_attributes=False)
        first=OUT/'source-first'; assert method(first/'test_scanner_process_provider.py')==method(ROOT/'test_scanner_process_provider.py')
        for name in ('scanner_process_provider.py','scanner_process_worker.py'):
            shutil.copy2(first/'driver_reimplementation'/name,temp/'driver_reimplementation'/name)
        p=run([sys.executable,'-I','-c',runner(['test_scanner_process_provider.ProcessProviderTests.'+REGRESSION],prefix)],
              'old-source-expected-failure.log',cwd=temp,environment=isoenv,required=False)
        regression=json.loads(p.stdout); assert p.returncode==1 and regression=={'tests':1,'failures':1,'errors':0,'skips':0}
    # Persistent synthetic evidence, unlike temporary unit-test fixtures.
    from test_scanner_process_provider import launch,cleanup,IDENTITY,ABI32,LIMITS
    from driver_reimplementation.scanner_process_provider import now
    from driver_reimplementation.scanner_usbmon import SelectiveCapture,Stats
    from driver_reimplementation.scanner_capture_boundary import IdentityGate
    from driver_reimplementation.scanner_capture_store import PrivateJournal,verify_bytes
    from driver_reimplementation.scanner_usbmon_reader import InjectedReader
    private=work/'demo-private'; private.mkdir(mode=0o700); fd=os.open(private,os.O_RDONLY|os.O_DIRECTORY)
    p,process=launch(); p.ready(); start=now()
    capture=SelectiveCapture(IDENTITY,ABI32,LIMITS,started_ms=start,initial_stats=Stats(0,0))
    gate=IdentityGate(IDENTITY,devpath='/devices/platform/usb1/1-1.3',initial_sequence=100,max_age_ms=30000)
    witness=gate.confirm(IDENTITY,observed_ms=start,now_ms=start)
    journal=PrivateJournal(IDENTITY,ABI32,max_bytes=1048576,deadline_ms=start+5000)
    try: journal.create(fd,'evidence')
    finally: os.close(fd)
    reader=InjectedReader(p,capture,gate,journal,ring_size=8192,clock=now,deadline_ms=start+5000,max_batches=4)
    ticket=reader.fetch(witness=witness,maximum=16); count=reader.persist(ticket,witness=witness); removed=reader.flush(ticket,witness=witness)
    reader.finish(witness=witness,final_stats=Stats(0,0)); journal.close(); cleanup(p)
    artifact=private/'evidence'; verified=verify_bytes((artifact/'events.part').read_bytes(),(artifact/'seal.json').read_bytes())
    assert count==2 and removed==3 and verified['file_consistent'] and not verified['capture_complete'] and process.returncode==0
    demo={'selected_records':count,'synthetic_records_removed':removed,'inspection':verified,'proxy_facts':p.facts,
          'source_mapping_in_supervisor':False,'actual_kernel_flush':False,'child_exit_is_kernel_release':False}
    (work/'demo.json').write_text(json.dumps(demo,indent=2)+'\n')
    sources={name:digest(ROOT/name) for name in sorted(set(prior)|set(NEW))}
    for name,h in sources.items():
        if name.endswith('.py'): ast.parse((ROOT/name).read_text(),feature_version=(3,11))
        target=work/'source-snapshot'/name; target.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(ROOT/name,target)
    for name,h in {**sources,**history,**original,**binaries,**contract['reference_hashes']}.items(): assert digest(ROOT/name)==h,name
    report={'time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),'run_directory':str(work.relative_to(ROOT)),
      'scope':'Real exec/pipe/child-only anonymous mmap linked to unchanged reader and private journal; synthetic-only source',
      'python_tests':tests,'new_python_tests':31,'isolated_python_tests':iso,'isolated_runtime_files':RUNTIME,
      'old_source_expected_failure':regression,'regression_method_ast_unchanged':True,'demo':demo,
      'environment':{'system':platform.system(),'machine':platform.machine(),'python':platform.python_version()},
      'static_checks':contract['checks'],'source_hashes':sources,'reference_hashes':contract['reference_hashes'],
      'prior_binary_hashes':binaries,'mapped_native_rerun':mapped_results,'prior_native_tests':legacy,'sanitizer_controls':controls,
      'fresh_native_or_sanitizer_builds':False,'python_process_proxy_sanitized':False,
      'intentional_revisions':{},'prior_sources_checked':len(prior),'prior_sources_unchanged':len(prior),'original_files_checked':len(original),
      'historical_validation_hashes':history,'historical_source_transitions_checked':previous['historical_source_transitions_checked'],
      'first_source_hashes':{str(f.relative_to(ROOT)):digest(f) for f in (OUT/'source-first').rglob('*') if f.is_file()},
      'development_hashes':{str((OUT/n).relative_to(ROOT)):digest(OUT/n) for n in ('tests-first.log','tests-reviewed.log')},
      'synthetic_file_hashes':{str(f.relative_to(ROOT)):digest(f) for f in private.rglob('*') if f.is_file()},
      'pi_contacted':False,'usb_usbmon_netlink_sysfs_accessed':False,'scan_or_service_changes':False,
      'real_exec_pipe_mmap_sigint_tests':True,'real_linux_provider_or_launcher_implemented':False,
      'kernel_reader_release_proved':False,'linux_pi_windows_runtime_tested':False,'capture_complete':False,
      'launch_boundary':'Caller supplies a trusted prestarted Popen; safe launch/partial-constructor ownership not claimed',
      'cleanup':'No automatic kill/restart/gate release. Explicit EOF request, exact own waitpid receipt, then one-attempt pipe closes; unknown outcomes retained'}
    text=json.dumps(report,indent=2)+'\n'; (work/'validation.json').write_text(text)
    if not (OUT/'validation-first.json').exists(): (OUT/'validation-first.json').write_text(text)
    (OUT/'validation.json').write_text(text); print(text)


if __name__=='__main__': main()
