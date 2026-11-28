#!/usr/bin/env python3
"""Run local-only validation and an isolated-copy smoke test; no device I/O."""
import datetime
import hashlib
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'analysis/reimplementation'
TESTS = ['test_protocol','test_device_protocol','test_usb_http','test_scan_png',
         'test_driver_loader','test_driver_wdf']


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    for tool in ('verify_loader_manifest','export_wdf_facts'):
        result = subprocess.run([sys.executable,str(ROOT/'tools'/f'{tool}.py')],
                                cwd=ROOT,capture_output=True,text=True,timeout=30)
        (OUT/f'{tool}.log').write_text(result.stdout+result.stderr)
        result.check_returncode()
    runner = (
        'import json,unittest,sys; '
        f'suite=unittest.defaultTestLoader.loadTestsFromNames({TESTS!r}); '
        f'new_count=unittest.defaultTestLoader.loadTestsFromNames({TESTS[-2:]!r}).countTestCases(); '
        'result=unittest.TextTestRunner(verbosity=2).run(suite); '
        'print(json.dumps({"tests":result.testsRun,"failures":len(result.failures),'
        '"errors":len(result.errors),"passed":result.wasSuccessful(),"new_tests":new_count})); '
        'sys.exit(0 if result.wasSuccessful() else 1)'
    )
    result = subprocess.run([sys.executable,'-c',runner],cwd=ROOT,capture_output=True,text=True,timeout=30)
    (OUT/'tests-all.log').write_text(result.stderr+result.stdout)
    result.check_returncode()
    tests = json.loads(result.stdout)
    with tempfile.TemporaryDirectory(prefix='m1136-independent-core-') as temp:
        shutil.copytree(ROOT/'driver_reimplementation',Path(temp)/'driver_reimplementation',
                        ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
        # Only new implementation/data is copied. No vendor binary, decompiled
        # source, analysis directory or existing protocol implementation exists
        # inside this temporary project directory.
        launch = (f'import runpy,sys; sys.path.insert(0,{temp!r}); '
                  'runpy.run_module("driver_reimplementation",run_name="__main__")')
        result = subprocess.run([sys.executable,'-I','-c',launch],cwd=temp,
                                capture_output=True,text=True,timeout=15)
        result.check_returncode()
        demo = json.loads(result.stdout)
        assert demo['wdf']['status']==0 and demo['wdf']['file_created'] is False
        assert demo['loader']['simulated_reported_mask']=='0x00000041'
        (OUT/'standalone-demo.json').write_text(json.dumps(demo,indent=2)+'\n')
    originals = json.loads((ROOT/'analysis/full-driver/recovery-20261104/original-hashes.json').read_text())
    for item in originals:
        assert hashlib.sha256((ROOT/item['path']).read_bytes()).hexdigest()==item['sha256'],item['path']
    paths = sorted((ROOT/'driver_reimplementation').glob('*.py'))
    paths += [ROOT/'driver_reimplementation/data/loader_manifest.json']
    paths += [ROOT/'test_driver_loader.py',ROOT/'test_driver_wdf.py']
    paths += [ROOT/'tools'/f'{name}.py' for name in ('build_loader_manifest','verify_loader_manifest',
                                                  'export_wdf_facts','validate_reimplementation')]
    report = {
        'time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),
        'scope':'offline independent logic; not Windows DLL or hardware equivalence',
        'environment':{'python':platform.python_version(),'system':platform.system(),'machine':platform.machine()},
        'unit_tests':tests,'new_unit_tests':tests['new_tests'],
        'standalone_without_vendor_files':True,
        'original_hashes_checked':len(originals),'original_hashes_unchanged':True,
        'vendor_code_executed':False,'pi_contacted':False,'printer_contacted':False,
        'source_hashes':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
    }
    (OUT/'validation.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
