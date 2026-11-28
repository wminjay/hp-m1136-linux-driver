#!/usr/bin/env python3
"""Mac-local receipt DATA validation. Old Pi artifacts are never executed."""
import ast
from copy import deepcopy
from dataclasses import asdict
import datetime
import json
import os
from pathlib import Path
import platform
import resource
import subprocess
import sys

from validate_print_sealed_preparation import digest, save

ROOT = Path(__file__).resolve().parents[1]
BASE = 'analysis/reimplementation/print-usb/sealed-preparation/20261114-182554-332616'
BASE_SHA = '518c5a48931e1c9c47129f72f004294da9b7b6b26932d25f2bd8b9d495f25670'
VALIDATION_SHA = 'a0b7d922445e1f193e4981cd97f085bd14d4f7e2964ec29e4148929237010adb'
INITIAL = 'analysis/reimplementation/print-usb/native-receipts/20261114-192708-523781'
INITIAL_FILES = ('source-snapshot/driver_reimplementation/print_native_receipts.py',
                 'source-snapshot/tools/test_print_native_receipts.py', 'invocation.json', 'stdout', 'stderr', 'result.json')
FIXTURES = 'analysis/reimplementation/print-usb/pi-v2-build/20261114-052202-412301/remote-evidence-reviewed/build-evidence'
SOURCES = ('driver_reimplementation/print_native_receipts.py', 'tools/test_print_native_receipts.py',
           'tools/PRINT-NATIVE-RECEIPTS-OFFLINE.md', 'tools/validate_print_native_receipts.py')
PYTHON_DEPS = ('__init__', 'print_native_plan', 'print_transaction', 'print_job', 'print_render', 'print_zjs',
               'print_jbig', 'print_jbig_at', 'print_jbig_tpb', 'print_jbig_tables')


