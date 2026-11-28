#!/usr/bin/env python3
"""Mac-only native file-journal + fake USB validation. Never contacts the Pi."""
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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
BASE = 'analysis/reimplementation/print-usb/native-audit/20261113-204103-336848/validation.json'
BASE_SHA = '68b3d911801fa98448eaeda883ce28e9a1e7a2a99ba665d39597e641fa8dc4eb'
PREP = 'analysis/reimplementation/print-usb/native-journal/20261114-004712-575161'
CHANGED = ('tools/build_print_usb.sh',)
NEW = ('driver_reimplementation/native/print_usb_journal.h', 'driver_reimplementation/native/print_usb_journal.c',
       'driver_reimplementation/native/print_usb_transaction_main.c', 'driver_reimplementation/print_native_plan.py',
       'tools/print_journal_faults.c', 'test_print_usb_journal.c', 'test_print_native_journal.py',
       'tools/validate_print_native_journal.py')
FIXTURE = 'analysis/reimplementation/print-input/runs/20261109-170518-288152/full-synthetic'
JOB_SHA = '30fa9475c3911332069d6b6c20bfc509ee0523aead2da8b6ead5347131561b47'
MANIFEST_SHA = '2a715d9f3e850947e612180409abda7eed8ab1fe0a9a9e99ef2707f63f353c66'


def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path,data):
    path.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
    with path.open('xb') as stream: stream.write(data)


def limits():
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))


