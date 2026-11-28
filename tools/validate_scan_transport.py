#!/usr/bin/env python3
"""Offline transport regression, isolation and provenance validation."""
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
OUT=ROOT/'analysis/reimplementation/scan-transport'
TESTS=['test_protocol','test_device_protocol','test_usb_http','test_scan_png',
       'test_driver_loader','test_driver_wdf','test_scanner_settings','test_scanner_wire',
       'test_scanner_rows','test_scanner_session','test_scanner_transport']
RUNTIME=['__init__.py','loader.py','scanner_settings.py','scanner_wire.py','scanner_rows.py',
         'scanner_session.py','scanner_transport.py','scanner_transport_simulation.py','scanner_transport_demo.py']
PREVIOUS=['analysis/reimplementation/validation.json',
          'analysis/reimplementation/scan-core-20261104/validation.json',
          'analysis/reimplementation/scan-rows/validation.json',
          'analysis/reimplementation/scan-session/validation.json']


def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def run(command,log,cwd=ROOT):
    result=subprocess.run(command,cwd=cwd,capture_output=True,text=True,timeout=90)
    (OUT/log).write_text(result.stderr+result.stdout)
    result.check_returncode()
    return result


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    originals={}
    for name in ('analysis/full-driver/recovery-20261104/original-hashes.json',
                 'analysis/reimplementation/scan-core-20261104/original-hashes.json'):
        for item in json.loads((ROOT/name).read_text()):
            assert originals.setdefault(item['path'],item['sha256'])==item['sha256']
    prior={}
    for name in PREVIOUS:
        for path,expected in json.loads((ROOT/name).read_text())['source_hashes'].items():
            assert prior.setdefault(path,expected)==expected,path
    history={name:digest(ROOT/name) for name in PREVIOUS}
    for name,expected in {**originals,**prior}.items(): assert digest(ROOT/name)==expected,name
    run([sys.executable,str(ROOT/'tools/inspect_scan_transport.py')],'static-check.log')
    runner=('import unittest,json,sys; '
            f's=unittest.defaultTestLoader.loadTestsFromNames({TESTS!r}); '
            'r=unittest.TextTestRunner(verbosity=2).run(s); '
            'n=unittest.defaultTestLoader.loadTestsFromName("test_scanner_transport").countTestCases(); '
            'print(json.dumps({"tests":r.testsRun,"new_transport_tests":n,"failures":len(r.failures),'
            '"errors":len(r.errors),"skips":len(r.skipped),"passed":r.wasSuccessful()})); '
            'sys.exit(not r.wasSuccessful() or bool(r.skipped))')
    tests=json.loads(run([sys.executable,'-c',runner],'tests-all.log').stdout)
    assert tests['tests']==314+tests['new_transport_tests']
    with tempfile.TemporaryDirectory(prefix='m1136-offline-transport-') as temp:
        target=Path(temp)/'driver_reimplementation'; target.mkdir()
        for name in RUNTIME: shutil.copy2(ROOT/'driver_reimplementation'/name,target/name)
        shutil.copy2(ROOT/'test_scanner_transport.py',Path(temp)/'test_scanner_transport.py')
        prefix=f'import sys; sys.path.insert(0,{temp!r}); '
        launch=prefix+'import runpy; runpy.run_module("driver_reimplementation.scanner_transport_demo",run_name="__main__")'
        demo=json.loads(run([sys.executable,'-I','-c',launch],'isolated-demo.log',cwd=temp).stdout)
        assert demo['normal']['mock_command_order']==[0,7,2,1]
        assert demo['normal']['rows']==2 and demo['normal']['scanner_ownership']=='none'
        assert demo['short_lock_write']['local_channel_lease']=='none'
        assert demo['short_lock_write']['scanner_ownership']=='possible'
        assert demo['unsettled_lock_write']['local_close_calls']==0
        assert demo['unsettled_lock_write']['retained_write_bytes']==32
        (OUT/'standalone-demo.json').write_text(json.dumps(demo,indent=2)+'\n')
        launch=(prefix+'import unittest; s=unittest.defaultTestLoader.loadTestsFromName("test_scanner_transport"); '
                'r=unittest.TextTestRunner(verbosity=2).run(s); '
                f'assert r.testsRun=={tests["new_transport_tests"]}; sys.exit(not r.wasSuccessful() or bool(r.skipped))')
        run([sys.executable,'-I','-c',launch],'tests-isolated.log',cwd=temp)
    sources=sorted((ROOT/'driver_reimplementation').glob('*.py'))
    sources += [ROOT/(name+'.py') for name in TESTS]
    sources += [ROOT/'tools'/name for name in ('inspect_scan_transport.py','validate_scan_transport.py')]
    for path in sources: ast.parse(path.read_text(),feature_version=(3,11))
    hashes={str(p.relative_to(ROOT)):digest(p) for p in sources}
    for name in hashes:
        target=OUT/'source-snapshot'/name; target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(ROOT/name,target)
    for name,expected in {**originals,**prior,**history}.items(): assert digest(ROOT/name)==expected,name
    report={
        'time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),
        'scope':'offline bounded abstract channel with in-memory backend; no real USB backend or production scheduler',
        'environment':{'python':platform.python_version(),'system':platform.system(),'machine':platform.machine()},
        'unit_tests':tests,'isolated_new_tests_passed':True,'isolated_runtime_files':RUNTIME,
        'vendor_files_or_manifest_in_isolation':False,'python_3_11_syntax_checked':True,'pi_runtime_tested':False,
        'original_files_checked':len(originals),'original_hashes_unchanged':True,
        'prior_implementation_files_checked':len(prior),'prior_source_hashes_unchanged':True,
        'historical_validation_hashes':history,
        'vendor_binary_executed':False,'pi_contacted':False,'printer_contacted':False,
        'new_transport_tests_use_captured_scan_fixtures':False,'source_hashes':hashes,
    }
    (OUT/'validation.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__': main()
