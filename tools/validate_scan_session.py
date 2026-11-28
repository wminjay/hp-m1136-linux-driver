#!/usr/bin/env python3
"""Offline transaction tests and provenance checks. Does not contact the Pi."""
import ast
import datetime
import hashlib
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'analysis/reimplementation/scan-session'
TESTS=['test_protocol','test_device_protocol','test_usb_http','test_scan_png',
       'test_driver_loader','test_driver_wdf','test_scanner_settings','test_scanner_wire',
       'test_scanner_rows','test_scanner_session']
RUNTIME=['__init__.py','loader.py','scanner_settings.py','scanner_wire.py','scanner_rows.py',
         'scanner_session.py','scanner_session_demo.py']


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(command,log,cwd=ROOT):
    result=subprocess.run(command,cwd=cwd,capture_output=True,text=True,timeout=60)
    (OUT/log).write_text(result.stderr+result.stdout)
    result.check_returncode()
    return result


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    run([sys.executable,str(ROOT/'tools/inspect_scan_session.py')],'static-check.log')
    runner=('import unittest,json,sys; '
            f's=unittest.defaultTestLoader.loadTestsFromNames({TESTS!r}); '
            'r=unittest.TextTestRunner(verbosity=2).run(s); '
            'n=unittest.defaultTestLoader.loadTestsFromName("test_scanner_session").countTestCases(); '
            'print(json.dumps({"tests":r.testsRun,"new_session_tests":n,"failures":len(r.failures),'
            '"errors":len(r.errors),"passed":r.wasSuccessful()})); sys.exit(not r.wasSuccessful())')
    result=run([sys.executable,'-c',runner],'tests-all.log')
    tests=json.loads(result.stdout)
    assert tests['tests']==238+tests['new_session_tests']
    with tempfile.TemporaryDirectory(prefix='m1136-offline-session-') as temp:
        target=Path(temp)/'driver_reimplementation'; target.mkdir()
        for name in RUNTIME:
            shutil.copy2(ROOT/'driver_reimplementation'/name,target/name)
        shutil.copy2(ROOT/'test_scanner_session.py',Path(temp)/'test_scanner_session.py')
        launch=(f'import sys,runpy; sys.path.insert(0,{temp!r}); '
                'runpy.run_module("driver_reimplementation.scanner_session_demo",run_name="__main__")')
        result=run([sys.executable,'-I','-c',launch],'isolated-demo.log',cwd=temp)
        demo=json.loads(result.stdout)
        assert demo['normal']['intents_not_transmitted']==[0,7,2,1]
        assert demo['normal']['ownership']=='none' and demo['normal']['synthetic_rows_validated']==2
        assert demo['cancel']['intents_not_transmitted']==[0,7,2,3,1]
        assert demo['cancel']['ownership']=='none' and not demo['cancel']['image_complete']
        assert demo['uncertain_lock']['ownership']=='possible' and not demo['uncertain_lock']['automatic_retry']
        (OUT/'standalone-demo.json').write_text(json.dumps(demo,indent=2)+'\n')
        launch=(f'import sys,unittest; sys.path.insert(0,{temp!r}); '
                's=unittest.defaultTestLoader.loadTestsFromName("test_scanner_session"); '
                'r=unittest.TextTestRunner(verbosity=2).run(s); sys.exit(not r.wasSuccessful())')
        run([sys.executable,'-I','-c',launch],'tests-isolated.log',cwd=temp)
    originals={}
    for name in ('analysis/full-driver/recovery-20261104/original-hashes.json',
                 'analysis/reimplementation/scan-core-20261104/original-hashes.json'):
        for item in json.loads((ROOT/name).read_text()):
            assert originals.setdefault(item['path'],item['sha256'])==item['sha256']
    for name,expected in originals.items():
        assert digest(ROOT/name)==expected,name
    prior={}
    for name in ('analysis/reimplementation/validation.json',
                 'analysis/reimplementation/scan-core-20261104/validation.json',
                 'analysis/reimplementation/scan-rows/validation.json'):
        for path,expected in json.loads((ROOT/name).read_text())['source_hashes'].items():
            assert digest(ROOT/path)==expected,path
            prior[path]=expected
    sources=sorted((ROOT/'driver_reimplementation').glob('*.py'))
    for path in sources:
        ast.parse(path.read_text(),feature_version=(3,11))
    sources += [ROOT/(name+'.py') for name in TESTS]
    sources += [ROOT/'tools'/name for name in ('inspect_scan_layout.py','inspect_scan_session.py','validate_scan_session.py')]
    hashes={str(p.relative_to(ROOT)):digest(p) for p in sources}
    for name in hashes:
        target=OUT/'source-snapshot'/name; target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(ROOT/name,target)
    report={
        'time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),
        'scope':'offline bounded single-page profile; intents only, no transport or native execution equivalence',
        'environment':{'python':platform.python_version(),'system':platform.system(),'machine':platform.machine()},
        'unit_tests':tests,'isolated_new_tests_passed':True,'isolated_runtime_files':RUNTIME,
        'vendor_files_or_manifest_in_isolation':False,'python_3_11_syntax_checked':True,'pi_runtime_tested':False,
        'original_files_checked':len(originals),'original_hashes_unchanged':True,
        'prior_implementation_files_checked':len(prior),'prior_source_hashes_unchanged':True,
        'vendor_binary_executed':False,'pi_contacted':False,'printer_contacted':False,
        'new_session_tests_use_captured_scan_fixtures':False,
        'source_hashes':hashes,
    }
    (OUT/'validation.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
