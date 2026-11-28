#!/usr/bin/env python3
"""Offline bridge tests, isolation and explicitly versioned API revision checks."""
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
OUT=ROOT/'analysis/reimplementation/scan-bridge'
TESTS=['test_protocol','test_device_protocol','test_usb_http','test_scan_png',
       'test_driver_loader','test_driver_wdf','test_scanner_settings','test_scanner_wire',
       'test_scanner_rows','test_scanner_session','test_scanner_transport','test_scanner_bridge']
RUNTIME=['__init__.py','loader.py','scanner_settings.py','scanner_wire.py','scanner_rows.py',
         'scanner_session.py','scanner_transport.py','scanner_transport_simulation.py',
         'scanner_bridge.py','scanner_bridge_demo.py']
PREVIOUS=['validation.json','scan-core-20261104/validation.json','scan-rows/validation.json',
          'scan-session/validation.json','scan-transport/validation.json']
REVISED={'driver_reimplementation/scanner_session.py':'Public pending/time/deadline views and non-advancing fault ACK observations',
         'driver_reimplementation/scanner_transport.py':'Public validated clock sample; prior methods unchanged'}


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
    prior={}; history={}
    for name in PREVIOUS:
        path=ROOT/'analysis/reimplementation'/name
        history[str(path.relative_to(ROOT))]=digest(path)
        for name,expected in json.loads(path.read_text())['source_hashes'].items():
            assert prior.setdefault(name,expected)==expected,name
    changes={}
    for name,expected in prior.items():
        current=digest(ROOT/name)
        if name in REVISED:
            baseline=OUT/'baseline'/name
            assert digest(baseline)==expected,name
            assert current!=expected,name
            changes[name]={'previous_sha256':expected,'current_sha256':current,
                           'previous_snapshot':str(baseline.relative_to(ROOT)),'reason':REVISED[name]}
        else: assert current==expected,name
    for name,expected in originals.items(): assert digest(ROOT/name)==expected,name
    (OUT/'intentional-revisions.json').write_text(json.dumps(changes,indent=2)+'\n')
    run([sys.executable,str(ROOT/'tools/check_bridge_revision.py')],'revision-check.log')
    runner=('import unittest,json,sys; '
            f's=unittest.defaultTestLoader.loadTestsFromNames({TESTS!r}); '
            'r=unittest.TextTestRunner(verbosity=2).run(s); '
            'n=unittest.defaultTestLoader.loadTestsFromName("test_scanner_bridge").countTestCases(); '
            'print(json.dumps({"tests":r.testsRun,"new_bridge_tests":n,"failures":len(r.failures),'
            '"errors":len(r.errors),"skips":len(r.skipped),"passed":r.wasSuccessful()})); '
            'sys.exit(not r.wasSuccessful() or bool(r.skipped))')
    tests=json.loads(run([sys.executable,'-c',runner],'tests-all.log').stdout)
    assert tests['tests']==387+tests['new_bridge_tests']
    with tempfile.TemporaryDirectory(prefix='m1136-offline-bridge-') as temp:
        target=Path(temp)/'driver_reimplementation'; target.mkdir()
        for name in RUNTIME: shutil.copy2(ROOT/'driver_reimplementation'/name,target/name)
        shutil.copy2(ROOT/'test_scanner_bridge.py',Path(temp)/'test_scanner_bridge.py')
        prefix=f'import sys; sys.path.insert(0,{temp!r}); '
        launch=prefix+'import runpy; runpy.run_module("driver_reimplementation.scanner_bridge_demo",run_name="__main__")'
        demo=json.loads(run([sys.executable,'-I','-c',launch],'isolated-demo.log',cwd=temp).stdout)
        assert demo['normal']['mock_commands']==[0,7,2,1] and demo['normal']['rows']==2
        assert demo['cancel']['mock_commands']==[0,7,2,3,1] and not demo['cancel']['image_complete']
        assert demo['late_release']['outcome']=='failed' and demo['late_release']['scanner_ownership']=='none'
        (OUT/'standalone-demo.json').write_text(json.dumps(demo,indent=2)+'\n')
        launch=(prefix+'import unittest; s=unittest.defaultTestLoader.loadTestsFromName("test_scanner_bridge"); '
                'r=unittest.TextTestRunner(verbosity=2).run(s); '
                f'assert r.testsRun=={tests["new_bridge_tests"]}; sys.exit(not r.wasSuccessful() or bool(r.skipped))')
        run([sys.executable,'-I','-c',launch],'tests-isolated.log',cwd=temp)
    sources=sorted((ROOT/'driver_reimplementation').glob('*.py'))
    sources += [ROOT/(name+'.py') for name in TESTS]
    sources += [ROOT/'tools'/name for name in ('check_bridge_revision.py','validate_scan_bridge.py')]
    for path in sources: ast.parse(path.read_text(),feature_version=(3,11))
    hashes={str(p.relative_to(ROOT)):digest(p) for p in sources}
    for name in hashes:
        target=OUT/'source-snapshot'/name; target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(ROOT/name,target)
    for name,expected in {**originals,**history}.items(): assert digest(ROOT/name)==expected,name
    for name,expected in prior.items():
        assert digest(ROOT/name)==(changes[name]['current_sha256'] if name in changes else expected),name
    report={
        'time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),
        'scope':'restricted synchronous injected-backend bridge; no native USB or production arbitration',
        'environment':{'python':platform.python_version(),'system':platform.system(),'machine':platform.machine()},
        'unit_tests':tests,'isolated_new_tests_passed':True,'isolated_runtime_files':RUNTIME,
        'vendor_files_or_manifest_in_isolation':False,'python_3_11_syntax_checked':True,'pi_runtime_tested':False,
        'original_files_checked':len(originals),'original_hashes_unchanged':True,
        'prior_sources_checked':len(prior),'prior_sources_unchanged':len(prior)-len(changes),
        'intentional_revisions':changes,'historical_validation_hashes':history,
        'python_model_revision_check':json.loads((OUT/'revision-check.json').read_text()),
        'vendor_binary_executed':False,'pi_contacted':False,'printer_contacted':False,
        'new_bridge_tests_use_captured_scan_fixtures':False,'source_hashes':hashes,
    }
    (OUT/'validation.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__': main()
