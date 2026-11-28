#!/usr/bin/env python3
"""Gray rendering -> real JBIG -> offline job; immutable previous lineage."""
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
from inspect_print_render import inspect
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
OUT=ROOT/'analysis/reimplementation/print-render'
NEW=['driver_reimplementation/print_render.py','tools/render_reference.c','test_print_render.py','tools/inspect_print_render.py','tools/validate_print_render.py']


def main():
    prevpath=ROOT/'analysis/reimplementation/print-job/validation.json';prev=json.loads(prevpath.read_text());old=prev['source_hashes']
    original=originals(ROOT);history={**prev['historical_validation_hashes'],str(prevpath.relative_to(ROOT)):digest(prevpath)}
    binaries={**prev['prior_binary_hashes'],**prev['binary_hashes']};images={**prev['prior_synthetic_file_hashes'],**prev['synthetic_file_hashes']}
    extra={**prev['reference_object_hashes'],**prev['generated_reference_cpp']}
    for name,h in {**old,**original,**history,**binaries,**images,**extra,**prev['reference_hashes']}.items():assert digest(ROOT/name)==h,name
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
    contract=inspect();refs={**prev['reference_hashes'],**contract['reference_hashes']};(work/'static-evidence.json').write_text(json.dumps(contract,indent=2)+'\n')
    compiler=run(['/usr/bin/clang','--version'],'compiler-version.log').stdout;exes={}
    for mode,flags in [('normal',['-O2']),('asan_ubsan',['-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer'])]:
        exes[mode]=work/('render-reference-'+mode)
        run(['/usr/bin/clang','-std=c11','-Wall','-Wextra',*flags,ROOT/'tools/render_reference.c','-o',exes[mode]],'compile-'+mode+'.log')
    def runner(names,prefix=''):
        return prefix+f'import unittest,json,sys; s=unittest.defaultTestLoader.loadTestsFromNames({names!r}); r=unittest.TextTestRunner(verbosity=2).run(s); print(json.dumps({{"tests":r.testsRun,"failures":len(r.failures),"errors":len(r.errors),"skips":len(r.skipped)}})); sys.exit(not r.wasSuccessful() or bool(r.skipped))'
    mapped=ROOT/json.loads((ROOT/'analysis/reimplementation/mapped-owner/validation.json').read_text())['run_directory']
    artifacts=ROOT/json.loads((ROOT/'analysis/reimplementation/usbmon-offline/validation.json').read_text())['run_directory'];suffix='.dylib' if platform.system()=='Darwin' else '.so'
    jbig=ROOT/json.loads((ROOT/'analysis/reimplementation/jbig-core/validation.json').read_text())['run_directory']/'jbig-reference-normal'
    job=ROOT/prev['run_directory']/'public-job-normal'
    pyenv={**env,'M1136_NATIVE_MEMORY_LIB':str(artifacts/('libmemory-normal'+suffix)),'M1136_USB_SIM_LIB':str(artifacts/('libsim-normal'+suffix)),
      'M1136_MAPPED_TEST_BIN':str(mapped/'mapped-normal'),'M1136_MAPPED_TEST_SHA256':digest(mapped/'mapped-normal'),
      'M1136_JBIG_REFERENCE_BIN':str(jbig),'M1136_JBIG_REFERENCE_SHA256':digest(jbig),
      'M1136_PRINT_JOB_REFERENCE_BIN':str(job),'M1136_PRINT_JOB_REFERENCE_SHA256':digest(job),
      'M1136_RENDER_REFERENCE_BIN':str(exes['normal']),'M1136_RENDER_REFERENCE_SHA256':digest(exes['normal'])}
    modules=OLD_TESTS+['test_scanner_usb_packets','test_scanner_usb_sim','test_scanner_usb_backend','test_scanner_usbmon','test_scanner_capture_io','test_scanner_usbmon_reader',
      'test_scanner_mapped_owner','test_scanner_process_provider','test_scanner_process_boundary','test_print_zjs','test_print_jbig','test_print_job','test_print_render']
    tests=json.loads(run([sys.executable,'-c',runner(modules)],'python-all.log',environment=pyenv).stdout);assert tests=={'tests':961,'failures':0,'errors':0,'skips':0}
    runtime=['driver_reimplementation/'+n for n in ('__init__.py','print_zjs.py','print_jbig.py','print_jbig_tables.py','print_jbig_tpb.py','print_job.py','print_render.py','licenses/JBIG-GPL-2.0.txt')]
    with tempfile.TemporaryDirectory(prefix='m1136-render-isolated-') as temp:
        temp=Path(temp)
        for n in runtime+['test_print_render.py']:
            p=temp/n;p.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/n,p)
        prefix=f'import sys;sys.path.insert(0,{str(temp)!r}); '
        isoenv={k:v for k,v in pyenv.items() if (not k.startswith('M1136_') or k.startswith(('M1136_PRINT_JOB_','M1136_RENDER_'))) and k not in ('PYTHONHOME','PYTHONPATH')}
        iso=json.loads(run([sys.executable,'-I','-c',runner(['test_print_render'],prefix)],'isolated.log',cwd=temp,environment=isoenv).stdout)
        pureenv={k:v for k,v in isoenv.items() if not k.startswith('M1136_')}
        pure=json.loads(run([sys.executable,'-I','-c',runner(['test_print_render.SourceTests','test_print_render.RenderTests'],prefix)],'isolated-no-native.log',cwd=temp,environment=pureenv).stdout)
        assert iso=={'tests':23,'failures':0,'errors':0,'skips':0} and pure=={'tests':20,'failures':0,'errors':0,'skips':0}
    from driver_reimplementation.print_render import GrayRaster,RenderPlan,render
    from driver_reimplementation.print_job import build_job,PROLOGUE
    from driver_reimplementation.print_zjs import MonoPage,decode_stream
    from test_print_render import reference,public_decode
    from test_print_job import reference as job_reference,codec_request
    sanitized=[]
    for rot in (0,90,180,270):
        for mirror in (False,True):
            for method in ('threshold','bayer4'):
                src=GrayRaster(13,7,16,'bottom-up',bytes((i*37)%256 for i in range(112)))
                tw,th=(7,13) if rot%180 else (13,7);s=MonoPage(tw+4,th+5,600,600,9,7,0,0)
                p=RenderPlan(rot,mirror,2,3,method,128 if method=='threshold' else None,0,0)
                result=render(src,s,p,stripe_height=128,codec='two-line-tp')
                assert reference(exes['asan_ubsan'],src,s,p,environment=env)==result.raster.bitmap;sanitized.append((rot,mirror,method))
    (work/'sanitizer-cases.json').write_text(json.dumps(sanitized,indent=2)+'\n')
    # New synthetic full-page Gray8 fixture, not an original scan or photo.
    w,h=4961,7016;data=bytearray(w*h);ramp=bytes(x*256//w for x in range(w));tables=[bytes((v+k)%256 for v in range(256)) for k in range(256)]
    for y in range(h):
        row=bytearray(ramp.translate(tables[(y//64)%256]));row[y%w]=0;row[w-1-y%w]=255;data[y*w:(y+1)*w]=row
    src=GrayRaster(w,h,w,'top-down',bytes(data));del data
    s=MonoPage(w,h,600,600,9,7,0,0);p=RenderPlan(0,False,0,0,'bayer4',None,0,0)
    private=work/'gray-to-job';private.mkdir(mode=0o700)
    def save(n,b):
        target=private/n;target.write_bytes(b);target.chmod(0o600)
    save('input.synthetic.pgm',f'P5\n{w} {h}\n255\n'.encode()+src.data)
    start=time.perf_counter();result=render(src,s,p,stripe_height=128,codec='two-line-tp');render_seconds=time.perf_counter()-start
    oracle=reference(exes['normal'],src,s,p);assert oracle==result.raster.bitmap and result.source is src
    start=time.perf_counter();output=build_job((result.raster,),max_job_bytes=16777216);job_seconds=time.perf_counter()-start
    encoded=job_reference(job,codec_request('E',s.raster_width,h,128,result.raster.bitmap))
    chunks=decode_stream(output[len(PROLOGUE):]);bih=next(c.data for c in chunks if c.kind==4);hid=b''.join(c.data for c in chunks if c.kind==5);n=len(encoded)-20
    assert bih+hid[:n]==encoded and hid[n:]==b'\0'*((-n)%16)
    decoded=public_decode(job,s.raster_width,h,128,bih+hid[:n]);assert decoded==oracle
    prefix=f'P4\n{s.raster_width} {h}\n'.encode()
    save('rendered.pbm',prefix+result.raster.bitmap);save('c-model.pbm',prefix+oracle);save('decoded.pbm',prefix+decoded)
    save('encoded.jbg',encoded);save('offline-only.job',output)
    full={'source_width':w,'height':h,'raster_width':s.raster_width,'gray_bytes':len(src.data),'packed_bytes':len(result.raster.bitmap),'jbig_bytes':len(encoded),'job_bytes':len(output),
      'render_seconds':render_seconds,'compress_assemble_seconds':job_seconds,'new_c_model_equal':True,'decoded_rendered_bits_equal':True,
      'gray_to_binary_is_lossy':True,'device_printable_area_verified':False,'pi_performance_measured':False}
    (work/'full-gray-job.json').write_text(json.dumps(full,indent=2)+'\n')
    mapped_results={}
    for mode,cases in prev['mapped_native_rerun'].items():
        mapped_results[mode]={}
        for case,expected in cases.items():
            q=run([mapped/('mapped-'+mode),case],'mapped-'+mode+'-'+case+'.log');facts=json.loads(q.stdout);assert not q.stderr and facts==expected;mapped_results[mode][case]=facts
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
        q=run([binary],'expected-'+name+'.log',required=False);assert q.returncode!=0 and needle in q.stderr
        controls[name]={'exit':q.returncode,'diagnostic':needle,'binary_sha256':digest(binary)}
    sources={n:digest(ROOT/n) for n in sorted(set(old)|set(NEW))}
    for n,hsh in sources.items():
        if n.endswith('.py'):ast.parse((ROOT/n).read_text(),feature_version=(3,11))
        target=work/'source-snapshot'/n;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/n,target)
    for n,hsh in {**sources,**old,**original,**history,**refs,**binaries,**images,**extra}.items():assert digest(ROOT/n)==hsh,n
    development=['reference-first','compile-first.log','tests-first.log','windows-derived-encoder.asm']
    result={'time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),'run_directory':str(work.relative_to(ROOT)),
      'scope':'P01/P02 partial: explicit Gray8 threshold/Bayer4, geometry, packed raster -> JBIG -> offline job; not vendor rendering parity',
      'python_tests':tests,'new_python_tests':23,'isolated_python_tests':iso,'isolated_no_native_tests':pure,'c_model_comparisons_per_suite':328,'render_job_decode_case_per_suite':1,
      'full_gray_job':full,'static_findings':contract,'fresh_model_sanitizer_cases':sanitized,
      'source_hashes':sources,'reference_hashes':refs,'prior_binary_hashes':binaries,'binary_hashes':{str(e.relative_to(ROOT)):digest(e) for e in exes.values()},
      'prior_reference_build_hashes':extra,'prior_synthetic_file_hashes':images,'synthetic_file_hashes':{str(f.relative_to(ROOT)):digest(f) for f in private.iterdir()},
      'historical_validation_hashes':history,'historical_source_transitions_checked':prev['historical_source_transitions_checked'],'intentional_revisions':{},
      'prior_sources_checked':len(old),'prior_sources_unchanged':len(old),'original_files_checked':len(original),
      'first_source_hashes':{str(f.relative_to(ROOT)):digest(f) for f in (OUT/'source-first').rglob('*') if f.is_file()},
      'development_hashes':{str((OUT/n).relative_to(ROOT)):digest(OUT/n) for n in development},
      'mapped_native_rerun':mapped_results,'prior_native_tests':legacy,'sanitizer_controls':controls,
      'environment':{'system':platform.system(),'machine':platform.machine(),'python':platform.python_version(),'compiler':compiler},
      'new_c_model_is_vendor_or_external_reference':False,'fresh_model_sanitizer_build':True,'python_renderer_sanitized':False,
      'adaptive_template_movement_implemented':False,'pi_contacted':False,'usb_usbmon_netlink_sysfs_accessed':False,
      'print_scan_or_service_changes':False,'vendor_dll_or_plugin_executed':False,'new_downloads':False,'original_user_images_read':False,
      'linux_pi_windows_runtime_tested':False,'independent_print_verified':False}
    text=json.dumps(result,indent=2)+'\n';(work/'validation.json').write_text(text)
    if not (OUT/'validation-first.json').exists():(OUT/'validation-first.json').write_text(text)
    (OUT/'validation.json').write_text(text);print(text)


if __name__=='__main__':main()
