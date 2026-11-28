#!/usr/bin/env python3
"""Local v2 package review: new Mac FAKE builds, no Pi/production execution."""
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
sys.path.insert(0,str(ROOT/'tools'))
import print_pi_v2_build_check as runner
import prepare_print_pi_v2_bundle as builder

BASE='analysis/reimplementation/print-usb/parent-rehearsal/20261114-025433-299540'
BASE_SHA='53fee8c6a3ec0f9553857668045b694bcf71c399ee042c6109b0a338f3f9e6a9'
ASSESSMENT_SHA='77fa08a955723f95c7e6819fa462b7685994261edcf2713204f6311848f906d2'
PREP='analysis/reimplementation/print-usb/pi-v2-prep/20261114-032000-117442'
SOURCES=('tools/print_pi_v2_build_check.py','tools/prepare_print_pi_v2_bundle.py',
         'tools/test_print_pi_v2_bundle.py','tools/PRINT-PI-V2-BUILD-ONLY.md','tools/validate_print_pi_v2_bundle.py')


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def save(path,data):
    path.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
    with path.open('xb') as stream:stream.write(data)

def limits():
    os.umask(0o077);resource.setrlimit(resource.RLIMIT_CORE,(0,0))


def main():
    limits();assert platform.system()=='Darwin','Mac fake-only package validation'
    assert digest(ROOT/BASE/'validation.json')==BASE_SHA
    assert digest(ROOT/BASE/'assessment.json')==ASSESSMENT_SHA
    base=json.loads((ROOT/BASE/'validation.json').read_text());assessment=json.loads((ROOT/BASE/'assessment.json').read_text())
    protected={**base['protected_hashes'],**base['source_hashes'],BASE+'/assessment.json':ASSESSMENT_SHA}
    protected.update({BASE+'/'+name:sha for name,sha in assessment['latest_artifact_hashes'].items()})
    protected.update(assessment['outer_logs'])
    for path in (ROOT/PREP).rglob('*'):
        if path.is_file():protected[str(path.relative_to(ROOT))]=digest(path)
    for name,value in protected.items():assert digest(ROOT/name)==value,name
    sources={name:digest(ROOT/name) for name in SOURCES}
    work=ROOT/'analysis/reimplementation/print-usb/pi-v2-prep'/datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    work.mkdir(parents=True,mode=0o700)
    for name in SOURCES:
        if name.endswith('.py'):ast.parse((ROOT/name).read_text(),feature_version=(3,11))
        save(work/'source-snapshot'/name,(ROOT/name).read_bytes())
    environment={k:v for k,v in os.environ.items() if not k.startswith(('M1136_','LD_','DYLD_','PYTHON'))}
    environment.update(PYTHONDONTWRITEBYTECODE='1',PATH='/usr/bin:/bin',LANG='C',LC_ALL='C',TMPDIR=str(work))
    commands=[];audited={}
    def run(command,label,expected_rc=0,pass_fds=(),faults=None,cwd=ROOT):
        command=list(map(str,command))
        assert command[0] in (sys.executable,'/usr/bin/clang','/usr/bin/nm','/usr/bin/otool','/bin/sh') or command[0] in audited
        if command[0] in audited:assert digest(Path(command[0]))==audited[command[0]]
        entry={'command':command,'label':label,'cwd':str(cwd),'pass_fds':list(pass_fds),'state':'starting'}
        save(work/(label+'.invocation.json'),(json.dumps(entry,indent=2)+'\n').encode())
        env=dict(environment)
        if faults:
            assert command[0]==str(work/'fake-build/fault-cli')
            env.update({'M1136_TEST_'+k:v for k,v in faults.items()})
        result=subprocess.run(command,cwd=cwd,env=env,pass_fds=pass_fds,capture_output=True,preexec_fn=limits,timeout=360)
        entry.update(state='returned',exit=result.returncode);commands.append(entry)
        for suffix,data in (('stdout',result.stdout),('stderr',result.stderr),('result.json',(json.dumps(entry,indent=2)+'\n').encode())):
            save(work/(label+'.'+suffix),data)
        assert result.returncode==expected_rc,('Preserved failure; no automatic retry',work,label,result.returncode)
        return result
    test_code=('import sys,unittest,json;sys.path.insert(0,"tools");'
               's=unittest.defaultTestLoader.loadTestsFromName("test_print_pi_v2_bundle");'
               'r=unittest.TextTestRunner(verbosity=2).run(s);'
               'print(json.dumps(dict(tests=r.testsRun,failures=len(r.failures),errors=len(r.errors),skips=len(r.skipped))));'
               'sys.exit(not r.wasSuccessful() or bool(r.skipped))')
    unit=json.loads(run([sys.executable,'-B','-c',test_code],'package-tests').stdout)
    assert unit==dict(tests=39,failures=0,errors=0,skips=0),unit
    package=builder.prepare(work/'package');bundle=Path(package['bundle']);manifest=package['manifest_sha256']
    bundled_tool=bundle/'tools/print_pi_v2_build_check.py'
    preview=json.loads(run([sys.executable,'-I','-B',bundled_tool,bundle,'--manifest-sha256',manifest],'bundle-verify-only').stdout)
    assert preview==dict(mode='verify-only',files_verified=17,subprocesses_started=False,device_access=False)
    refused=run([sys.executable,'-I','-B',bundled_tool,bundle,'--manifest-sha256',manifest,'--execute',
                 '--output',work/'mac-execute-must-not-create'],'mac-execute-refused',expected_rc=1)
    assert b'Execution limited to separately approved Linux ARMv6/32-bit' in refused.stderr
    assert not (work/'mac-execute-must-not-create').exists()
    # New native objects are compiled only from the verified archive's source
    # copy, with fake symbols. The production recipe is NOT run on this Mac.
    compiled=work/'fake-build';compiled.mkdir(mode=0o700)
    header=ROOT/'analysis/reference-source/libusb-1.0.26/libusb/libusb.h'
    assert digest(header)==runner.HEADER_SHA
    compiler=run(['/usr/bin/clang','--version'],'compiler').stdout.decode()
    programs={}
    for name,command in runner.build_commands(bundle,compiled,header,compiler='/usr/bin/clang',arm=False).items():
        run(command,'compile-'+name);binary=compiled/name;before=digest(binary)
        defined=run(['/usr/bin/nm','-g',binary],name+'-defined').stdout.decode()
        undefined=run(['/usr/bin/nm','-u',binary],name+'-undefined').stdout.decode()
        dynamic=run(['/usr/bin/otool','-L',binary],name+'-dependencies').stdout.decode()
        runner.audit_symbols(defined,undefined,mac=True)
        assert set(re.findall(r'^\s+(\S+) \(compatibility version',dynamic,re.M))=={'/usr/lib/libSystem.B.dylib'}
        assert ('_puj_test_write' in defined)==(name=='fault-cli')
        assert digest(binary)==before
        audited[str(binary)]=before;programs[name]=binary
    fixture_output=work/'fake-fixtures';fixture_output.mkdir(mode=0o700)
    smoke=runner.smoke_tests(bundle,fixture_output,programs,run)
    save(work/'fake-tests.json',(json.dumps(smoke,indent=2)+'\n').encode())
    # Crosscheck our standalone, dependency-free test capsule/reader against the
    # already validated project decoder/normal-path verifier (not sent to Pi).
    sys.path.insert(0,str(ROOT))
    from driver_reimplementation.print_native_plan import parse_plan,inspect_native_journal
    from driver_reimplementation.print_parent_receipts import verify_fake_success
    crosschecks={}
    for name,entry in smoke['examples'].items():
        directory=fixture_output/('example-'+name);plan=(directory/'bundle/plan.bin').read_bytes();decoded=parse_plan(plan)
        assert decoded['offline_test'] and decoded['job_bytes']==56455
        raw=(directory/'registry'/(decoded['approval']+'.pjt')).read_bytes()
        prior=inspect_native_journal(raw)
        assert len(prior['records'])==entry['journal']['records']
        assert prior['structurally_complete']==entry['journal']['function_returned']
        if name=='complete':
            verify_fake_success(plan,raw,(work/('example-'+name+'.stdout')).read_bytes(),
                                (work/('example-'+name+'.stderr')).read_bytes(),0,fault_build=True)
        crosschecks[name]={'project_parser_matches':True,'safe_to_retry':False}
    run(['/bin/sh','-n',bundle/'tools/build_print_usb.sh'],'production-script-syntax-only')
    # Existing validator remains immutable and creates its own NEW evidence
    # directory. It uses its own prior fake pins, not these newly compiled ones.
    full=json.loads(run([sys.executable,'-B',ROOT/'tools/validate_print_parent_rehearsal.py'],'full-regression').stdout)
    assert full['python_tests']==dict(tests=1147,failures=0,errors=0,skips=0)
    assert full['isolated_sanitized_tests']==dict(tests=34,failures=0,errors=0,skips=0)
    runner.verify_bundle(bundle,manifest)
    for name,value in {**protected,**sources}.items():assert digest(ROOT/name)==value,name
    result=dict(run_directory=str(work.relative_to(ROOT)),scope='local v2 package preparation and Mac fake builds only',
                package_tests=unit,package=package,new_mac_fake_tests=smoke,project_crosschecks=crosschecks,
                full_regression=full,full_regression_validation_sha256=digest(ROOT/full['run_directory']/'validation.json'),
                compiler=compiler,commands=commands,audited_fake_binaries=audited,source_hashes=sources,protected_hashes=protected,
                new_native_source_changes=False,new_mac_fake_builds=5,new_sanitizer_builds=False,
                pi_contacted=False,uploaded=False,new_pi_build_completed=False,production_compiled_here=False,
                production_executed=False,services_modified=False,user_documents_read=False,
                artifact_hashes={str(p.relative_to(work)):digest(p) for p in sorted(work.rglob('*')) if p.is_file()})
    save(work/'validation.json',(json.dumps(result,indent=2)+'\n').encode())
    print(json.dumps({k:result[k] for k in ('run_directory','package_tests','package','full_regression','pi_contacted',
                                         'new_pi_build_completed','production_executed')},indent=2))


if __name__=='__main__':main()
