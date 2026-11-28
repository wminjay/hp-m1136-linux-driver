#!/usr/bin/env python3
"""Immediate MX16 adaptation and existing rendering/job integration, offline."""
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
from inspect_print_atmove import inspect,reference_cpp
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
OUT=ROOT/'analysis/reimplementation/print-atmove'
CHANGED=['driver_reimplementation/print_job.py','driver_reimplementation/print_render.py']
NEW=['driver_reimplementation/print_jbig_at.py','test_print_atmove.py','tools/inspect_print_atmove.py','tools/validate_print_atmove.py',
     'analysis/reimplementation/print-atmove/reference-patched/jbig.c']


def main():
    previous_path=ROOT/'analysis/reimplementation/print-render/validation.json';prev=json.loads(previous_path.read_text());prior=prev['source_hashes']
    revisions={n:{'previous_snapshot':str((OUT/'baseline'/n).relative_to(ROOT)),'previous_sha256':prior[n],'current_sha256':digest(ROOT/n),
        'reason':'Explicit third codec routing only; rendering mathematics and old codec bodies unchanged'} for n in CHANGED}
    for n,h in prior.items():assert digest(ROOT/(revisions[n]['previous_snapshot'] if n in revisions else n))==h,n
    # Exact minimal edits, rather than an unexplained replacement of protected files.
    expected_job=(ROOT/revisions[CHANGED[0]]['previous_snapshot']).read_text()
    for a,b in [('from . import print_jbig,print_jbig_tpb','from . import print_jbig,print_jbig_tpb,print_jbig_at'),
      ("TWO_LINE_TP='two-line-tp'\nMAX_PAGES=32","TWO_LINE_TP='two-line-tp'\nTWO_LINE_AT16='two-line-at16'\nCODECS=(BASELINE,TWO_LINE_TP,TWO_LINE_AT16)\nMAX_PAGES=32"),
      ('self.codec not in (BASELINE,TWO_LINE_TP)','self.codec not in CODECS'),
      ('        codec=print_jbig.encode if page.codec==BASELINE else print_jbig_tpb.encode','        codec={BASELINE:print_jbig.encode,TWO_LINE_TP:print_jbig_tpb.encode,TWO_LINE_AT16:print_jbig_at.encode}[page.codec]')]:
        assert expected_job.count(a)==1;expected_job=expected_job.replace(a,b)
    assert expected_job==(ROOT/CHANGED[0]).read_text()
    expected_render=(ROOT/revisions[CHANGED[1]]['previous_snapshot']).read_text().replace('from .print_job import RasterPage','from .print_job import RasterPage,CODECS').replace("codec not in ('three-line','two-line-tp')",'codec not in CODECS')
    assert expected_render==(ROOT/CHANGED[1]).read_text()
    original=originals(ROOT);history={**prev['historical_validation_hashes'],str(previous_path.relative_to(ROOT)):digest(previous_path)}
    binaries={**prev['prior_binary_hashes'],**prev['binary_hashes']};images={**prev['prior_synthetic_file_hashes'],**prev['synthetic_file_hashes']};extra=prev['prior_reference_build_hashes']
    for n,h in {**original,**history,**binaries,**images,**extra,**prev['reference_hashes']}.items():assert digest(ROOT/n)==h,n
    for row in prev['historical_source_transitions_checked']:
        p=ROOT/'analysis/reimplementation'/row['stage']
        if not str(p).endswith('/validation.json'):p=p/'validation.json'
        r=json.loads(p.read_text());c=r['intentional_revisions'][row['path']]
        assert digest(ROOT/c['previous_snapshot'])==c['previous_sha256'] and r['source_hashes'][row['path']]==c['current_sha256']
    work=OUT/'runs'/datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f');work.mkdir(parents=True)
    env={**os.environ,'ASAN_OPTIONS':'halt_on_error=1:symbolize=0','UBSAN_OPTIONS':'halt_on_error=1','TSAN_OPTIONS':'halt_on_error=1:symbolize=0'}
    def run(args,name,*,cwd=ROOT,environment=None,required=True,input=None):
        args=list(map(str,args));p=subprocess.run(args,cwd=cwd,env=environment or env,input=input,capture_output=True,text=True,timeout=180,preexec_fn=no_core)
        (work/name).write_text(json.dumps({'command':args,'exit':p.returncode})+'\n--- stderr ---\n'+p.stderr+'\n--- stdout ---\n'+p.stdout)
        if required:assert p.returncode==0,(name,p.returncode)
        return p
    contract=inspect();refs={**prev['reference_hashes'],**contract['reference_hashes']};(work/'static-evidence.json').write_text(json.dumps(contract,indent=2)+'\n')
    cpp=work/'public-at-reference.cpp';cpp.write_text(reference_cpp());compiler=run(['/usr/bin/clang++','--version'],'compiler-version.log').stdout
    lib=ROOT/'analysis/reference-source/jbigkit-2.2/jbigkit-2.2/libjbig';exes={};objects=[]
    patched=ROOT/contract['reference_repair']['patched']
    underflow=json.loads((OUT/'reference-underflow.json').read_text())
    for name,h in underflow['artifacts'].items():assert digest(ROOT/name)==h,name
    broken=OUT/'runs/20261109-062137-158314/at-reference-asan_ubsan'
    control=run([broken],'original-reference-underflow-expected.log',required=False,input=(OUT/'reference-underflow-period8.txt').read_text())
    assert control.returncode!=0 and 'heap-buffer-overflow' in control.stderr and '32 bytes before' in control.stderr
    for mode,flags in [('normal',['-O2']),('asan_ubsan',['-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer'])]:
        objs=[]
        for source in ('jbig','jbig_ar'):
            target=work/(source+'-'+mode+'.o');objs.append(target);objects.append(target)
            run(['/usr/bin/clang','-std=c11',*flags,'-I',lib,'-c',patched if source=='jbig' else lib/(source+'.c'),'-o',target],'compile-'+source+'-'+mode+'.log')
        exes[mode]=work/('at-reference-'+mode)
        run(['/usr/bin/clang++','-std=c++17','-Wall','-Wextra',*flags,'-I',lib,cpp,*objs,'-o',exes[mode]],'compile-at-'+mode+'.log')
    legacy_reference=work/'repaired-core-reference';selftest=work/'repaired-upstream-selftest'
    for source,target in ((ROOT/'tools/jbig_reference.c',legacy_reference),(lib/'tstcodec.c',selftest)):
        run(['/usr/bin/clang','-std=c11','-O2','-I',lib,source,work/'jbig-normal.o',work/'jbig_ar-normal.o','-o',target],'compile-'+target.name+'.log')
    up=run([selftest],'repaired-upstream-selftest.log');assert 'the library has PASSED the test suite.' in up.stdout
    def runner(names,prefix=''):
        return prefix+f'import unittest,json,sys; s=unittest.defaultTestLoader.loadTestsFromNames({names!r}); r=unittest.TextTestRunner(verbosity=2).run(s); print(json.dumps({{"tests":r.testsRun,"failures":len(r.failures),"errors":len(r.errors),"skips":len(r.skipped)}})); sys.exit(not r.wasSuccessful() or bool(r.skipped))'
    def stage(name):return ROOT/json.loads((ROOT/'analysis/reimplementation'/name/'validation.json').read_text())['run_directory']
    mapped=stage('mapped-owner');artifacts=stage('usbmon-offline');suffix='.dylib' if platform.system()=='Darwin' else '.so'
    pyenv={**env,'M1136_NATIVE_MEMORY_LIB':str(artifacts/('libmemory-normal'+suffix)),'M1136_USB_SIM_LIB':str(artifacts/('libsim-normal'+suffix))}
    for key,path in [('M1136_MAPPED_TEST',mapped/'mapped-normal'),('M1136_JBIG_REFERENCE',legacy_reference),
       ('M1136_PRINT_JOB_REFERENCE',exes['normal']),('M1136_RENDER_REFERENCE',stage('print-render')/'render-reference-normal'),('M1136_AT_REFERENCE',exes['normal'])]:
        pyenv[key+'_BIN']=str(path);pyenv[key+'_SHA256']=digest(path)
    modules=OLD_TESTS+['test_scanner_usb_packets','test_scanner_usb_sim','test_scanner_usb_backend','test_scanner_usbmon','test_scanner_capture_io','test_scanner_usbmon_reader',
      'test_scanner_mapped_owner','test_scanner_process_provider','test_scanner_process_boundary','test_print_zjs','test_print_jbig','test_print_job','test_print_render','test_print_atmove']
    tests=json.loads(run([sys.executable,'-c',runner(modules)],'python-all.log',environment=pyenv).stdout);assert tests=={'tests':978,'failures':0,'errors':0,'skips':0}
    runtime=['driver_reimplementation/'+n for n in ('__init__.py','print_zjs.py','print_jbig.py','print_jbig_tables.py','print_jbig_tpb.py','print_jbig_at.py','print_job.py','print_render.py','licenses/JBIG-GPL-2.0.txt')]
    with tempfile.TemporaryDirectory(prefix='m1136-at-isolated-') as temp:
        temp=Path(temp)
        for n in runtime+['test_print_atmove.py']:
            p=temp/n;p.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/n,p)
        prefix=f'import sys;sys.path.insert(0,{str(temp)!r}); '
        isoenv={k:v for k,v in pyenv.items() if (not k.startswith('M1136_') or k.startswith('M1136_AT_')) and k not in ('PYTHONHOME','PYTHONPATH')}
        iso=json.loads(run([sys.executable,'-I','-c',runner(['test_print_atmove'],prefix)],'isolated.log',cwd=temp,environment=isoenv).stdout)
        pureenv={k:v for k,v in isoenv.items() if not k.startswith('M1136_')}
        pure=json.loads(run([sys.executable,'-I','-c',runner(['test_print_atmove.AdaptiveTests'],prefix)],'isolated-no-native.log',cwd=temp,environment=pureenv).stdout)
        assert iso=={'tests':17,'failures':0,'errors':0,'skips':0} and pure=={'tests':12,'failures':0,'errors':0,'skips':0}
    from test_print_atmove import periodic,markers,reference,job_reference
    from driver_reimplementation.print_jbig_at import encode
    from driver_reimplementation.print_job import RasterPage,build_job,PROLOGUE,TWO_LINE_AT16
    from driver_reimplementation.print_zjs import MonoPage,decode_stream
    from driver_reimplementation.print_render import GrayRaster,RenderPlan,render
    sanitized=[]
    for period in (5,8,12,16):
        for stripe in (1,7,32,128):
            raw=periodic(256,129,stripe,(period,));own=encode(raw,256,129,stripe_height=stripe,max_output=1048576)
            assert reference(exes['asan_ubsan'],'E',256,129,stripe,raw,environment=env)==own
            assert reference(exes['asan_ubsan'],'D',256,129,stripe,own,environment=env)==raw
            sanitized.append({'period':period,'stripe':stripe,'moves':markers(own)})
    (work/'sanitizer-cases.json').write_text(json.dumps(sanitized,indent=2)+'\n')
    # Persist a switching-pattern witness, not merely MX=16 in the header.
    private=work/'valid-adaptive';private.mkdir(mode=0o700)
    def save(n,b):
        p=private/n;p.write_bytes(b);p.chmod(0o600)
    raw=periodic(256,128,32);encoded=encode(raw,256,128,stripe_height=32,max_output=100000)
    witness=markers(encoded);assert len(witness)>=2
    expected=reference(exes['normal'],'E',256,128,32,raw);decoded=reference(exes['normal'],'D',256,128,32,encoded);assert expected==encoded and decoded==raw
    save('switching-input.pbm',b'P4\n256 128\n'+raw);save('switching-decoded.pbm',b'P4\n256 128\n'+decoded);save('switching.jbg',encoded)
    (work/'actual-move-witness.json').write_text(json.dumps({'moves':witness,'encoded_bytes':len(encoded),'equal_to_reference':True},indent=2)+'\n')
    # Prior private Gray8 fixture is preserved; render with the new explicit codec.
    gray=(stage('print-render')/'gray-to-job/input.synthetic.pgm').read_bytes();prefix=b'P5\n4961 7016\n255\n';assert gray.startswith(prefix)
    src=GrayRaster(4961,7016,4961,'top-down',gray[len(prefix):]);settings=MonoPage(4961,7016,600,600,9,7,0,0)
    plan=RenderPlan(0,False,0,0,'bayer4',None,0,0)
    start=time.perf_counter();rendered=render(src,settings,plan,stripe_height=128,codec=TWO_LINE_AT16);render_seconds=time.perf_counter()-start
    prior_pbm=(stage('print-render')/'gray-to-job/rendered.pbm').read_bytes();pbm_prefix=b'P4\n4992 7016\n';assert pbm_prefix+rendered.raster.bitmap==prior_pbm
    start=time.perf_counter();output=build_job((rendered.raster,),max_job_bytes=16777216);job_seconds=time.perf_counter()-start
    expected=job_reference(exes['normal'],(rendered.raster,));assert output==expected
    reference_encoded=reference(exes['normal'],'E',4992,7016,128,rendered.raster.bitmap)
    chunks=decode_stream(output[len(PROLOGUE):]);bih=next(c.data for c in chunks if c.kind==4);hid=b''.join(c.data for c in chunks if c.kind==5);n=len(reference_encoded)-20
    encoded=bih+hid[:n];assert encoded==reference_encoded and hid[n:]==b'\0'*((-n)%16)
    decoded=reference(exes['normal'],'D',4992,7016,128,encoded);assert decoded==rendered.raster.bitmap
    save('full-rendered.pbm',pbm_prefix+rendered.raster.bitmap);save('full-decoded.pbm',pbm_prefix+decoded);save('full.jbg',encoded);save('offline-only.job',output);save('public-reference.job',expected)
    full={'width':4992,'height':7016,'render_seconds':render_seconds,'compress_assemble_seconds':job_seconds,'job_bytes':len(output),'jbig_bytes':len(encoded),
      'moves':markers(encoded),'full_job_reference_equal':True,'rendered_pixels_unchanged':True,'decoded_bits_equal':True,'pi_performance_measured':False}
    (work/'full-adaptive-job.json').write_text(json.dumps(full,indent=2)+'\n')
    mapped_results={}
    for mode,cases in prev['mapped_native_rerun'].items():
        mapped_results[mode]={}
        for case,expected in cases.items():
            q=run([mapped/('mapped-'+mode),case],'mapped-'+mode+'-'+case+'.log');facts=json.loads(q.stdout);assert not q.stderr and facts==expected;mapped_results[mode][case]=facts
    oldwork=stage('usb-bridge');legacy={};controls={}
    for mode in ('normal','asan_ubsan','tsan'):
        legacy[mode]={}
        for pfx,expect in [('sim-abi-','10 ABI scenarios'),('old-usb-','20 native async scenarios'),('old-memory-abi-',None),('old-owner-',None)]:
            text=run([oldwork/(pfx+mode)],pfx+mode+'.log').stdout
            if expect:assert text.startswith(expect)
            else:
                f=json.loads(text)
                if pfx=='old-memory-abi-':assert f['native_abi_cases']==15 and not f['owners_remaining']
                else:assert f['native_cases']==22 and all(not f[k] for k in ('live_transfers','live_buffers','live_receipts'))
            legacy[mode][pfx]=text
    for name,needle in [('asan','heap-use-after-free'),('ubsan','signed integer overflow'),('tsan','ThreadSanitizer: data race')]:
        binary=oldwork/('expected-'+name);assert digest(binary)==prev['sanitizer_controls'][name]['binary_sha256']
        q=run([binary],'expected-'+name+'.log',required=False);assert q.returncode!=0 and needle in q.stderr
        controls[name]={'exit':q.returncode,'diagnostic':needle,'binary_sha256':digest(binary)}
    source_names=set(prior)|set(NEW)|{c['previous_snapshot'] for c in revisions.values()};sources={n:digest(ROOT/n) for n in sorted(source_names)}
    for n,h in sources.items():
        if n.endswith('.py'):ast.parse((ROOT/n).read_text(),feature_version=(3,11))
        target=work/'source-snapshot'/n;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/n,target)
    for n,h in {**sources,**original,**history,**binaries,**refs,**images,**extra}.items():assert digest(ROOT/n)==h,n
    development=['reference-first.cpp','reference-first','jbig-first.o','jbig-ar-first.o','compile-first.log','tests-first.log','static-first.json','windows-stripe-marker.asm','validation-run-first.log','reference-underflow.json']
    transitions=prev['historical_source_transitions_checked']+[{'stage':'print-atmove','path':n,'old':revisions[n]['previous_sha256'],'new':revisions[n]['current_sha256']} for n in CHANGED]
    result={'time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),'run_directory':str(work.relative_to(ROOT)),
      'scope':'P01 partial: true immediate ATMOVE MX16 with TP, public selection policy, integrated render/job; not Windows policy parity',
      'python_tests':tests,'new_python_tests':17,'isolated_python_tests':iso,'isolated_no_native_tests':pure,'image_reference_pairs_per_suite':109,'mixed_reference_jobs_per_suite':3,
      'actual_move_witness':witness,'fresh_reference_sanitizer_cases':sanitized,'full_adaptive_job':full,'static_findings':contract,
      'reference_underflow_evidence':underflow,'original_reference_expected_failure':{'exit':control.returncode,'binary_sha256':digest(broken)},
      'repaired_reference_selftest_passed':True,'old_codec_tests_use_repaired_reference':True,
      'source_before_reference_fix':{str(p.relative_to(ROOT)):digest(p) for p in (OUT/'source-before-reference-fix').rglob('*') if p.is_file()},
      'source_hashes':sources,'reference_hashes':refs,'prior_binary_hashes':binaries,'binary_hashes':{str(e.relative_to(ROOT)):digest(e) for e in (*exes.values(),legacy_reference,selftest)},
      'reference_object_hashes':{str(p.relative_to(ROOT)):digest(p) for p in objects},'generated_reference_cpp':{str(cpp.relative_to(ROOT)):digest(cpp)},'prior_reference_build_hashes':extra,
      'prior_synthetic_file_hashes':images,'synthetic_file_hashes':{str(p.relative_to(ROOT)):digest(p) for p in private.iterdir()},
      'intentional_revisions':revisions,'prior_sources_checked':len(prior),'prior_sources_unchanged':len(prior)-len(revisions),'original_files_checked':len(original),
      'historical_validation_hashes':history,'historical_source_transitions_checked':transitions,
      'first_source_hashes':{str(p.relative_to(ROOT)):digest(p) for p in (OUT/'source-first').rglob('*') if p.is_file()},
      'development_hashes':{str((OUT/n).relative_to(ROOT)):digest(OUT/n) for n in development},
      'mapped_native_rerun':mapped_results,'prior_native_tests':legacy,'sanitizer_controls':controls,
      'environment':{'system':platform.system(),'machine':platform.machine(),'python':platform.python_version(),'compiler':compiler},
      'fresh_reference_sanitizer_build':True,'python_encoder_sanitized':False,'immediate_adaptive_template_movement_implemented':True,
      'deferred_atmove_or_windows_policy_equivalence':False,'pi_contacted':False,'usb_usbmon_netlink_sysfs_accessed':False,'print_scan_or_service_changes':False,
      'vendor_dll_or_plugin_executed':False,'new_downloads':False,'original_user_images_read':False,'linux_pi_windows_runtime_tested':False,'independent_print_verified':False}
    text=json.dumps(result,indent=2)+'\n';(work/'validation.json').write_text(text)
    if not (OUT/'validation-first.json').exists():(OUT/'validation-first.json').write_text(text)
    (OUT/'validation.json').write_text(text);print(text)


if __name__=='__main__':main()
