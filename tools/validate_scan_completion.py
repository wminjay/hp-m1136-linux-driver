#!/usr/bin/env python3
"""Offline completion/cancellation contracts, regression, isolation and lineage."""
import ast
import datetime
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
from reimplementation_provenance import digest,previous_sources,originals

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'analysis/reimplementation/scan-completion'
TESTS=['test_protocol','test_device_protocol','test_usb_http','test_scan_png',
       'test_driver_loader','test_driver_wdf','test_scanner_settings','test_scanner_wire',
       'test_scanner_rows','test_scanner_session','test_scanner_transport','test_scanner_bridge','test_scanner_completion']
RUNTIME=['__init__.py','loader.py','scanner_settings.py','scanner_wire.py','scanner_session.py',
         'scanner_transport.py','scanner_transport_simulation.py','scanner_bridge.py',
         'scanner_completion.py','scanner_completion_simulation.py','scanner_completion_demo.py']
REVISED={'driver_reimplementation/scanner_transport.py':'Opt-in identity-bound transfer settlement and host cancellation, default legacy path retained',
         'driver_reimplementation/scanner_bridge.py':'Opt-in teardown-only completion forwarding after hard stop'}


def run(command,log,cwd=ROOT):
    result=subprocess.run(command,cwd=cwd,capture_output=True,text=True,timeout=90)
    (OUT/log).write_text(result.stderr+result.stdout)
    result.check_returncode()
    return result


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    prior,history,transitions=previous_sources(ROOT)
    original=originals(ROOT); changes={}
    for name,expected in prior.items():
        current=digest(ROOT/name)
        if name in REVISED:
            baseline=OUT/'baseline'/name
            assert digest(baseline)==expected,name
            assert current!=expected,name
            changes[name]={'previous_sha256':expected,'current_sha256':current,
                           'previous_snapshot':str(baseline.relative_to(ROOT)),'reason':REVISED[name]}
        else: assert current==expected,name
    for name,expected in original.items(): assert digest(ROOT/name)==expected,name
    (OUT/'intentional-revisions.json').write_text(json.dumps(changes,indent=2)+'\n')
    run([sys.executable,str(ROOT/'tools/check_completion_revision.py')],'revision-check.log')
    runner=('import unittest,json,sys; '
            f's=unittest.defaultTestLoader.loadTestsFromNames({TESTS!r}); '
            'r=unittest.TextTestRunner(verbosity=2).run(s); '
            'n=unittest.defaultTestLoader.loadTestsFromName("test_scanner_completion").countTestCases(); '
            'print(json.dumps({"tests":r.testsRun,"new_completion_tests":n,"failures":len(r.failures),'
            '"errors":len(r.errors),"skips":len(r.skipped),"passed":r.wasSuccessful()})); '
            'sys.exit(not r.wasSuccessful() or bool(r.skipped))')
    tests=json.loads(run([sys.executable,'-c',runner],'tests-all.log').stdout)
    assert tests['tests']==454+tests['new_completion_tests']
    with tempfile.TemporaryDirectory(prefix='m1136-offline-completion-') as temp:
        target=Path(temp)/'driver_reimplementation'; target.mkdir()
        for name in RUNTIME: shutil.copy2(ROOT/'driver_reimplementation'/name,target/name)
        shutil.copy2(ROOT/'test_scanner_completion.py',Path(temp)/'test_scanner_completion.py')
        prefix=f'import sys; sys.path.insert(0,{temp!r}); '
        launch=prefix+'import runpy; runpy.run_module("driver_reimplementation.scanner_completion_demo",run_name="__main__")'
        demo=json.loads(run([sys.executable,'-I','-c',launch],'isolated-demo.log',cwd=temp).stdout)
        assert demo['cancel_then_complete']['local_lease']=='none'
        assert demo['cancel_then_complete']['scanner_ownership']=='possible'
        assert demo['cancel_then_complete']['mock_call_counts']['write']==1
        assert demo['never_complete']['possibly_inflight'] and demo['never_complete']['mock_call_counts']['close']==0
        assert demo['late_read']['final_cumulative_bytes']==32 and demo['late_read']['outcome']=='failed'
        (OUT/'standalone-demo.json').write_text(json.dumps(demo,indent=2)+'\n')
        launch=(prefix+'import unittest; s=unittest.defaultTestLoader.loadTestsFromName("test_scanner_completion"); '
                'r=unittest.TextTestRunner(verbosity=2).run(s); '
                f'assert r.testsRun=={tests["new_completion_tests"]}; sys.exit(not r.wasSuccessful() or bool(r.skipped))')
        run([sys.executable,'-I','-c',launch],'tests-isolated.log',cwd=temp)
    sources=sorted((ROOT/'driver_reimplementation').glob('*.py'))
    sources += [ROOT/(name+'.py') for name in TESTS]
    sources += [ROOT/'tools'/name for name in ('check_completion_revision.py','validate_scan_completion.py','reimplementation_provenance.py')]
    for path in sources: ast.parse(path.read_text(),feature_version=(3,11))
    hashes={str(p.relative_to(ROOT)):digest(p) for p in sources}
    for name in hashes:
        target=OUT/'source-snapshot'/name; target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(ROOT/name,target)
    for name,expected in {**original,**history}.items(): assert digest(ROOT/name)==expected,name
    for name,expected in prior.items():
        assert digest(ROOT/name)==(changes[name]['current_sha256'] if name in changes else expected),name
    report={
        'time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),
        'scope':'opt-in simulated host transfer settlement only; no native backend, claim/close recovery or resource-tree proof',
        'environment':{'python':platform.python_version(),'system':platform.system(),'machine':platform.machine()},
        'unit_tests':tests,'isolated_new_tests_passed':True,'isolated_runtime_files':RUNTIME,
        'vendor_files_or_manifest_in_isolation':False,'python_3_11_syntax_checked':True,'pi_runtime_tested':False,
        'original_files_checked':len(original),'original_hashes_unchanged':True,
        'prior_sources_checked':len(prior),'prior_sources_unchanged':len(prior)-len(changes),
        'intentional_revisions':changes,'historical_validation_hashes':history,
        'historical_source_transitions_checked':transitions,
        'python_revision_check':json.loads((OUT/'revision-check.json').read_text()),
        'vendor_binary_executed':False,'pi_contacted':False,'printer_contacted':False,
        'native_transfer_or_callback_executed':False,'new_completion_tests_use_captured_scan_fixtures':False,
        'source_hashes':hashes,
    }
    (OUT/'validation.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__': main()
