#!/usr/bin/env python3
"""Local gated parent integration using the TWO already-audited Mac gate builds.
No C build, Pi connection, ARM/production execution or new executable allowlist
input. Keeps actual native runs separate from the mocked Linux five-fd branch.
"""
import ast
import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import resource
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from driver_reimplementation.print_native_receipts import SOURCE_PINS
from driver_reimplementation.print_gated_parent import DARWIN_GATE_BUILDS
from tools.inspect_print_usb import ALLOWED

NEW=('driver_reimplementation/print_gated_parent.py','tools/test_print_gated_parent.py','tools/validate_print_gated_parent.py',
     'driver_reimplementation/print_child_maps.py','tools/test_print_child_maps.py')
SHARED=('driver_reimplementation/print_fake_admission.py','driver_reimplementation/print_linux_parent.py',
        'driver_reimplementation/print_parent_rehearsal.py','driver_reimplementation/print_parent_receipts.py',
        'driver_reimplementation/print_native_plan.py','driver_reimplementation/print_transaction.py',
        'driver_reimplementation/print_native_receipts.py','driver_reimplementation/native/print_fake_admission_main.c')

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def need(ok,why):
    if not ok:raise RuntimeError(why)
def put(p,b):
    p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with p.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
def save(p,v):put(p,(json.dumps(v,indent=2,sort_keys=True)+'\n').encode())