def main():
    os.umask(0o077); resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    assert platform.system() == 'Darwin', 'Local data validation only; no Pi authorization'
    assert digest(ROOT / BASE / 'assessment.json') == BASE_SHA
    assert digest(ROOT / BASE / 'validation.json') == VALIDATION_SHA
    assessment = json.loads((ROOT / BASE / 'assessment.json').read_text())
    prior = json.loads((ROOT / BASE / 'validation.json').read_text())
    protected = {**prior['protected_hashes'], **prior['source_hashes'],
                 BASE + '/assessment.json': BASE_SHA, BASE + '/validation.json': VALIDATION_SHA}
    protected.update({BASE + '/' + name: value for name, value in assessment['artifact_hashes'].items()})
    protected.update(assessment['outer_logs'])
    for name in INITIAL_FILES: protected[INITIAL + '/' + name] = digest(ROOT / INITIAL / name)
    for name, value in protected.items(): assert digest(ROOT / name) == value, name
    sources = {name: digest(ROOT / name) for name in SOURCES}
    work = ROOT / 'analysis/reimplementation/print-usb/native-receipts' / datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    work.mkdir(mode=0o700, parents=True)
    for name in SOURCES:
        if name.endswith('.py'): ast.parse((ROOT / name).read_text(), feature_version=(3, 11))
        save(work / 'source-snapshot' / name, (ROOT / name).read_bytes())
    environment = {k: v for k, v in os.environ.items() if not k.startswith(('M1136_', 'PYTHON', 'LD_', 'DYLD_'))}
    environment.update(PATH='/usr/bin:/bin', LANG='C', LC_ALL='C', PYTHONDONTWRITEBYTECODE='1', TMPDIR=str(work))
    commands = []

    def run(args, label, cwd=ROOT):
        args = list(map(str, args)); assert args[0] == sys.executable
        record = dict(command=args, cwd=str(cwd), state='starting')
        save(work / (label + '.invocation.json'), (json.dumps(record, indent=2) + '\n').encode())
        try: p = subprocess.run(args, cwd=cwd, env=environment, capture_output=True, timeout=450)
        except BaseException as exc:
            record.update(state='unknown', error_category=type(exc).__name__)
            save(work / (label + '.result.json'), (json.dumps(record, indent=2) + '\n').encode())
            for suffix, data in (('stdout', getattr(exc, 'stdout', None)), ('stderr', getattr(exc, 'stderr', None))):
                if type(data) is bytes: save(work / (label + '.' + suffix), data)
            raise
        record.update(state='returned', exit=p.returncode); commands.append(record)
        save(work / (label + '.stdout'), p.stdout); save(work / (label + '.stderr'), p.stderr)
        save(work / (label + '.result.json'), (json.dumps(record, indent=2) + '\n').encode())
        assert p.returncode == 0, ('Failure retained; no automatic rerun', work, label)
        return json.loads(p.stdout)

    code = ('import sys,unittest,json;sys.path.insert(0,"tools");'
            's=unittest.defaultTestLoader.loadTestsFromName("test_print_native_receipts");'
            'r=unittest.TextTestRunner(verbosity=2).run(s);'
            'print(json.dumps(dict(tests=r.testsRun,failures=len(r.failures),errors=len(r.errors),skips=len(r.skipped))));'
            'sys.exit(not r.wasSuccessful() or bool(r.skipped))')
    focused = run([sys.executable, '-B', '-c', code], 'focused')
    assert focused == dict(tests=35, failures=0, errors=0, skips=0)
    sys.path.insert(0, str(ROOT))
    from driver_reimplementation.print_native_receipts import assess_native_receipts, SOURCE_PINS
    from driver_reimplementation.print_native_plan import inspect_native_journal
    from test_print_native_receipts import CASES, fixture, finish, wire, normal_model
    copies = ['driver_reimplementation/' + name + '.py' for name in PYTHON_DEPS] + list(SOURCES[:2]) + [FIXTURES + '/report.json']
    for name, value in SOURCE_PINS.items():
        source = 'driver_reimplementation/native/' + name
        assert digest(ROOT / source) == value; copies.append(source)
    for case in CASES:
        prefix = FIXTURES + '/example-' + case
        caps = (ROOT / prefix / 'bundle/plan.bin').read_bytes()
        copies.extend((prefix + '/bundle/plan.bin', prefix + '/registry/' + caps[168:200].hex() + '.pjt',
                       prefix + '.stdout', prefix + '.stderr'))
    isolated = work / 'isolated'
    for name in copies: save(isolated / name, (ROOT / name).read_bytes())
    optimized = run([sys.executable, '-I', '-O', '-B', '-c', f'import sys;sys.path.insert(0,{str(isolated)!r});' + code],
                    'isolated-optimized', cwd=isolated)
    assert optimized == focused
    examples = {}
    def example(name, caps, data, *, origin, stdout=None, stderr=None, reported_returncode=None):
        r = assess_native_receipts(caps, data, stdout=stdout, stderr=stderr, reported_returncode=reported_returncode)
        assert r.trace.semantic_problem is None and not r.process.selected_receipt_issues
        assert not any(v for v in asdict(r).values() if type(v) is bool)
        folder = work / 'examples' / name
        save(folder / 'capsule.data', caps); save(folder / 'journal.data', data)
        if stdout is not None: save(folder / 'stdout.data', stdout)
        if stderr is not None: save(folder / 'stderr.data', stderr)
        examples[name] = dict(origin=origin, assessment=asdict(r))
    for case in CASES:
        caps, data, out, err, code_ = fixture(case)
        example('historical-' + case, caps, data, origin='Previously retrieved Pi fake DATA; no new native execution',
                stdout=out, stderr=err, reported_returncode=code_)
    caps, data, out, _, _ = fixture('complete'); records = inspect_native_journal(data)['records']
    size = records[0]['requested_bytes']; synthetic = 'Synthetic bytes only, NOT a native/C/ARM/device run'
    for label, rc, count, known, total, error in (
        ('short', 0, 17, True, 17, 10), ('timeout', -7, 17, True, 17, 9),
        ('error-with-count', -9, 17, False, 0, 9), ('invalid-count', 0, size+1, False, 0, 11)):
        prefix = deepcopy(records[:27]); prefix[-1].update(native_result=rc, native_rc=rc, raw_count=count,
            last_raw_count=count, confirmed_bytes=total, last_count_known=int(known),
            uncertain_delivery=int(not known), all_bytes_confirmed=int(total == size))
        example('synthetic-' + label, caps, wire(caps, finish(prefix, size, error)), origin=synthetic)
    example('synthetic-intent-veto', caps, wire(caps, finish(records[:26], size, 6)), origin=synthetic)
    example('synthetic-release-failure', caps, wire(caps, finish(records[:27], size, 12, release_rc=-9)), origin=synthetic)
    changed = deepcopy(records); changed[-1]['candidate_result'] = 5
    example('synthetic-final-budget', caps, wire(caps, changed), origin=synthetic)
    larger, frames = normal_model(65537)
    example('synthetic-multichunk', larger, wire(larger, frames), origin=synthetic)
    end_out = json.loads(out); end_out.update(transport_result='audit', audit_delivered=37, audit_failed=1,
        journal_failed=1, journal_finished=0, acknowledged_records=37, exit_code_candidate=3)
    example('synthetic-end-checkpoint-loss', caps, wire(caps, records[:-1]), origin=synthetic,
            stdout=json.dumps(end_out).encode(), stderr=b'', reported_returncode=3)
    assert len(examples) == 15
    save(work / 'receipt-examples.json', (json.dumps(examples, indent=2) + '\n').encode())
    regression = run([sys.executable, '-B', ROOT / 'tools/validate_print_sealed_preparation.py'], 'prior-inclusive-regression')
    assert regression['focused_tests'] == dict(tests=32, failures=0, errors=0, skips=0)
    assert regression['isolated_optimized_tests'] == regression['focused_tests']
    cursor = regression
    while 'prior_inclusive_regression' in cursor: cursor = cursor['prior_inclusive_regression']
    assert cursor['package_tests'] == dict(tests=39, failures=0, errors=0, skips=0)
    assert cursor['prior_full_regression']['python_tests'] == dict(tests=1147, failures=0, errors=0, skips=0)
    for name, value in {**protected, **sources}.items(): assert digest(ROOT / name) == value, name
    result = dict(run_directory=str(work.relative_to(ROOT)), scope='Observable native event/accounting and selected receipt DATA review',
                  focused_tests=focused, isolated_optimized_tests=optimized, prior_inclusive_regression=regression,
                  prior_validation_sha256=digest(ROOT / regression['run_directory'] / 'validation.json'),
                  source_hashes=sources, protected_hashes=protected, native_profile_pins=dict(SOURCE_PINS), commands=commands,
                  historical_fake_data_examples=6, synthetic_data_examples=9, input_fixture_files=25,
                  new_native_failure_executions=False, full_native_semantics_verified=False,
                  input_process_exit_is_caller_report_not_observation_by_component=True,
                  arm_images_executed=False, pi_contacted=False, new_native_compilation=False,
                  native_sources_or_prior_modules_changed=False, production_policy_enabled=False,
                  real_usb_executed=False, services_modified=False, private_documents_read=False,
                  linux_fd_exec_or_launcher_implemented=False, trusted_authorization_implemented=False,
                  running_image_attested=False, dependency_closure_verified=False, power_loss_durability_proven=False,
                  platform_scope='Darwin/Python3.13 DATA tests; Python3.11 AST is not Linux runtime evidence',
                  sanitizer_scope='No new sanitizer builds; nested regression reuses fixed old Mac fake children',
                  artifact_hashes={str(p.relative_to(work)): digest(p) for p in sorted(work.rglob('*')) if p.is_file()})
    save(work / 'validation.json', (json.dumps(result, indent=2) + '\n').encode())
    print(json.dumps({k: result[k] for k in ('run_directory', 'focused_tests', 'isolated_optimized_tests',
                                           'prior_inclusive_regression', 'pi_contacted', 'arm_images_executed')}, indent=2))


if __name__ == '__main__': main()
