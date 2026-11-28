#!/usr/bin/env python3
"""Offline TP/mono-job stage; no vendor execution, device or old main calls."""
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
from inspect_print_job import inspect,reference_cpp
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
OUT=ROOT/'analysis/reimplementation/print-job'
NEW=['driver_reimplementation/print_jbig_tpb.py','driver_reimplementation/print_job.py','test_print_job.py','tools/inspect_print_job.py','tools/validate_print_job.py']


def main():
    prevpath=ROOT/'analysis/reimplementation/jbig-core/validation.json';prev=json.loads(prevpath.read_text())
    old=prev['source_hashes'];original=originals(ROOT)
    history={**prev['historical_validation_hashes'],str(prevpath.relative_to(ROOT)):digest(prevpath)}
    binaries={**prev['prior_binary_hashes'],**prev['binary_hashes']}
    prior_images={**prev['prior_synthetic_file_hashes'],**prev['first_full_raster_hashes'],**prev['synthetic_file_hashes']}
    for name,h in {**old,**original,**history,**binaries,**prev['reference_hashes'],**prior_images}.items():assert digest(ROOT/name)==h,name
    for row in prev['historical_source_transitions_checked']:
        p=ROOT/'analysis/reimplementation'/row['stage']
        if not str(p).endswith('/validation.json'):p=p/'validation.json'
        r=json.loads(p.read_text());c=r['intentional_revisions'][row['path']]
        assert digest(ROOT/c['previous_snapshot'])==c['previous_sha256'] and r['source_hashes'][row['path']]==c['current_sha256']
    work=OUT/'runs'/datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f');work.mkdir(parents=True)
    env={**os.environ,'ASAN_OPTIONS':'halt_on_error=1:symbolize=0','UBSAN_OPTIONS':'halt_on_error=1','TSAN_OPTIONS':'halt_on_error=1:symbolize=0'}
    def run(args,name,*,cwd=ROOT,environment=None,required=True):
        args=list(map(str,args));p=subprocess.run(args,cwd=cwd,env=environment or env,capture_output=True,text=True,timeout=180,preexec_fn=no_core)
        (work/name).write_text(json.dumps({'command':args,'exit':p.returncode})+'\n--- stderr ---\n'+p.stderr+'\n--- stdout ---\n'+p.stdout)
        if required:assert p.returncode==0,(name,p.returncode)
        return p
    contract=inspect();refs={**prev['reference_hashes'],**contract['reference_hashes']}
    (work/'static-evidence.json').write_text(json.dumps(contract,indent=2)+'\n')
    cpp=work/'public-job-reference.cpp';cpp.write_text(reference_cpp())
    compiler=run(['/usr/bin/clang++','--version'],'compiler-version.log').stdout
    lib=ROOT/'analysis/reference-source/jbigkit-2.2/jbigkit-2.2/libjbig';exes={};objects=[]
    for mode,flags in [('normal',['-O2']),('asan_ubsan',['-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer'])]:
        objs=[]
        for source in ('jbig','jbig_ar'):
            target=work/(source+'-'+mode+'.o');objs.append(target);objects.append(target)
            run(['/usr/bin/clang','-std=c11',*flags,'-I',lib,'-c',lib/(source+'.c'),'-o',target],'compile-'+source+'-'+mode+'.log')
        exe=work/('public-job-'+mode);exes[mode]=exe
        run(['/usr/bin/clang++','-std=c++17','-Wall','-Wextra',*flags,'-I',lib,cpp,*objs,'-o',exe],'compile-job-'+mode+'.log')
    def runner(names,prefix=''):
        return prefix+f'import unittest,json,sys; s=unittest.defaultTestLoader.loadTestsFromNames({names!r}); r=unittest.TextTestRunner(verbosity=2).run(s); print(json.dumps({{"tests":r.testsRun,"failures":len(r.failures),"errors":len(r.errors),"skips":len(r.skipped)}})); sys.exit(not r.wasSuccessful() or bool(r.skipped))'
    mapped=ROOT/json.loads((ROOT/'analysis/reimplementation/mapped-owner/validation.json').read_text())['run_directory']
    artifacts=ROOT/json.loads((ROOT/'analysis/reimplementation/usbmon-offline/validation.json').read_text())['run_directory'];suffix='.dylib' if platform.system()=='Darwin' else '.so'
    jbig=ROOT/prev['run_directory']/'jbig-reference-normal'
    pyenv={**env,'M1136_NATIVE_MEMORY_LIB':str(artifacts/('libmemory-normal'+suffix)),
           'M1136_USB_SIM_LIB':str(artifacts/('libsim-normal'+suffix)),
           'M1136_MAPPED_TEST_BIN':str(mapped/'mapped-normal'),'M1136_MAPPED_TEST_SHA256':digest(mapped/'mapped-normal'),
           'M1136_JBIG_REFERENCE_BIN':str(jbig),'M1136_JBIG_REFERENCE_SHA256':digest(jbig),
           'M1136_PRINT_JOB_REFERENCE_BIN':str(exes['normal']),'M1136_PRINT_JOB_REFERENCE_SHA256':digest(exes['normal'])}
    modules=OLD_TESTS+['test_scanner_usb_packets','test_scanner_usb_sim','test_scanner_usb_backend','test_scanner_usbmon','test_scanner_capture_io',
      'test_scanner_usbmon_reader','test_scanner_mapped_owner','test_scanner_process_provider','test_scanner_process_boundary','test_print_zjs','test_print_jbig','test_print_job']
    tests=json.loads(run([sys.executable,'-c',runner(modules)],'python-all.log',environment=pyenv).stdout)
    assert tests=={'tests':938,'failures':0,'errors':0,'skips':0}
    runtime=['driver_reimplementation/'+n for n in ('__init__.py','print_zjs.py','print_jbig.py','print_jbig_tables.py','print_jbig_tpb.py','print_job.py','licenses/JBIG-GPL-2.0.txt')]
    with tempfile.TemporaryDirectory(prefix='m1136-print-job-isolated-') as temp:
        temp=Path(temp)
        for name in runtime+['test_print_job.py']:
            target=temp/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/name,target)
        prefix=f'import sys;sys.path.insert(0,{str(temp)!r}); '
        isoenv={k:v for k,v in pyenv.items() if (not k.startswith('M1136_') or k.startswith('M1136_PRINT_JOB_')) and k not in ('PYTHONHOME','PYTHONPATH')}
        iso=json.loads(run([sys.executable,'-I','-c',runner(['test_print_job'],prefix)],'isolated.log',cwd=temp,environment=isoenv).stdout)
        pureenv={k:v for k,v in isoenv.items() if not k.startswith('M1136_')}
        pure=json.loads(run([sys.executable,'-I','-c',runner(['test_print_job.TpbTests','test_print_job.JobTests'],prefix)],'isolated-no-native.log',cwd=temp,environment=pureenv).stdout)
        assert iso=={'tests':25,'failures':0,'errors':0,'skips':0} and pure=={'tests':18,'failures':0,'errors':0,'skips':0}
    from test_print_job import reference,codec_request,job_request,bitmap,page
    from driver_reimplementation.print_jbig_tpb import encode
    from driver_reimplementation.print_job import RasterPage,build_job,PROLOGUE,TWO_LINE_TP
    from driver_reimplementation.print_zjs import MonoPage,decode_stream
    sanitized=[]
    for w,h in ((1,1),(9,17),(33,129),(257,65)):
        for pattern in ('zero','one','checker','horizontal','random'):
            raw=bitmap(w,h,pattern);own=encode(raw,w,h,stripe_height=7,max_output=1048576)
            assert reference(exes['asan_ubsan'],codec_request('E',w,h,7,raw),environment=env)==own
            assert reference(exes['asan_ubsan'],codec_request('D',w,h,7,own),environment=env)==raw
            sanitized.append((w,h,pattern))
    ps=(page(),page(w=33,h=129),page(w=127,h=64,codec='three-line'))
    assert reference(exes['asan_ubsan'],job_request(ps),environment=env)==build_job(ps,max_job_bytes=1048576)
    (work/'sanitizer-cases.json').write_text(json.dumps({'image_encode_decode':sanitized,'multi_page_jobs':1},indent=2)+'\n')
    # Complete source raster already private and hash-verified; no user images.
    pbm=(ROOT/'analysis/reimplementation/jbig-core/full-raster-first/input.synthetic.pbm').read_bytes()
    header=b'P4\n4992 7016\n';assert pbm.startswith(header);raw=pbm[len(header):]
    pages=(RasterPage(MonoPage(4961,7016,600,600,9,7,0,0),raw,128,TWO_LINE_TP),page(w=64,h=9,codec='three-line'))
    start=time.perf_counter();cpu=time.process_time();job=build_job(pages,max_job_bytes=16777216)
    elapsed=time.perf_counter()-start;cpu=time.process_time()-cpu
    expected=reference(exes['normal'],job_request(pages));assert job==expected
    chunks=decode_stream(job[len(PROLOGUE):]);index=1;facts=[];private=work/'valid-full-job';private.mkdir(mode=0o700)
    def save(name,data):
        p=private/name;p.write_bytes(data);p.chmod(0o600)
    save('offline-only.job',job);save('public-reference.job',expected)
    for number,p in enumerate(pages):
        s=p.settings;mode=int(p.codec==TWO_LINE_TP)
        encoded_reference=reference(exes['normal'],codec_request('E',s.raster_width,s.height,p.stripe_height,p.bitmap,mode))
        assert chunks[index].kind==2 and chunks[index+1].kind==4
        bih=chunks[index+1].data;index+=2;hid=b''
        while chunks[index].kind==5:hid+=chunks[index].data;index+=1
        size=len(encoded_reference)-20;encoded=bih+hid[:size]
        assert encoded==encoded_reference and hid[size:]==b'\0'*((-size)%16)
        decoded=reference(exes['normal'],codec_request('D',s.raster_width,s.height,p.stripe_height,encoded,mode));assert decoded==p.bitmap
        assert [c.kind for c in chunks[index:index+2]]==[6,3];index+=2
        ph=f'P4\n{s.raster_width} {s.height}\n'.encode();save(f'page-{number}-input.pbm',ph+p.bitmap);save(f'page-{number}-decoded.pbm',ph+decoded);save(f'page-{number}.jbg',encoded)
        facts.append({'width':s.raster_width,'height':s.height,'codec':p.codec,'raw_bytes':len(p.bitmap),'jbig_bytes':len(encoded),'decoded_equal':True})
    assert chunks[index].kind==1 and index==len(chunks)-1
    full={'pages':facts,'job_bytes':len(job),'reference_job_bytes_equal':True,'python_job_elapsed_seconds':elapsed,'python_job_cpu_seconds':cpu,'pi_performance_measured':False,'device_acceptance_verified':False}
    (work/'full-job.json').write_text(json.dumps(full,indent=2)+'\n')
    # Preserve and rerun existing native coverage; no new USB/native core build.
    mapped_results={}
    for mode,cases in prev['mapped_native_rerun'].items():
        mapped_results[mode]={}
        for case,expected in cases.items():
            p=run([mapped/('mapped-'+mode),case],'mapped-'+mode+'-'+case+'.log');f=json.loads(p.stdout)
            assert not p.stderr and f==expected;mapped_results[mode][case]=f
    oldwork=ROOT/json.loads((ROOT/'analysis/reimplementation/usb-bridge/validation.json').read_text())['run_directory'];legacy={};controls={}
    for mode in ('normal','asan_ubsan','tsan'):
        legacy[mode]={}
        for prefix,expect in [('sim-abi-','10 ABI scenarios'),('old-usb-','20 native async scenarios'),('old-memory-abi-',None),('old-owner-',None)]:
            text=run([oldwork/(prefix+mode)],prefix+mode+'.log').stdout
            if expect:assert text.startswith(expect)
            else:
                f=json.loads(text)
                if prefix=='old-memory-abi-':assert f['native_abi_cases']==15 and not f['owners_remaining']
                else:assert f['native_cases']==22 and all(not f[k] for k in ('live_transfers','live_buffers','live_receipts'))
            legacy[mode][prefix]=text
    for name,needle in [('asan','heap-use-after-free'),('ubsan','signed integer overflow'),('tsan','ThreadSanitizer: data race')]:
        binary=oldwork/('expected-'+name);assert digest(binary)==prev['sanitizer_controls'][name]['binary_sha256']
        p=run([binary],'expected-'+name+'.log',required=False);assert p.returncode!=0 and needle in p.stderr
        controls[name]={'exit':p.returncode,'diagnostic':needle,'binary_sha256':digest(binary)}
    sources={name:digest(ROOT/name) for name in sorted(set(old)|set(NEW))}
    for name,h in sources.items():
        if name.endswith('.py'):ast.parse((ROOT/name).read_text(),feature_version=(3,11))
        p=work/'source-snapshot'/name;p.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/name,p)
    for name,h in {**sources,**old,**refs,**binaries,**original,**history,**prior_images}.items():assert digest(ROOT/name)==h,name
    development=['static-first.json','reference-first.cpp','reference-first','jbig-first.o','jbig-ar-first.o','compile-first.log','tests-first.log',
       'windows-bih-constructor.asm','windows-bih-serialization.asm','windows-bih-serialization-expanded.asm']
    result={'time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),'run_directory':str(work.relative_to(ROOT)),
      'scope':'P01/P02/P04 partial: two-line TP JBIG + bounded mono/simplex multi-page PJL/ZJS, offline only',
      'python_tests':tests,'new_python_tests':25,'isolated_python_tests':iso,'isolated_no_native_tests':pure,
      'tpb_input_stripe_cases_per_suite':283,'full_reference_jobs_per_suite':51,'page_extraction_decodes_per_suite':4,'negative_decode_cases_per_suite':3,
      'fresh_reference_sanitizer_cases':sanitized,'fresh_reference_sanitizer_jobs':1,'full_job':full,'static_findings':contract,
      'environment':{'system':platform.system(),'machine':platform.machine(),'python':platform.python_version(),'compiler':compiler},
      'source_hashes':sources,'reference_hashes':refs,'prior_binary_hashes':binaries,'binary_hashes':{str(p.relative_to(ROOT)):digest(p) for p in exes.values()},
      'reference_object_hashes':{str(p.relative_to(ROOT)):digest(p) for p in objects},'generated_reference_cpp':{str(cpp.relative_to(ROOT)):digest(cpp)},
      'mapped_native_rerun':mapped_results,'prior_native_tests':legacy,'sanitizer_controls':controls,
      'prior_sources_checked':len(old),'prior_sources_unchanged':len(old),'original_files_checked':len(original),'intentional_revisions':{},
      'historical_validation_hashes':history,'historical_source_transitions_checked':prev['historical_source_transitions_checked'],
      'first_source_hashes':{str(p.relative_to(ROOT)):digest(p) for p in (OUT/'source-first').rglob('*') if p.is_file()},
      'development_hashes':{str((OUT/n).relative_to(ROOT)):digest(OUT/n) for n in development},
      'prior_synthetic_file_hashes':prior_images,'synthetic_file_hashes':{str(p.relative_to(ROOT)):digest(p) for p in private.iterdir()},
      'fresh_public_reference_sanitizer_build':True,'python_encoder_sanitized':False,'new_public_downloads':False,
      'pi_contacted':False,'usb_usbmon_netlink_sysfs_accessed':False,'print_scan_or_service_changes':False,'vendor_dll_or_plugin_executed':False,
      'linux_pi_windows_runtime_tested':False,'independent_print_verified':False}
    text=json.dumps(result,indent=2)+'\n';(work/'validation.json').write_text(text)
    if not (OUT/'validation-first.json').exists():(OUT/'validation-first.json').write_text(text)
    (OUT/'validation.json').write_text(text);print(text)


if __name__=='__main__':main()
