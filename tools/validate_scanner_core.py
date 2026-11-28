#!/usr/bin/env python3
"""Validate new offline scanner cores without contacting Pi or a device."""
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

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'analysis/reimplementation/scan-core-20261104'
TESTS = ['test_protocol','test_device_protocol','test_usb_http','test_scan_png',
         'test_driver_loader','test_driver_wdf','test_scanner_settings','test_scanner_wire']


def main():
    result = subprocess.run([sys.executable,str(ROOT/'tools/inspect_scan_layout.py')],
                            cwd=ROOT,capture_output=True,text=True,timeout=30)
    (OUT/'static-check.log').write_text(result.stdout+result.stderr)
    result.check_returncode()
    reference = ROOT/'analysis/reference-source/hplip-3.22.10+dfsg0'
    command = ['clang','-std=c11','-Wall','-Wextra']
    command += ['-I'+str(reference/p) for p in ('scan/sane','io/hpmud','ip')]
    command += [str(ROOT/'tools/probe_marvell_layout.c'),'-o',str(OUT/'probe-marvell-layout')]
    (OUT/'layout-probe-command.json').write_text(json.dumps(command,indent=2)+'\n')
    result = subprocess.run(command,cwd=ROOT,capture_output=True,text=True,timeout=30)
    (OUT/'layout-probe-build.log').write_text(result.stdout+result.stderr)
    result.check_returncode()
    result = subprocess.run([str(OUT/'probe-marvell-layout')],capture_output=True,text=True,timeout=10)
    result.check_returncode()
    assert json.loads(result.stdout)['passed']
    (OUT/'session-layout.json').write_text(result.stdout)
    runner = (
        'import unittest,json,sys; '
        f'suite=unittest.defaultTestLoader.loadTestsFromNames({TESTS!r}); '
        f'new=unittest.defaultTestLoader.loadTestsFromNames({TESTS[-2:]!r}).countTestCases(); '
        'result=unittest.TextTestRunner(verbosity=2).run(suite); '
        'print(json.dumps({"tests":result.testsRun,"new_scanner_tests":new,'
        '"failures":len(result.failures),"errors":len(result.errors),"passed":result.wasSuccessful()})); '
        'sys.exit(0 if result.wasSuccessful() else 1)'
    )
    result = subprocess.run([sys.executable,'-c',runner],cwd=ROOT,capture_output=True,text=True,timeout=30)
    (OUT/'tests-all.log').write_text(result.stderr+result.stdout)
    result.check_returncode()
    tests = json.loads(result.stdout)
    with tempfile.TemporaryDirectory(prefix='m1136-scanner-codec-') as temp:
        shutil.copytree(ROOT/'driver_reimplementation',Path(temp)/'driver_reimplementation',
                        ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
        launch = (f'import runpy,sys; sys.path.insert(0,{temp!r}); '
                  'runpy.run_module("driver_reimplementation.scanner_demo",run_name="__main__")')
        result = subprocess.run([sys.executable,'-I','-c',launch],cwd=temp,capture_output=True,text=True,timeout=15)
        result.check_returncode()
        demo = json.loads(result.stdout)
        assert demo['framing']['bytes_preserved'] and not demo['request_validated_for_hardware']
        (OUT/'standalone-demo.json').write_text(json.dumps(demo,indent=2)+'\n')
    originals = {}
    for manifest in (ROOT/'analysis/full-driver/recovery-20261104/original-hashes.json',OUT/'original-hashes.json'):
        for item in json.loads(manifest.read_text()):
            previous = originals.setdefault(item['path'],item['sha256'])
            assert previous==item['sha256']
    for path,digest in originals.items():
        assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest,path
    source = sorted((ROOT/'driver_reimplementation').glob('*.py'))
    for path in source:
        ast.parse(path.read_text(),feature_version=(3,11))
    source += [ROOT/'test_scanner_settings.py',ROOT/'test_scanner_wire.py']
    source += [ROOT/'tools'/p for p in ('inspect_scan_layout.py','validate_scanner_core.py','ReviewScanLayout.java','probe_marvell_layout.c')]
    first_table = ROOT/'analysis/full-driver/decompiled/m1130wia2.dll-14c-84932a8593/functions.tsv'
    assert not any(line.startswith('10001000\t') for line in first_table.read_text().splitlines())
    reviewed = (OUT/'reviewed/reviewed-pseudocode.c').read_text()
    assert 'scan_job_worker_10001000' in reviewed and '/* FAILED:' not in reviewed
    report = {
        'time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),
        'scope':'offline scanner settings/framing; no native-driver or hardware differential test',
        'environment':{'python':platform.python_version(),'system':platform.system(),'machine':platform.machine()},
        'unit_tests':tests,'isolated_demo_without_vendor_files':True,'python_3_11_syntax_checked':True,
        'host_lp64_layout_probe':True,'plugin_loaded_or_called_by_probe':False,
        'reference_header_hashes':{p:hashlib.sha256((reference/p).read_bytes()).hexdigest()
                                   for p in ('scan/sane/sane.h','scan/sane/marvelli.h','io/hpmud/hpmud.h','ip/hpip.h','ip/xform.h')},
        'original_files_checked':len(originals),'original_hashes_unchanged':True,
        'supplemental_entry':'m1130wia2.dll x86 0x10001000; not in first-pass function table',
        'vendor_code_executed':False,'pi_contacted':False,'printer_contacted':False,
        'source_hashes':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in source},
    }
    (OUT/'validation.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