def main():
    need(platform.system()=='Darwin' and platform.machine()=='arm64','Local Darwin ARM64 qualification only')
    os.umask(0o077);resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    w=ROOT/'analysis/reimplementation/print-usb/gated-parent'/datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S-%f')
    w.mkdir(mode=0o700,parents=True);print(str(w),flush=True)
    inputs=(*NEW,*SHARED,*(str(Path('driver_reimplementation/native')/n) for n in SOURCE_PINS))
    pins={p:sha(ROOT/p) for p in inputs}
    for name,pin in SOURCE_PINS.items():need(sha(ROOT/'driver_reimplementation/native'/name)==pin,'Old native source changed')
    old=ROOT/'analysis/reimplementation/print-usb/fake-admission/20261117-024539-341123'
    old_validation=json.loads((old/'validation.json').read_bytes())
    for name in ('driver_reimplementation/print_fake_admission.py','driver_reimplementation/native/print_fake_admission_main.c'):
        need(pins[name]==old_validation['source_pins'][name],'Gate source changed since native qualification')
    prior=json.loads((ROOT/'analysis/reimplementation/print-usb/linux-parent/20261115-053443/package/bundle/manifest.json').read_bytes())
    for name in SHARED[1:6]:need(pins[name]==prior['files'][name]['sha256'],'Shared flow changed since pinned package')
    for name in inputs:put(w/'sources'/name,(ROOT/name).read_bytes())
    for name in NEW:ast.parse((ROOT/name).read_text(),feature_version=(3,11))
    env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C','PYTHONDONTWRITEBYTECODE':'1',
         'ASAN_OPTIONS':'halt_on_error=1:symbolize=0','UBSAN_OPTIONS':'halt_on_error=1:symbolize=0'}
    commands=[];audits={};results={}
    def run(args,label,environment=env):
        args=list(map(str,args));need(args[0] in (sys.executable,'/usr/bin/nm','/usr/bin/otool'),'Unexpected executable')
        with (w/(label+'.stdout')).open('xb') as out,(w/(label+'.stderr')).open('xb') as err:
            p=subprocess.Popen(args,cwd=ROOT,env=environment,stdin=subprocess.DEVNULL,stdout=out,stderr=err,close_fds=True)
            code=p.wait()
        record=dict(command=args,observed_returncode=code);commands.append(record);save(w/(label+'.process.json'),record)
        need(code==0,'Preserved local failure: '+label)
        return (w/(label+'.stdout')).read_bytes()
    for variant in ('normal','sanitized'):
        binary=old/('fake-admission-'+variant);pin=sha(binary)
        need(pin in DARWIN_GATE_BUILDS and DARWIN_GATE_BUILDS[pin]==(variant=='sanitized'),'Qualified image pin mismatch')
        symbols=run(['/usr/bin/nm','-g',binary],variant+'-symbols').decode()
        undef=run(['/usr/bin/nm','-u',binary],variant+'-undefined').decode()
        libs=run(['/usr/bin/otool','-L',binary],variant+'-dependencies').decode()
        need(set(re.findall(r'^\S+\s+T\s+_(libusb_\w+)$',symbols,re.M))==ALLOWED,'Not exact strong fake symbols')
        need(re.search(r'^\S+\s+T\s+_pu_existing_fake_transaction_main$',symbols,re.M),'Not gated fake entry')
        need(not re.search(r'_libusb_\w+|_(?:dlopen|dlsym|ioctl|system|execve|posix_spawn)\b',undef),'Unexpected imports')
        actual=set(re.findall(r'^\s+(\S+) \(compatibility version',libs,re.M));expected={'/usr/lib/libSystem.B.dylib'}
        if variant=='sanitized':expected.add('@rpath/libclang_rt.asan_osx_dynamic.dylib')
        need(actual==expected,'Dependency declaration mismatch')
        audits[str(binary)]=dict(sha256=pin,libraries=sorted(actual),new_build=False)
    def tests(label,names,environment,options=()):
        code='import resource,unittest,json,sys; resource.setrlimit(resource.RLIMIT_CORE,(0,0)); sys.path.insert(0,'+repr(str(ROOT))+'); s=unittest.defaultTestLoader.loadTestsFromNames('+repr(names)+'); r=unittest.TextTestRunner(verbosity=2).run(s); print(json.dumps(dict(tests=r.testsRun,failures=len(r.failures),errors=len(r.errors),skips=len(r.skipped)))); sys.exit(not r.wasSuccessful() or bool(r.skipped))'
        results[label]=json.loads(run([sys.executable,*options,'-I','-S','-B','-c',code],label,environment))
    for variant in ('normal','sanitized'):
        cases=w/('cases-'+variant);cases.mkdir(mode=0o700)
        local=dict(env,M1136_GATED_PARENT_TESTS='local-reviewed-fakes',M1136_GATED_VARIANT=variant,M1136_GATED_CASE_ROOT=str(cases))
        tests('integrated-'+variant,['tools.test_print_gated_parent'],local)
    tests('optimized-models',['tools.test_print_gated_parent.ModelTests'],env,('-O',))
    tests('child-maps-models',['tools.test_print_child_maps'],env)
    tests('optimized-child-maps-models',['tools.test_print_child_maps'],env,('-O',))
    old_mac=ROOT/'analysis/reimplementation/print-usb/native-journal/20261114-011735-748736'
    regression=dict(env);oldpins={}
    for role,leaf,pin in (('CLI','cli','3c520a98736ca91bdf8e92b33d29686970f5819a380ebd2d6cc4e7ee4d7ce1df'),
                          ('FAULTS','faults','a4d2e08c7996e2a424c232195a35676efed6026cf1bbea21affebce054d1c8c2')):
        need(sha(old_mac/leaf)==pin,'Old Mac fake pin mismatch');oldpins[str(old_mac/leaf)]=pin
        regression['M1136_PARENT_'+role+'_BIN']=str(old_mac/leaf);regression['M1136_PARENT_'+role+'_SHA256']=pin
    tests('adjacent-regressions',['tools.test_print_linux_parent','test_print_parent_rehearsal',
          'tools.test_print_native_receipts','tools.test_print_fake_admission.ChannelTests'],regression)
    for name,pin in pins.items():need(sha(ROOT/name)==pin,'Source changed during tests')
    for path,facts in audits.items():need(sha(Path(path))==facts['sha256'],'Audited gate image changed')
    for path,pin in oldpins.items():need(sha(Path(path))==pin,'Old Mac fake changed')
    report=dict(scope='local integrated gated fake parent qualification',source_pins=pins,audited_images=audits,
                prior_parent_fake_pins=oldpins,tests=results,commands=commands,new_C_build=False,
                pi_contacted=False,ARM_or_production_executed=False,Linux_procfd_branch_model_only=True,
                linux_gated_build_allowlist_empty=True,child_proc_observations_model_only=True,
                genuine_approval_or_maintenance_implemented=False,
                full_repository_suite_run=False,Python311_runtime_tested=False)
    save(w/'validation.json',report);print(json.dumps(dict(work=str(w),tests=results),indent=2))

if __name__=='__main__':main()
