#!/usr/bin/env python3
"""Valid-image JBIG validation, public reference codec only; no device I/O."""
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
import time
from reimplementation_provenance import digest,originals
from validate_process_provider import OLD_TESTS,no_core
from inspect_jbig_core import inspect,REF
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
OUT=ROOT/'analysis/reimplementation/jbig-core'
NEW=['driver_reimplementation/print_jbig.py','driver_reimplementation/print_jbig_tables.py',
     'driver_reimplementation/licenses/JBIG-GPL-2.0.txt','test_print_jbig.py','tools/jbig_reference.c',
     'tools/inspect_jbig_core.py','tools/validate_jbig_core.py']


def main():
    previous_path=ROOT/'analysis/reimplementation/print-wire/validation.json'; previous=json.loads(previous_path.read_text())
    prior=previous['source_hashes']; original=originals(ROOT)
    history={**previous['historical_validation_hashes'],str(previous_path.relative_to(ROOT)):digest(previous_path)}
    for name,h in {**prior,**original,**history}.items(): assert digest(ROOT/name)==h,name
    for change in previous['historical_source_transitions_checked']:
        path=ROOT/'analysis/reimplementation'/change['stage']
        if not str(path).endswith('/validation.json'): path=path/'validation.json'
        r=json.loads(path.read_text()); c=r['intentional_revisions'][change['path']]
        assert digest(ROOT/c['previous_snapshot'])==c['previous_sha256'] and r['source_hashes'][change['path']]==c['current_sha256']
    work=OUT/'runs'/datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f');work.mkdir(parents=True)
    env={**os.environ,'ASAN_OPTIONS':'halt_on_error=1:symbolize=0','UBSAN_OPTIONS':'halt_on_error=1','TSAN_OPTIONS':'halt_on_error=1:symbolize=0'}
    def run(args,name,*,cwd=ROOT,environment=None,required=True):
        args=[str(x) for x in args]
        p=subprocess.run(args,cwd=cwd,env=environment or env,capture_output=True,text=True,timeout=180,preexec_fn=no_core)
        (work/name).write_text(json.dumps({'command':args,'exit':p.returncode})+'\n--- stderr ---\n'+p.stderr+'\n--- stdout ---\n'+p.stdout)
        if required: assert p.returncode==0,(name,p.returncode)
        return p
    contract=inspect(); (work/'static-evidence.json').write_text(json.dumps(contract,indent=2)+'\n')
    refs={**previous['reference_hashes'],**contract['reference_hashes']}
    binaries={**previous['prior_binary_hashes'],**previous['binary_hashes']}
    for name,h in {**refs,**binaries}.items(): assert digest(ROOT/name)==h,name
    lib=REF/'jbigkit-2.2/libjbig';compiler=run(['/usr/bin/clang','--version'],'compiler-version.log').stdout
    executables={}
    for mode,flags in [('normal',['-O2']),('asan_ubsan',['-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer'])]:
        exe=work/('jbig-reference-'+mode);executables[mode]=exe
        run(['/usr/bin/clang','-std=c11','-Wall','-Wextra',*flags,'-I',lib,ROOT/'tools/jbig_reference.c',lib/'jbig.c',lib/'jbig_ar.c','-o',exe],'compile-'+mode+'.log')
    upstream=work/'upstream-tstcodec'
    run(['/usr/bin/clang','-std=c11','-O2','-I',lib,lib/'tstcodec.c',lib/'jbig.c',lib/'jbig_ar.c','-o',upstream],'compile-upstream-tests.log')
    up=run([upstream],'upstream-tests.log'); assert 'the library has PASSED the test suite.' in up.stdout
    def runner(names,prefix=''):
        return (prefix+'import unittest,json,sys; '+f's=unittest.defaultTestLoader.loadTestsFromNames({names!r}); '
                'r=unittest.TextTestRunner(verbosity=2).run(s); '
                'print(json.dumps({"tests":r.testsRun,"failures":len(r.failures),"errors":len(r.errors),"skips":len(r.skipped)})); '
                'sys.exit(not r.wasSuccessful() or bool(r.skipped))')
    mapped=ROOT/json.loads((ROOT/'analysis/reimplementation/mapped-owner/validation.json').read_text())['run_directory']
    artifacts=ROOT/json.loads((ROOT/'analysis/reimplementation/usbmon-offline/validation.json').read_text())['run_directory']
    suffix='.dylib' if platform.system()=='Darwin' else '.so';normal=mapped/'mapped-normal'
    pyenv={**env,'M1136_USB_SIM_LIB':str(artifacts/('libsim-normal'+suffix)),
           'M1136_NATIVE_MEMORY_LIB':str(artifacts/('libmemory-normal'+suffix)),
           'M1136_MAPPED_TEST_BIN':str(normal),'M1136_MAPPED_TEST_SHA256':digest(normal),
           'M1136_JBIG_REFERENCE_BIN':str(executables['normal']),'M1136_JBIG_REFERENCE_SHA256':digest(executables['normal'])}
    modules=OLD_TESTS+['test_scanner_usb_packets','test_scanner_usb_sim','test_scanner_usb_backend','test_scanner_usbmon',
        'test_scanner_capture_io','test_scanner_usbmon_reader','test_scanner_mapped_owner','test_scanner_process_provider',
        'test_scanner_process_boundary','test_print_zjs','test_print_jbig']
    tests=json.loads(run([sys.executable,'-c',runner(modules)],'python-all.log',environment=pyenv).stdout)
    assert tests=={'tests':913,'failures':0,'errors':0,'skips':0}
    runtime=['driver_reimplementation/'+n for n in ('__init__.py','print_zjs.py','print_jbig.py','print_jbig_tables.py','licenses/JBIG-GPL-2.0.txt')]
    with tempfile.TemporaryDirectory(prefix='m1136-jbig-isolated-') as temp:
        temp=Path(temp)
        for name in ['test_print_jbig.py']+runtime:
            target=temp/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/name,target)
        prefix=f'import sys; sys.path.insert(0,{str(temp)!r}); '
        isoenv={k:v for k,v in pyenv.items() if (not k.startswith('M1136_') or k.startswith('M1136_JBIG_')) and k not in ('PYTHONPATH','PYTHONHOME')}
        iso=json.loads(run([sys.executable,'-I','-c',runner(['test_print_jbig'],prefix)],'isolated.log',cwd=temp,environment=isoenv).stdout)
        assert iso=={'tests':18,'failures':0,'errors':0,'skips':0}
        pureenv={k:v for k,v in isoenv.items() if not k.startswith('M1136_')}
        pure=json.loads(run([sys.executable,'-I','-c',runner(['test_print_jbig.JbigCoreTests'],prefix)],'isolated-no-native.log',cwd=temp,environment=pureenv).stdout)
        assert pure=={'tests':13,'failures':0,'errors':0,'skips':0}
    from test_print_jbig import reference,bitmap
    from driver_reimplementation.print_jbig import encode
    from driver_reimplementation.print_zjs import MonoPage,JbigFraming,mono_fragment
    sanitizer_cases=[]
    # New sanitizer coverage only for the public C codec + bounded lab wrapper.
    for w,h in ((1,1),(9,17),(32,33),(257,129)):
        for pattern in ('zero','one','checker','diagonal','random'):
            raw=bitmap(w,h,pattern); encoded=encode(raw,w,h,stripe_height=7,max_output=1048576)
            assert reference(executables['asan_ubsan'],0,w,h,7,raw,environment=env)==encoded
            assert reference(executables['asan_ubsan'],1,w,h,7,encoded,environment=env)==raw
            sanitizer_cases.append({'width':w,'height':h,'pattern':pattern,'encode_equal':True,'decode_equal':True})
    (work/'sanitizer-cases.json').write_text(json.dumps(sanitizer_cases,indent=2)+'\n')
    first_full=json.loads((OUT/'full-raster-first.json').read_text())
    for name,h in first_full['artifact_sha256'].items(): assert digest(ROOT/name)==h,name
    private=work/'full-raster';private.mkdir(mode=0o700)
    original_pbm=(OUT/'full-raster-first/input.synthetic.pbm').read_bytes();w,h,stripe=4992,7016,128
    prefix=f'P4\n{w} {h}\n'.encode();assert original_pbm.startswith(prefix);raw=original_pbm[len(prefix):]
    start=time.perf_counter();cpu=time.process_time();encoded=encode(raw,w,h,stripe_height=stripe,max_output=16777216)
    elapsed=time.perf_counter()-start;cpu=time.process_time()-cpu
    ref=reference(executables['normal'],0,w,h,stripe,raw);decoded=reference(executables['normal'],1,w,h,stripe,encoded)
    assert ref==encoded and decoded==raw
    framing=mono_fragment(MonoPage(4961,h,600,600,9,7,0,0),JbigFraming(encoded[:20],encoded[20:]))
    for name,data in {'input.synthetic.pbm':original_pbm,'encoded.jbg':encoded,'reference.jbg':ref,
                      'decoded.synthetic.pbm':prefix+decoded,'framing-not-a-submit-ready-job.zjs':framing}.items():
        p=private/name;p.write_bytes(data);p.chmod(0o600)
    full={'raster_width':w,'height':h,'logical_width':4961,'stripe_height':stripe,'pixels':w*h,'raw_bytes':len(raw),
          'jbig_bytes':len(encoded),'zjs_bytes':len(framing),'python_elapsed_seconds':elapsed,'python_cpu_seconds':cpu,
          'reference_bytes_equal':True,'decoded_bitmap_equal':True,'geometry_is_verified_printable_area':False,'pi_performance_measured':False}
    (work/'full-raster.json').write_text(json.dumps(full,indent=2)+'\n')
    for name,h in binaries.items(): assert digest(ROOT/name)==h,name
    mapped_results={}
    for mode,cases in previous['mapped_native_rerun'].items():
        mapped_results[mode]={}
        for case,expected in cases.items():
            p=run([mapped/('mapped-'+mode),case],'mapped-'+mode+'-'+case+'.log');facts=json.loads(p.stdout)
            assert not p.stderr and facts==expected; mapped_results[mode][case]=facts
    oldwork=ROOT/json.loads((ROOT/'analysis/reimplementation/usb-bridge/validation.json').read_text())['run_directory'];legacy={};controls={}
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
        p=run([oldwork/('expected-'+name)],'expected-'+name+'.log',required=False);assert p.returncode!=0 and needle in p.stderr
        controls[name]={'exit':p.returncode,'diagnostic':needle,'binary_sha256':digest(oldwork/('expected-'+name))}
        assert controls[name]['binary_sha256']==previous['sanitizer_controls'][name]['binary_sha256']
    sources={name:digest(ROOT/name) for name in sorted(set(prior)|set(NEW))}
    for name,h in sources.items():
        if name.endswith('.py'): ast.parse((ROOT/name).read_text(),feature_version=(3,11))
        target=work/'source-snapshot'/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/name,target)
    for name,h in {**sources,**history,**original,**binaries,**refs,**previous['prior_synthetic_file_hashes']}.items(): assert digest(ROOT/name)==h,name
    development=['compile-first.log','reference-first','differential-first.log','tests-first.log','tests-pure-with-t82.log','static-first.json','windows-arithmetic-flush.asm','full-raster-first.json']
    report={'time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),'run_directory':str(work.relative_to(ROOT)),
      'scope':'P01 partial: real restricted-profile JBIG encoding in Python + existing ZJS; independent of HP, GPL adaptation not clean-room',
      'python_tests':tests,'new_python_tests':18,'isolated_python_tests':iso,'isolated_no_native_tests':pure,
      'valid_image_differential_cases_per_suite':332,'zjs_reconstruction_case_per_suite':1,'negative_decode_cases_per_suite':3,
      't82_arithmetic_vector':True,'upstream_selftests_passed':True,'fresh_reference_sanitizer_cases':sanitizer_cases,'full_raster':full,
      'environment':{'system':platform.system(),'machine':platform.machine(),'python':platform.python_version(),'compiler':compiler},
      'source_hashes':sources,'reference_hashes':refs,'prior_binary_hashes':binaries,
      'binary_hashes':{str(p.relative_to(ROOT)):digest(p) for p in (*executables.values(),upstream)},
      'mapped_native_rerun':mapped_results,'prior_native_tests':legacy,'sanitizer_controls':controls,
      'fresh_public_reference_sanitizer_build':True,'python_encoder_sanitized':False,'windows_vendor_equivalence_proved':False,
      'intentional_revisions':{},'prior_sources_checked':len(prior),'prior_sources_unchanged':len(prior),'original_files_checked':len(original),
      'historical_validation_hashes':history,'historical_source_transitions_checked':previous['historical_source_transitions_checked'],
      'first_source_hashes':{str(p.relative_to(ROOT)):digest(p) for p in (OUT/'source-first').rglob('*') if p.is_file()},
      'development_hashes':{str((OUT/n).relative_to(ROOT)):digest(OUT/n) for n in development},
      'first_full_raster_hashes':first_full['artifact_sha256'],
      'synthetic_file_hashes':{str(p.relative_to(ROOT)):digest(p) for p in private.iterdir() if p.is_file()},
      'prior_synthetic_file_hashes':previous['prior_synthetic_file_hashes'],'static_findings':contract,
      'pi_contacted':False,'usb_usbmon_netlink_sysfs_accessed':False,'print_scan_or_service_changes':False,
      'vendor_dll_or_plugin_executed':False,'new_public_source_downloads':True,'linux_pi_windows_runtime_tested':False,
      'jbig_compression_implemented':'restricted baseline profile only','valid_synthetic_jbig_generated':True,'independent_print_verified':False}
    text=json.dumps(report,indent=2)+'\n';(work/'validation.json').write_text(text)
    if not (OUT/'validation-first.json').exists():(OUT/'validation-first.json').write_text(text)
    (OUT/'validation.json').write_text(text);print(text)


if __name__=='__main__':main()
