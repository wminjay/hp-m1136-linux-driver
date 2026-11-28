#!/usr/bin/env python3
"""Offline scanner-row validation. Prior stage reports are not overwritten."""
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
OUT=ROOT/'analysis/reimplementation/scan-rows'
TESTS=['test_protocol','test_device_protocol','test_usb_http','test_scan_png',
       'test_driver_loader','test_driver_wdf','test_scanner_settings','test_scanner_wire','test_scanner_rows']
RUNTIME=['__init__.py','loader.py','scanner_settings.py','scanner_wire.py','scanner_rows.py','scanner_rows_demo.py']


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(command,log,*,cwd=ROOT,seconds=60):
    result=subprocess.run(command,cwd=cwd,capture_output=True,text=True,timeout=seconds)
    (OUT/log).write_text(result.stderr+result.stdout)
    result.check_returncode()
    return result


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    run([sys.executable,str(ROOT/'tools/inspect_scan_rows.py')],'static-check.log')
    # Recheck the preceding byte layout but redirect output; keep its historical
    # 183-test report and static artifacts unchanged.
    launch=('from pathlib import Path; from tools import inspect_scan_layout as check; '
            f'check.OUT=Path({str(OUT/"settings-recheck")!r}); check.main()')
    run([sys.executable,'-c',launch],'settings-recheck.log')
    runner=('import unittest,json,sys; '
            f's=unittest.defaultTestLoader.loadTestsFromNames({TESTS!r}); '
            'r=unittest.TextTestRunner(verbosity=2).run(s); '
            'new=unittest.defaultTestLoader.loadTestsFromName("test_scanner_rows").countTestCases(); '
            'print(json.dumps({"tests":r.testsRun,"new_row_tests":new,"failures":len(r.failures),'
            '"errors":len(r.errors),"passed":r.wasSuccessful()})); sys.exit(not r.wasSuccessful())')
    result=run([sys.executable,'-c',runner],'tests-all.log')
    tests=json.loads(result.stdout)
    assert tests['tests']==183+tests['new_row_tests']
    with tempfile.TemporaryDirectory(prefix='m1136-offline-rows-') as temp:
        target=Path(temp)/'driver_reimplementation'; target.mkdir()
        for name in RUNTIME:
            shutil.copy2(ROOT/'driver_reimplementation'/name,target/name)
        shutil.copy2(ROOT/'test_scanner_rows.py',Path(temp)/'test_scanner_rows.py')
        launch=(f'import sys,runpy; sys.path.insert(0,{temp!r}); '
                'runpy.run_module("driver_reimplementation.scanner_rows_demo",run_name="__main__")')
        result=run([sys.executable,'-I','-c',launch],'isolated-demo.log',cwd=temp)
        demo=json.loads(result.stdout)
        assert len(demo['profiles'])==3 and all(p['source_bytes_preserved'] for p in demo['profiles'])
        assert not demo['image_file_written'] and not demo['end_page_or_end_job_observed']
        (OUT/'standalone-demo.json').write_text(json.dumps(demo,indent=2)+'\n')
        launch=(f'import sys,unittest; sys.path.insert(0,{temp!r}); '
                's=unittest.defaultTestLoader.loadTestsFromName("test_scanner_rows"); '
                'r=unittest.TextTestRunner(verbosity=2).run(s); sys.exit(not r.wasSuccessful())')
        run([sys.executable,'-I','-c',launch],'tests-isolated.log',cwd=temp)
    originals={}
    for name in ('analysis/full-driver/recovery-20261104/original-hashes.json',
                 'analysis/reimplementation/scan-core-20261104/original-hashes.json'):
        for item in json.loads((ROOT/name).read_text()):
            previous=originals.setdefault(item['path'],item['sha256'])
            assert previous==item['sha256']
    for name,expected in originals.items():
        assert digest(ROOT/name)==expected,name
    prior={}
    for name in ('analysis/reimplementation/validation.json',
                 'analysis/reimplementation/scan-core-20261104/validation.json'):
        history=json.loads((ROOT/name).read_text())
        for path,expected in history['source_hashes'].items():
            assert digest(ROOT/path)==expected,path
            prior[path]=expected
    previous=json.loads((ROOT/'analysis/reimplementation/scan-core-20261104/validation.json').read_text())
    reference=ROOT/'analysis/reference-source/hplip-3.22.10+dfsg0'
    for name,expected in previous['reference_header_hashes'].items():
        assert digest(reference/name)==expected,name
    sources=sorted((ROOT/'driver_reimplementation').glob('*.py'))
    for path in sources:
        ast.parse(path.read_text(),feature_version=(3,11))
    sources += [ROOT/(name+'.py') for name in TESTS]
    sources += [ROOT/'tools'/name for name in ('inspect_scan_layout.py','inspect_scan_rows.py','validate_scan_rows.py')]
    hashes={str(p.relative_to(ROOT)):digest(p) for p in sources}
    for name in hashes:
        target=OUT/'source-snapshot'/name; target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(ROOT/name,target)
    report={
        'time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),
        'scope':'offline flatbed 8-bit row profiles, synthetic tests only; not native execution equivalence',
        'environment':{'python':platform.python_version(),'system':platform.system(),'machine':platform.machine()},
        'unit_tests':tests,'isolated_new_tests_passed':True,
        'isolated_runtime_files':RUNTIME,'vendor_files_or_manifest_in_isolation':False,
        'python_3_11_syntax_checked':True,'pi_runtime_tested':False,
        'original_files_checked':len(originals),'original_hashes_unchanged':True,
        'prior_implementation_files_checked':len(prior),'prior_source_hashes_unchanged':True,
        'vendor_binary_executed':False,'pi_contacted':False,'printer_contacted':False,
        'new_row_tests_use_captured_device_fixtures':False,
        'source_hashes':hashes,
    }
    (OUT/'validation.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
