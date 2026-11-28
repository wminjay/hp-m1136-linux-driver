#!/usr/bin/env python3
"""LOCAL Darwin qualification of the fake READY/decision rendezvous. No Pi.

Builds only fake-linked new entry and tiny sanitizer controls. Old production
source/guards and existing Linux/Mac execution allowlists stay unchanged.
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
from tools.inspect_print_usb import ALLOWED

SOURCES=('driver_reimplementation/native/print_fake_admission_main.c',
         'driver_reimplementation/print_fake_admission.py','tools/test_print_fake_admission.py',
         'tools/validate_print_fake_admission.py')
EXISTING=('driver_reimplementation/native/print_usb_linux.c','driver_reimplementation/native/print_usb_linux.h',
          'driver_reimplementation/native/print_usb_journal.c','driver_reimplementation/native/print_usb_journal.h',
          'driver_reimplementation/native/print_usb_transaction_main.c','driver_reimplementation/native/print_sha256.h',
          'tools/print_usb_fake.c','tools/print_usb_fake.h','analysis/reference-source/libusb-1.0.26/libusb/libusb.h',
          'driver_reimplementation/licenses/JBIG-GPL-2.0.txt')

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def need(value,why):
    if not value:raise RuntimeError(why)
def put(p,b):
    p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with p.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
def save(p,v):put(p,(json.dumps(v,indent=2,sort_keys=True)+'\n').encode())

def main():
    need(platform.system()=='Darwin','Local Darwin build/test recipe only; no Pi authority')
    os.umask(0o077);resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    w=ROOT/'analysis/reimplementation/print-usb/fake-admission'/datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S-%f')
    w.mkdir(mode=0o700,parents=True);print(str(w),flush=True)
    pins={name:digest(ROOT/name) for name in (*SOURCES,*EXISTING)}
    for name,pin in SOURCE_PINS.items():need(digest(ROOT/'driver_reimplementation/native'/name)==pin,'Old native source changed')
    for name in pins:put(w/'sources'/name,(ROOT/name).read_bytes())
    for name in SOURCES:
        if name.endswith('.py'):ast.parse((ROOT/name).read_text(),feature_version=(3,11))
    env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C','PYTHONDONTWRITEBYTECODE':'1',
         'ASAN_OPTIONS':'halt_on_error=1:symbolize=0','UBSAN_OPTIONS':'halt_on_error=1:symbolize=0'}
    commands=[];audited={};programs={}
    def run(args,label,*,environment=env,expected=0):
        args=list(map(str,args))
        need(args[0] in (sys.executable,'/usr/bin/clang','/usr/bin/nm','/usr/bin/otool') or args[0] in audited,'Unreviewed program')
        if args[0] in audited:need(digest(Path(args[0]))==audited[args[0]]['sha256'],'Audited binary changed')
        with (w/(label+'.stdout')).open('xb') as out,(w/(label+'.stderr')).open('xb') as err:
            p=subprocess.Popen(args,cwd=ROOT,env=environment,stdin=subprocess.DEVNULL,stdout=out,stderr=err,close_fds=True)
            rc=p.wait()
        record=dict(command=args,observed_returncode=rc);commands.append(record);save(w/(label+'.process.json'),record)
        need(rc==expected if expected is not None else rc!=0,'Preserved qualification failure: '+label)
        return (w/(label+'.stdout')).read_bytes(),(w/(label+'.stderr')).read_bytes()
    run(['/usr/bin/clang','--version'],'compiler')
    native=ROOT/'driver_reimplementation/native'
    base=['/usr/bin/clang','-std=c11','-D_POSIX_C_SOURCE=200809L','-Wall','-Wextra','-Werror',
          '-I'+str(native),'-I'+str(ROOT/'tools'),'-I'+str(ROOT/'analysis/reference-source/libusb-1.0.26/libusb')]
    src=[native/'print_usb_linux.c',native/'print_usb_journal.c',ROOT/'tools/print_usb_fake.c',native/'print_fake_admission_main.c']
    def audit(binary,label,sanitized,*,control=False):
        symbols=run(['/usr/bin/nm','-g',binary],label+'-symbols')[0].decode()
        undefined=run(['/usr/bin/nm','-u',binary],label+'-undefined')[0].decode()
        dynamic=run(['/usr/bin/otool','-L',binary],label+'-dynamic')[0].decode()
        libs=set(re.findall(r'^\s+(\S+) \(compatibility version',dynamic,re.M))
        expected={'/usr/lib/libSystem.B.dylib'}
        if sanitized:expected.add('@rpath/libclang_rt.asan_osx_dynamic.dylib')
        need(libs==expected,'Unexpected dependency')
        need(not re.search(r'_libusb_\w+|_(?:dlopen|dlsym|ioctl|system|execve|posix_spawn)\b',undefined),'Unexpected import')
        if not control:
            need(set(re.findall(r'^\S+\s+T\s+_(libusb_\w+)$',symbols,re.M))==ALLOWED,'Not exact strong fake symbols')
            need(re.search(r'^\S+\s+T\s+_pu_existing_fake_transaction_main$',symbols,re.M),'Missing included old main')
        if sanitized:
            need('__asan_init' in undefined and '__ubsan_handle_' in undefined,'Sanitizer references missing')
        binary.chmod(0o500)
        audited[str(binary)]=dict(sha256=digest(binary),libraries=sorted(libs),sanitized=sanitized,role='memory-control' if control else 'fake-only-admission')
    for name,san in (('normal',False),('sanitized',True)):
        binary=w/('fake-admission-'+name)
        flags=['-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer','-fno-sanitize-recover=all'] if san else ['-O2']
        run(base+['-DPU_OFFLINE_TEST']+flags+src+['-o',binary],'compile-'+name)
        audit(binary,name,san);programs[name]=binary
    for label,defs,needle in (
        ('nonfake-compile-refusal',[],'Admission rehearsal must link only reviewed fake symbols'),
        ('fault-macro-compile-refusal',['-DPU_OFFLINE_TEST','-DPUJ_TEST_IO'],'This rehearsal uses the normal fake transaction')):
        _,err=run(base+defs+['-fsyntax-only',native/'print_fake_admission_main.c'],label,expected=None)
        need(needle.encode() in err,'Expected compile guard diagnostic absent')
    control=w/'sanitizer-control.c'
    put(control,b'#include <stdlib.h>\n#include <limits.h>\nint main(int argc,char **argv) { (void)argv; if(argc==2) { volatile int x=INT_MAX; return x+1; } volatile unsigned i=1; int *p=malloc(sizeof(*p)); p[i]=7; free(p); return 0; }\n')
    binary=w/'sanitizer-control'
    run(['/usr/bin/clang','-O0','-g','-fsanitize=address,undefined','-fno-sanitize-recover=all',control,'-o',binary],'compile-sanitizer-control')
    audit(binary,'sanitizer-control',True,control=True)
    _,err=run([binary,'integer'],'ubsan-positive-control',expected=None);need(b'signed integer overflow' in err,'UBSan control not detected')
    _,err=run([binary],'asan-positive-control',expected=None);need(b'AddressSanitizer' in err and b'heap-buffer-overflow' in err,'ASan control not detected')
    results={}
    def tests(label,names,environment,options=()):
        code='import resource,unittest,json,sys; resource.setrlimit(resource.RLIMIT_CORE,(0,0)); sys.path.insert(0,'+repr(str(ROOT))+'); s=unittest.defaultTestLoader.loadTestsFromNames('+repr(names)+'); r=unittest.TextTestRunner(verbosity=2).run(s); print(json.dumps(dict(tests=r.testsRun,failures=len(r.failures),errors=len(r.errors),skips=len(r.skipped)))); sys.exit(not r.wasSuccessful() or bool(r.skipped))'
        out,_=run([sys.executable,*options,'-I','-S','-B','-c',code],label,environment=environment)
        results[label]=json.loads(out)
    for label,binary in programs.items():
        cases=w/('cases-'+label);cases.mkdir(mode=0o700)
        tenv=dict(env,M1136_ADMISSION_FAKE_BIN=str(binary),M1136_ADMISSION_FAKE_SHA256=digest(binary),M1136_ADMISSION_CASE_ROOT=str(cases))
        tests('tests-'+label,['tools.test_print_fake_admission'],tenv)
    tests('optimized-channel-models',['tools.test_print_fake_admission.ChannelTests'],env,('-O',))
    old=ROOT/'analysis/reimplementation/print-usb/native-journal/20261114-011735-748736'
    regression=dict(env)
    for role,leaf,pin in (('CLI','cli','3c520a98736ca91bdf8e92b33d29686970f5819a380ebd2d6cc4e7ee4d7ce1df'),
                          ('FAULTS','faults','a4d2e08c7996e2a424c232195a35676efed6026cf1bbea21affebce054d1c8c2')):
        need(digest(old/leaf)==pin,'Old audited Mac fake changed')
        regression['M1136_PARENT_'+role+'_BIN']=str(old/leaf);regression['M1136_PARENT_'+role+'_SHA256']=pin
    tests('adjacent-regressions',['tools.test_print_linux_parent','test_print_parent_rehearsal','tools.test_print_native_receipts'],regression)
    for name,pin in pins.items():need(digest(ROOT/name)==pin,'Source changed during qualification')
    for name,facts in audited.items():need(digest(Path(name))==facts['sha256'],'Audited output changed')
    report=dict(scope='local fake admission rendezvous qualification only',tests=results,source_pins=pins,audited_programs=audited,
                commands=commands,pi_contacted=False,ARM_executed=False,production_backend_executed=False,
                existing_production_guards_unchanged=True,genuine_admission_or_maintenance_implemented=False,
                full_repository_suite_run=False,source_python311_AST_only=True)
    save(w/'validation.json',report);print(json.dumps({'work':str(w),'tests':results},indent=2))

if __name__=='__main__':main()