def main():
    os.umask(0o077)
    assert platform.system()=='Darwin', 'Local Mach-O fake validation only'
    assert digest(ROOT/BASE)==BASE_SHA
    prior=json.loads((ROOT/BASE).read_text())
    old={**prior['protected_hashes'],**prior['source_hashes'],BASE:BASE_SHA}
    for name,value in prior['artifact_hashes'].items(): old[prior['run_directory']+'/'+name]=value
    before=json.loads((ROOT/PREP/'before.json').read_text());assert set(before)==set(CHANGED)
    protected={name:value for name,value in old.items() if name not in CHANGED}
    for name in CHANGED:
        assert old[name]==before[name]
        protected[PREP+'/before/'+name]=before[name]
    for name,value in protected.items(): assert digest(ROOT/name)==value,name
    sources={name:digest(ROOT/name) for name in CHANGED+NEW}
    assert all(str(p.relative_to(ROOT)) in protected or str(p.relative_to(ROOT)) in sources for p in ROOT.glob('test_*.py'))
    work=ROOT/'analysis/reimplementation/print-usb/native-journal'/datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    work.mkdir(parents=True,mode=0o700)
    for name in sources:
        if name.endswith('.py'): ast.parse((ROOT/name).read_text(),feature_version=(3,11))
        save(work/'source-snapshot'/name,(ROOT/name).read_bytes())
    from inspect_print_usb import inspect,ALLOWED
    save(work/'static-api-evidence.json',(json.dumps(inspect(),indent=2)+'\n').encode())
    env={k:v for k,v in os.environ.items() if not k.startswith(('M1136_','DYLD_','LD_')) and k not in ('PYTHONHOME','PYTHONPATH')}
    env.update(PYTHONDONTWRITEBYTECODE='1',ASAN_OPTIONS='halt_on_error=1:symbolize=0',UBSAN_OPTIONS='halt_on_error=1:symbolize=0')
    audited=dict(prior['audited_binaries'])
    for name,entry in audited.items(): assert digest(Path(name))==entry['sha256']
    commands=[]
    def run(args,label,*,cwd=ROOT,environment=env,pass_fds=(),ok=True):
        args=list(map(str,args))
        assert args[0] in (sys.executable,'/usr/bin/clang','/usr/bin/nm','/usr/bin/otool','/bin/sh') or args[0] in audited
        if args[0] in audited: assert digest(Path(args[0]))==audited[args[0]]['sha256']
        entry=dict(command=args,cwd=str(cwd),passed_fds=list(pass_fds),state='starting')
        save(work/(label+'.invocation.json'),(json.dumps(entry,indent=2)+'\n').encode())
        result=subprocess.run(args,cwd=cwd,env=environment,pass_fds=pass_fds,capture_output=True,preexec_fn=limits,timeout=240)
        entry.update(state='returned',exit=result.returncode);commands.append(entry)
        save(work/(label+'.stdout'),result.stdout);save(work/(label+'.stderr'),result.stderr)
        save(work/(label+'.result.json'),(json.dumps(entry,indent=2)+'\n').encode())
        if ok: assert result.returncode==0,('Preserved failure; no automatic retry',work,label)
        return result
    compiler=run(['/usr/bin/clang','--version'],'compiler').stdout.decode()
    native=ROOT/'driver_reimplementation/native'
    base=['/usr/bin/clang','-std=c11','-D_POSIX_C_SOURCE=200809L','-Wall','-Wextra','-Werror',
          '-I'+str(native),'-I'+str(ROOT/'tools'),'-I'+str(ROOT/'analysis/reference-source/libusb-1.0.26/libusb')]
    common=[native/'print_usb_linux.c',native/'print_usb_journal.c',ROOT/'tools/print_usb_fake.c']
    programs={}
    for name,unit,faults,sanitized,offline in (
        ('cli',False,False,False,True),('faults',False,True,False,True),('guard',False,False,False,False),
        ('unit',True,False,False,True),('cli-sanitized',False,False,True,True),
        ('faults-sanitized',False,True,True,True),('unit-sanitized',True,False,True,True)):
        definitions=['-DPU_OFFLINE_TEST'] if offline else []
        extra=[]
        if faults: definitions+=['-DPUJ_TEST_IO'];extra=[ROOT/'tools/print_journal_faults.c']
        flags=['-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer'] if sanitized else ['-O2']
        source=ROOT/'test_print_usb_journal.c' if unit else native/'print_usb_transaction_main.c'
        binary=work/name
        run(base+definitions+flags+common+extra+[source,'-o',binary],'compile-'+name)
        symbols=run(['/usr/bin/nm','-g',binary],name+'-symbols').stdout.decode()
        undefined=run(['/usr/bin/nm','-u',binary],name+'-undefined').stdout.decode()
        dynamic=run(['/usr/bin/otool','-L',binary],name+'-dependencies').stdout.decode()
        assert set(re.findall(r'^\S+\s+T\s+_(libusb_\w+)$',symbols,re.M))==ALLOWED
        assert re.search(r'^\S+\s+T\s+_pu_test_clock$',symbols,re.M)
        assert not re.search(r'_libusb_\w+|_(?:dlopen|dlsym|ioctl|system|execve|posix_spawn)\b',undefined)
        assert ('_puj_test_write' in symbols)==faults
        libs=re.findall(r'^\s+(\S+) \(compatibility version',dynamic,re.M)
        expected={'/usr/lib/libSystem.B.dylib'}
        if sanitized: expected.add('@rpath/libclang_rt.asan_osx_dynamic.dylib')
        assert set(libs)==expected,libs
        audited[str(binary)]=dict(sha256=digest(binary),strong_fake_libusb=20,libraries=libs,sanitizer=sanitized,test_io=faults)
        programs[name]=binary
    run(['/bin/sh','-n',ROOT/'tools/build_print_usb.sh'],'build-script-syntax')
    rejected=run([sys.executable,'-B',ROOT/'tools/prepare_print_pi_bundle.py',work/'old-package-must-not-create'],'old-package-rejected',ok=False)
    assert rejected.returncode and b'Previously validated source changed' in rejected.stderr
    assert not (work/'old-package-must-not-create').exists()
    from driver_reimplementation.print_native_plan import make_plan,NativeTarget,inspect_native_journal
    from driver_reimplementation.print_transaction import VerifiedJob
    job=VerifiedJob((ROOT/FIXTURE/'manifest.json').read_bytes(),(ROOT/FIXTURE/'offline-only.job').read_bytes(),MANIFEST_SHA,JOB_SHA,56455)
    target=NativeTarget(1,7,(1,2),'TEST-M1136',100,1000)
    def prepare(label,registry=None):
        directory=work/label;directory.mkdir(mode=0o700)
        if registry is None:
            registry=directory/'registry';registry.mkdir(mode=0o700)
        rfd=os.open(registry,os.O_RDONLY|os.O_DIRECTORY)
        bundle=directory/'bundle';bundle.mkdir(mode=0o700)
        plan=make_plan(job,rfd,approval=hashlib.sha256(('OFFLINE-'+label).encode()).digest(),target=target,offline_test=True)
        for name,data in (('plan.bin',plan),('manifest.json',job.manifest),('offline-only.job',job.data)): save(bundle/name,data)
        bfd=os.open(bundle,os.O_RDONLY|os.O_DIRECTORY)
        return registry,bundle,plan,rfd,bfd
    units={}
    for mode in ('unit','unit-sanitized'):
        registry,bundle,plan,rfd,bfd=prepare(mode+'-fixture')
        try: result=json.loads(run([programs[mode],registry,bundle/'plan.bin'],'run-'+mode).stdout)
        finally: os.close(rfd);os.close(bfd)
        assert result==dict(journal_api_cases=309,truncated_capsule_sizes=280,fake_native_calls=0)
        units[mode]=result
    examples={}
    for label,fault in (('complete',{}),('lost-bulk-return',{'FSYNC_AT':55}),('lost-final-checkpoint',{'FSYNC_AT':79}),
                        ('startup-sync-failure',{'FSYNC_AT':1}),('partial-header',{'WRITE_AT':1,'WRITE_STYLE':'partial-error'}),
                        ('uncertain-log-close',{'CLOSE_AT':1})):
        registry,bundle,plan,rfd,bfd=prepare('example-'+label)
        testenv=dict(env);testenv.update({'M1136_TEST_'+k:str(v) for k,v in fault.items()})
        args=[programs['faults-sanitized'],'--execute','--service-window-confirmed','--usb-lifecycle-ack',rfd,bfd,hashlib.sha256(plan).hexdigest()]
        try:
            p=run(args,'example-'+label,environment=testenv,pass_fds=(rfd,bfd),ok=not fault)
            facts=json.loads(p.stdout)
            assert p.returncode==(3 if fault else 0) and facts['fake_live_resources']==0
            journal=registry/(plan[168:200].hex()+'.pjt');raw=journal.read_bytes()
            parsed=inspect_native_journal(raw)
            assert not parsed['safe_to_retry'] and not parsed['device_print_verified']
            replay=run(args,'duplicate-'+label,environment=env,pass_fds=(rfd,bfd),ok=False)
            refused=json.loads(replay.stdout)
            assert replay.returncode==3 and not refused['transport_called'] and refused['fake_init_calls']==0
            assert journal.read_bytes()==raw
            examples[label]=dict(facts=facts,readback=parsed,duplicate=refused,plan_sha256=hashlib.sha256(plan).hexdigest())
        finally: os.close(rfd);os.close(bfd)
    save(work/'synthetic-examples.json',(json.dumps(examples,indent=2)+'\n').encode())
    # Positive sanitizer controls remain pinned historical non-driver programs.
    controls={}
    for name,entry in prior['sanitizer_controls'].items():
        binary=ROOT/entry['path']
        result=run([binary],'positive-control-'+name,ok=False)
        assert result.returncode and entry['diagnostic'].encode() in result.stderr
        controls[name]=dict(path=entry['path'],exit=result.returncode,diagnostic=entry['diagnostic'])
    def stage(name): return ROOT/json.loads((ROOT/'analysis/reimplementation'/name/'validation.json').read_text())['run_directory']
    adaptive,old_native=stage('print-atmove'),stage('usbmon-offline')
    pyenv=dict(env)
    for key,name in (('M1136_NATIVE_MEMORY_LIB','libmemory-normal.dylib'),('M1136_USB_SIM_LIB','libsim-normal.dylib')):
        p=old_native/name;assert digest(p)==protected[str(p.relative_to(ROOT))];pyenv[key]=str(p)
    previous=ROOT/prior['run_directory']
    paths={'M1136_MAPPED_TEST':stage('mapped-owner')/'mapped-normal','M1136_JBIG_REFERENCE':adaptive/'repaired-core-reference',
           'M1136_PRINT_JOB_REFERENCE':adaptive/'at-reference-normal','M1136_RENDER_REFERENCE':stage('print-render')/'render-reference-normal',
           'M1136_AT_REFERENCE':adaptive/'at-reference-normal','M1136_PRINT_USB_TEST':previous/'legacy-checked-normal',
           'M1136_PRINT_USB_CLI':previous/'cli','M1136_PRINT_USB_GUARD':previous/'platform-guard',
           'M1136_PRINT_AUDIT':previous/'audit-normal','M1136_PRINT_AUDIT_REQUIRED':previous/'required'}
    for key,p in paths.items():
        value=digest(p)
        if str(p) not in audited: assert value==protected[str(p.relative_to(ROOT))]
        pyenv[key+'_BIN'],pyenv[key+'_SHA256']=str(p),value
    def new_env(sanitized):
        result=dict(pyenv)
        for key,name in (('CLI','cli'),('FAULTS','faults'),('GUARD','guard'),('UNIT','unit')):
            p=programs[name+('-sanitized' if sanitized and name!='guard' else '')]
            result['M1136_PRINT_JOURNAL_'+key+'_BIN']=str(p)
            result['M1136_PRINT_JOURNAL_'+key+'_SHA256']=digest(p)
        return result
    runner=('import os;os.umask(0o022);import unittest,json,sys; s=unittest.defaultTestLoader.%s; '
            'r=unittest.TextTestRunner(verbosity=2).run(s); '
            'print(json.dumps(dict(tests=r.testsRun,failures=len(r.failures),errors=len(r.errors),skips=len(r.skipped)))); '
            'sys.exit(not r.wasSuccessful() or bool(r.skipped))')
    # First run only new tests: preserve any focused failure before full suite.
    focused=json.loads(run([sys.executable,'-B','-c',runner%'loadTestsFromName("test_print_native_journal")'],
                           'focused-normal',environment=new_env(False)).stdout)
    assert focused==dict(tests=29,failures=0,errors=0,skips=0),focused
    full=json.loads(run([sys.executable,'-B','-c',runner%'discover(".",pattern="test_*.py")'],
                        'python-all',environment=new_env(False)).stdout)
    assert full==dict(tests=1113,failures=0,errors=0,skips=0),full
    from driver_reimplementation.print_export import RUNTIME
    isolated=work/'isolated-package'
    for name in ['driver_reimplementation/'+p for p in RUNTIME]+[
        'driver_reimplementation/print_transaction.py','driver_reimplementation/print_native_plan.py','test_print_native_journal.py']:
        save(isolated/name,(ROOT/name).read_bytes())
    code=f'import sys;sys.path.insert(0,{str(isolated)!r});'+runner%'loadTestsFromName("test_print_native_journal")'
    iso=json.loads(run([sys.executable,'-I','-B','-c',code],'isolated-sanitized',cwd=isolated,environment=new_env(True)).stdout)
    assert iso==dict(tests=29,failures=0,errors=0,skips=0),iso
    for name,value in {**protected,**sources}.items(): assert digest(ROOT/name)==value,name
    result=dict(created=datetime.datetime.now().astimezone().isoformat(),run_directory=str(work.relative_to(ROOT)),
                scope='native persistent sink/canonical capsule + gated dedicated CLI, local fake only',
                focused_tests=focused,python_tests=full,isolated_sanitized_tests=iso,journal_unit_results=units,
                compiler=compiler,commands=commands,audited_binaries=audited,sanitizer_controls=controls,
                source_hashes=sources,protected_hashes=protected,changed_from=before,
                production_policy_enabled=False,production_usb_executed=False,current_native_pi_built=False,
                pi_contacted=False,service_changes=False,private_documents_read=False,paper_output_verified=False,
                sanitizer_scope='All new C CLI/provider/decoder/fake/fault/unit objects instrumented in sanitized builds; not real libusb/kernel/Python',
                artifact_hashes={str(p.relative_to(work)):digest(p) for p in sorted(work.rglob('*')) if p.is_file()})
    save(work/'validation.json',(json.dumps(result,indent=2)+'\n').encode())
    print(json.dumps({k:result[k] for k in ('run_directory','python_tests','focused_tests','isolated_sanitized_tests',
                                         'journal_unit_results','production_policy_enabled','pi_contacted')},indent=2))


if __name__=='__main__': main()
