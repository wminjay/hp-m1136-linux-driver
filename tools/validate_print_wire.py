#!/usr/bin/env python3
"""Offline print wire validation: PE bytes, public-source differential, tests.
Never submits a job, loads vendor code or invokes historical validators' main.
"""
import ast
import datetime
import json
import os
from pathlib import Path
import platform
import random
import shutil
import subprocess
import sys
import tempfile
from reimplementation_provenance import digest,originals
from validate_process_provider import OLD_TESTS,no_core
from inspect_print_wire import inspect,reference_cpp
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT))
OUT=ROOT/'analysis/reimplementation/print-wire'
NEW=['driver_reimplementation/print_zjs.py','test_print_zjs.py','tools/inspect_print_wire.py','tools/validate_print_wire.py']


def main():
    previous_path=ROOT/'analysis/reimplementation/process-boundary/validation.json'; previous=json.loads(previous_path.read_text())
    prior=previous['source_hashes']; original=originals(ROOT)
    history={**previous['historical_validation_hashes'],str(previous_path.relative_to(ROOT)):digest(previous_path)}
    for name,h in {**prior,**original,**history}.items(): assert digest(ROOT/name)==h,name
    for change in previous['historical_source_transitions_checked']:
        path=ROOT/'analysis/reimplementation'/change['stage']
        if not str(path).endswith('/validation.json'): path=path/'validation.json'
        r=json.loads(path.read_text()); c=r['intentional_revisions'][change['path']]
        assert digest(ROOT/c['previous_snapshot'])==c['previous_sha256'] and r['source_hashes'][change['path']]==c['current_sha256']
    work=OUT/'runs'/datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'); work.mkdir(parents=True)
    env={**os.environ,'ASAN_OPTIONS':'halt_on_error=1:symbolize=0','UBSAN_OPTIONS':'halt_on_error=1','TSAN_OPTIONS':'halt_on_error=1:symbolize=0'}
    def run(args,name,*,cwd=ROOT,environment=None,required=True,input=None):
        args=[str(x) for x in args]
        p=subprocess.run(args,cwd=cwd,env=environment or env,input=input,capture_output=True,text=True,timeout=120,preexec_fn=no_core)
        (work/name).write_text(json.dumps({'command':args,'exit':p.returncode})+'\n--- stderr ---\n'+p.stderr+'\n--- stdout ---\n'+p.stdout)
        if required: assert p.returncode==0,(name,p.returncode)
        return p
    contract=inspect(); (work/'static-evidence.json').write_text(json.dumps(contract,indent=2)+'\n')
    refs={**previous['reference_hashes'],**contract['reference_hashes']}
    cpp=work/'public-reference.cpp'; cpp.write_text(reference_cpp()); executable=work/'public-reference'
    compiler=run(['/usr/bin/clang++','--version'],'compiler-version.log').stdout
    run(['/usr/bin/clang++','-std=c++17','-O2','-Wall','-Wextra','-Wno-unused-parameter',cpp,'-o',executable],'compile-reference.log')
    from driver_reimplementation.print_zjs import UIntItem,Chunk,MonoPage,JbigFraming
    rng=random.Random(11361210); commands=[]; expected=[]
    for _ in range(400):
        kind=rng.randrange(7); count=rng.randrange(50); body=rng.randbytes(rng.randrange(32))
        items=tuple(UIntItem(rng.randrange(65536),rng.randrange(2**32)) for i in range(count)); c=Chunk(kind,items,body)
        commands.append(f'H {16+12*count+len(body)} {kind} {count}'); expected.append(c.to_wire()[:16].hex())
        item=UIntItem(rng.randrange(65536),rng.randrange(2**32))
        commands.append(f'I {item.identifier} {item.value}'); expected.append(item.to_wire().hex())
    for _ in range(100):
        args=[rng.randrange(1,65536),rng.randrange(1,65536),rng.randrange(1,2401),rng.randrange(1,2401),rng.randrange(256),rng.randrange(256),rng.randrange(256),rng.randrange(2)]
        commands.append('P '+' '.join(map(str,args))); expected.append(MonoPage(*args).start_chunk().to_wire().hex())
    for n in (0,1,15,16,17,65535,65536,65537,131072):
        commands.append(f'B {n}'); j=JbigFraming(bytes(range(20)),bytes((i*37+11)&255 for i in range(n)))
        expected.append(b''.join(c.to_wire() for c in j.chunks()).hex())
    data='\n'.join(commands)+'\n'; (work/'reference-input.txt').write_text(data)
    p=run([executable],'reference-differential.log',input=data); assert not p.stderr and p.stdout.splitlines()==expected
    differential={'comparisons':909,'header':400,'numeric_item':400,'mono_page':100,'opaque_jbig_framing':9,'all_equal':True,
        'reference':'Exact extracted HPLIP functions in a memory-only harness, not the whole filter or a vendor DLL',
        'windows_differential_or_valid_jbig_proved':False}
    binaries={**previous['prior_binary_hashes']}
    for name,h in binaries.items(): assert digest(ROOT/name)==h,name
    mapped=ROOT/json.loads((ROOT/'analysis/reimplementation/mapped-owner/validation.json').read_text())['run_directory']; mapped_results={}
    for mode,cases in previous['mapped_native_rerun'].items():
        mapped_results[mode]={}
        for case,expected_case in cases.items():
            p=run([mapped/('mapped-'+mode),case],'mapped-'+mode+'-'+case+'.log'); facts=json.loads(p.stdout)
            assert not p.stderr and facts==expected_case; mapped_results[mode][case]=facts
    oldwork=ROOT/json.loads((ROOT/'analysis/reimplementation/usb-bridge/validation.json').read_text())['run_directory']
    legacy={}; controls={}
    for mode in ('normal','asan_ubsan','tsan'):
        legacy[mode]={}
        for prefix,expected_prefix in [('sim-abi-','10 ABI scenarios'),('old-usb-','20 native async scenarios'),('old-memory-abi-',None),('old-owner-',None)]:
            text=run([oldwork/(prefix+mode)],prefix+mode+'.log').stdout
            if expected_prefix: assert text.startswith(expected_prefix)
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
        'test_scanner_capture_io','test_scanner_usbmon_reader','test_scanner_mapped_owner','test_scanner_process_provider','test_scanner_process_boundary','test_print_zjs']
    tests=json.loads(run([sys.executable,'-c',runner(modules)],'python-all.log',environment=pyenv).stdout)
    assert tests=={'tests':895,'failures':0,'errors':0,'skips':0}
    with tempfile.TemporaryDirectory(prefix='m1136-print-wire-isolated-') as temp:
        temp=Path(temp)
        for name in ('test_print_zjs.py','driver_reimplementation/__init__.py','driver_reimplementation/print_zjs.py'):
            target=temp/name; target.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(ROOT/name,target)
        prefix=f'import sys; sys.path.insert(0,{str(temp)!r}); '
        isoenv={k:v for k,v in env.items() if not k.startswith('M1136_') and k not in ('PYTHONPATH','PYTHONHOME')}
        iso=json.loads(run([sys.executable,'-I','-c',runner(['test_print_zjs'],prefix)],'isolated.log',cwd=temp,environment=isoenv).stdout)
        assert iso=={'tests':28,'failures':0,'errors':0,'skips':0}
    sources={name:digest(ROOT/name) for name in sorted(set(prior)|set(NEW))}
    for name,h in sources.items():
        if name.endswith('.py'): ast.parse((ROOT/name).read_text(),feature_version=(3,11))
        target=work/'source-snapshot'/name; target.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(ROOT/name,target)
    for name,h in {**sources,**history,**original,**binaries,**refs,**previous['prior_synthetic_file_hashes']}.items(): assert digest(ROOT/name)==h,name
    development=['tests-first.log','static-first.json','windows-write-chunk.asm','reference-first.cpp','reference-first',
                 'compile-first.log','differential-first-input.txt','differential-first-output.txt','differential-first-stderr.txt','differential-first.json']
    report={'time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),'run_directory':str(work.relative_to(ROOT)),
      'scope':'P01/P02 partial: big-endian numeric ZJS, mono page and opaque JBIG framing, supplied-bit packing; no compressor/device backend',
      'python_tests':tests,'new_python_tests':28,'isolated_python_tests':iso,'public_source_differential':differential,
      'environment':{'system':platform.system(),'machine':platform.machine(),'python':platform.python_version(),'compiler':compiler},
      'source_hashes':sources,'reference_hashes':refs,'prior_binary_hashes':binaries,
      'binary_hashes':{str(executable.relative_to(ROOT)):digest(executable)},
      'generated_reference_cpp':{str(cpp.relative_to(ROOT)):digest(cpp)},
      'mapped_native_rerun':mapped_results,'prior_native_tests':legacy,'sanitizer_controls':controls,
      'fresh_public_reference_build':True,'fresh_sanitizer_builds':False,'python_print_core_sanitized':False,
      'intentional_revisions':{},'prior_sources_checked':len(prior),'prior_sources_unchanged':len(prior),
      'original_files_checked':len(original),'historical_validation_hashes':history,
      'historical_source_transitions_checked':previous['historical_source_transitions_checked'],
      'first_source_hashes':{str(p.relative_to(ROOT)):digest(p) for p in (OUT/'source-first').rglob('*') if p.is_file()},
      'development_hashes':{str((OUT/n).relative_to(ROOT)):digest(OUT/n) for n in development},
      'prior_synthetic_file_hashes':previous['prior_synthetic_file_hashes'],'static_findings':contract,
      'pi_contacted':False,'usb_usbmon_netlink_sysfs_accessed':False,'print_scan_or_service_changes':False,
      'vendor_dll_or_plugin_executed':False,'new_public_source_downloads':False,'linux_pi_windows_runtime_tested':False,
      'jbig_compression_implemented':False,'valid_jbig_test_image_generated':False,'independent_print_verified':False}
    text=json.dumps(report,indent=2)+'\n'; (work/'validation.json').write_text(text)
    if not (OUT/'validation-first.json').exists(): (OUT/'validation-first.json').write_text(text)
    (OUT/'validation.json').write_text(text); print(text)


if __name__=='__main__': main()
