#!/usr/bin/env python3
"""Local-only parent rehearsal validation; reuse pinned audited fake builds.

No native compilation, real libusb execution, Pi, service or document access.
Preserves a new directory per run and aborts on a failed command (no rerun).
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

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
BASE='analysis/reimplementation/print-usb/native-journal/20261114-011735-748736/validation.json'
BASE_SHA='7ff1873acc1fd26394b4413edb1535efe5d79aefe0e4f3bc8c572affc97a4a8b'
PREP='analysis/reimplementation/print-usb/parent-rehearsal/20261114-022629-973842'
NEW=('driver_reimplementation/print_parent_rehearsal.py','driver_reimplementation/print_parent_receipts.py',
     'tools/print_parent_rehearsal.py','test_print_parent_rehearsal.py','tools/validate_print_parent_rehearsal.py')


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def save(path,data):
    path.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
    with path.open('xb') as stream:stream.write(data)

def limits():
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))

def main():
    limits()
    assert platform.system()=='Darwin'
    assert digest(ROOT/BASE)==BASE_SHA
    prior=json.loads((ROOT/BASE).read_text())
    protected={**prior['protected_hashes'],**prior['source_hashes'],BASE:BASE_SHA}
    protected.update({prior['run_directory']+'/'+name:value for name,value in prior['artifact_hashes'].items()})
    for path in (ROOT/PREP).rglob('*'):
        if path.is_file():protected[str(path.relative_to(ROOT))]=digest(path)
    for name,value in protected.items():assert digest(ROOT/name)==value,name
    sources={name:digest(ROOT/name) for name in NEW}
    assert all(str(p.relative_to(ROOT)) in protected or str(p.relative_to(ROOT)) in sources for p in ROOT.glob('test_*.py'))
    work=ROOT/'analysis/reimplementation/print-usb/parent-rehearsal'/datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    work.mkdir(parents=True,mode=0o700)
    for name in NEW:
        ast.parse((ROOT/name).read_text(),feature_version=(3,11))
        save(work/'source-snapshot'/name,(ROOT/name).read_bytes())
    env={k:v for k,v in os.environ.items() if not k.startswith(('M1136_','DYLD_','LD_','PYTHON'))}
    env.update(PYTHONDONTWRITEBYTECODE='1',ASAN_OPTIONS='halt_on_error=1:symbolize=0',UBSAN_OPTIONS='halt_on_error=1:symbolize=0')
    audited=dict(prior['audited_binaries']);commands=[]
    for name,entry in audited.items():assert digest(Path(name))==entry['sha256']
    def run(args,label,*,environment=env,cwd=ROOT,ok=True):
        args=list(map(str,args))
        assert args[0] in (sys.executable,'/usr/bin/nm','/usr/bin/otool') or args[0] in audited
        if args[0] in audited:assert digest(Path(args[0]))==audited[args[0]]['sha256']
        entry=dict(command=args,cwd=str(cwd),state='starting')
        save(work/(label+'.invocation.json'),(json.dumps(entry,indent=2)+'\n').encode())
        result=subprocess.run(args,cwd=cwd,env=environment,capture_output=True,preexec_fn=limits,timeout=300)
        entry.update(state='returned',exit=result.returncode);commands.append(entry)
        save(work/(label+'.stdout'),result.stdout);save(work/(label+'.stderr'),result.stderr)
        save(work/(label+'.result.json'),(json.dumps(entry,indent=2)+'\n').encode())
        if ok:assert result.returncode==0,('Preserved failure; no automatic rerun',work,label)
        return result
    from inspect_print_usb import ALLOWED
    from driver_reimplementation.print_parent_rehearsal import AUDITED_FAKE_BUILDS
    programs={}
    for name in ('cli','faults','cli-sanitized','faults-sanitized'):
        path=ROOT/prior['run_directory']/name
        assert digest(path) in AUDITED_FAKE_BUILDS
        symbols=run(['/usr/bin/nm','-g',path],name+'-symbols').stdout.decode()
        undefined=run(['/usr/bin/nm','-u',path],name+'-undefined').stdout.decode()
        dynamic=run(['/usr/bin/otool','-L',path],name+'-dependencies').stdout.decode()
        assert set(re.findall(r'^\S+\s+T\s+_(libusb_\w+)$',symbols,re.M))==ALLOWED
        assert re.search(r'^\S+\s+T\s+_pu_test_clock$',symbols,re.M)
        assert not re.search(r'_libusb_\w+|_(?:dlopen|dlsym|ioctl|system|execve|posix_spawn)\b',undefined)
        libs=set(re.findall(r'^\s+(\S+) \(compatibility version',dynamic,re.M))
        expected={'/usr/lib/libSystem.B.dylib'}
        if 'sanitized' in name:expected.add('@rpath/libclang_rt.asan_osx_dynamic.dylib')
        assert libs==expected
        programs[name]=path
    def stage(name):return ROOT/json.loads((ROOT/'analysis/reimplementation'/name/'validation.json').read_text())['run_directory']
    adaptive,old_native=stage('print-atmove'),stage('usbmon-offline')
    pyenv=dict(env)
    for key,name in (('M1136_NATIVE_MEMORY_LIB','libmemory-normal.dylib'),('M1136_USB_SIM_LIB','libsim-normal.dylib')):
        path=old_native/name;assert digest(path)==protected[str(path.relative_to(ROOT))];pyenv[key]=str(path)
    audit=ROOT/'analysis/reimplementation/print-usb/native-audit/20261113-204103-336848'
    paths={'M1136_MAPPED_TEST':stage('mapped-owner')/'mapped-normal','M1136_JBIG_REFERENCE':adaptive/'repaired-core-reference',
           'M1136_PRINT_JOB_REFERENCE':adaptive/'at-reference-normal','M1136_RENDER_REFERENCE':stage('print-render')/'render-reference-normal',
           'M1136_AT_REFERENCE':adaptive/'at-reference-normal','M1136_PRINT_USB_TEST':audit/'legacy-checked-normal',
           'M1136_PRINT_USB_CLI':audit/'cli','M1136_PRINT_USB_GUARD':audit/'platform-guard',
           'M1136_PRINT_AUDIT':audit/'audit-normal','M1136_PRINT_AUDIT_REQUIRED':audit/'required'}
    for key,name in (('CLI','cli'),('FAULTS','faults'),('GUARD','guard'),('UNIT','unit')):
        paths['M1136_PRINT_JOURNAL_'+key]=ROOT/prior['run_directory']/name
    for key,path in paths.items():
        value=digest(path)
        assert value==(audited[str(path)]['sha256'] if str(path) in audited else protected[str(path.relative_to(ROOT))])
        pyenv[key+'_BIN'],pyenv[key+'_SHA256']=str(path),value
    def parent_env(sanitized):
        value=dict(pyenv)
        for key,name in (('CLI','cli'),('FAULTS','faults')):
            path=programs[name+('-sanitized' if sanitized else '')]
            value['M1136_PARENT_'+key+'_BIN']=str(path);value['M1136_PARENT_'+key+'_SHA256']=digest(path)
        return value
    runner=('import os;os.umask(0o022);import unittest,json,sys;s=unittest.defaultTestLoader.%s;'
            'r=unittest.TextTestRunner(verbosity=2).run(s);'
            'print(json.dumps(dict(tests=r.testsRun,failures=len(r.failures),errors=len(r.errors),skips=len(r.skipped))));'
            'sys.exit(not r.wasSuccessful() or bool(r.skipped))')
    focused=json.loads(run([sys.executable,'-B','-c',runner%'loadTestsFromName("test_print_parent_rehearsal")'],
                           'focused-normal',environment=parent_env(False)).stdout)
    assert focused==dict(tests=34,failures=0,errors=0,skips=0)
    full=json.loads(run([sys.executable,'-B','-c',runner%'discover(".",pattern="test_*.py")'],
                       'python-all',environment=parent_env(False)).stdout)
    assert full==dict(tests=1147,failures=0,errors=0,skips=0)
    from driver_reimplementation.print_export import RUNTIME
    isolated=work/'isolated-package'
    files=['driver_reimplementation/'+name for name in RUNTIME]+[
        'driver_reimplementation/print_transaction.py','driver_reimplementation/print_native_plan.py',*NEW[:-1]]
    for name in files:save(isolated/name,(ROOT/name).read_bytes())
    code=f'import sys;sys.path.insert(0,{str(isolated)!r});'+runner%'loadTestsFromName("test_print_parent_rehearsal")'
    iso=json.loads(run([sys.executable,'-I','-B','-c',code],'isolated-sanitized',cwd=isolated,environment=parent_env(True)).stdout)
    assert iso==dict(tests=34,failures=0,errors=0,skips=0)
    controls={}
    for name,entry in prior['sanitizer_controls'].items():
        binary=ROOT/entry['path'];result=run([binary],'positive-control-'+name,ok=False)
        assert result.returncode and entry['diagnostic'].encode() in result.stderr
        controls[name]=dict(path=entry['path'],exit=result.returncode,diagnostic=entry['diagnostic'])
    rejected=run([sys.executable,'-B',ROOT/'tools/prepare_print_pi_bundle.py',work/'old-package-must-not-create'],
                 'old-package-rejected',ok=False)
    assert rejected.returncode and b'Previously validated source changed' in rejected.stderr
    assert not (work/'old-package-must-not-create').exists()
    for name,value in {**protected,**sources}.items():assert digest(ROOT/name)==value,name
    result=dict(created=datetime.datetime.now().astimezone().isoformat(),run_directory=str(work.relative_to(ROOT)),
                scope='offline parent pre-exec seal/private fake image snapshot/unknown-outcome freeze only',
                focused_tests=focused,python_tests=full,isolated_sanitized_tests=iso,commands=commands,
                source_hashes=sources,protected_hashes=protected,audited_binaries=audited,sanitizer_controls=controls,
                baseline=BASE,baseline_sha256=BASE_SHA,new_native_compilation=False,production_policy_enabled=False,
                production_usb_executed=False,pi_contacted=False,service_changes=False,private_documents_read=False,
                paper_output_verified=False,actual_authorization_implemented=False,running_image_attested=False,
                automatic_gate_release_implemented=False,
                sanitizer_scope='Reused pinned prior ASan+UBSan fake C children; Python controller/runtime/OS not sanitizer-instrumented',
                artifact_hashes={str(p.relative_to(work)):digest(p) for p in sorted(work.rglob('*')) if p.is_file()})
    save(work/'validation.json',(json.dumps(result,indent=2)+'\n').encode())
    print(json.dumps({key:result[key] for key in ('run_directory','python_tests','focused_tests','isolated_sanitized_tests',
                                               'production_policy_enabled','pi_contacted')},indent=2))


if __name__=='__main__':main()
