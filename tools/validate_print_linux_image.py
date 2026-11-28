#!/usr/bin/env python3
"""Local DATA-only ARM image inspection + unchanged Mac fake regression.

Never connect to Pi, execute ARM files, compile C, or enable production.
"""
import ast
from dataclasses import asdict
import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import resource
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BASE = 'analysis/reimplementation/print-usb/pi-v2-build/20261114-052202-412301'
BASE_SHA = 'a3f4c39d2ea82cb01c13f005cad632b4cf9c7ec9a21e6a98df59d42a284e1163'
PREP = 'analysis/reimplementation/print-usb/pi-v2-prep/20261114-033058-416422'
PREP_SHA = '8717ec8e6bbb99df5bd5f37694c909e973be29c2b1d48baa794c593f69db3b28'
INITIAL = 'analysis/reimplementation/print-usb/linux-image/20261114-073021-989588'
INITIAL_INPUTS = ('initial-module.py', 'initial-data-check.json',
                  'first-test-sources/driver_reimplementation/print_linux_image.py',
                  'first-test-sources/tools/test_print_linux_image.py',
                  'first-tests-invocation.json', 'first-tests.stdout', 'first-tests.stderr', 'first-tests-result.json')
# Completed tests but rejected evidence seal: its outer stdout was incorrectly
# included while still being written. Preserve it as history, NOT a valid seal.
FIRST_REJECTED = 'analysis/reimplementation/print-usb/linux-image/20261114-073953-431943'
SOURCES = ('driver_reimplementation/print_linux_image.py', 'tools/test_print_linux_image.py',
           'tools/PRINT-LINUX-IMAGE-OFFLINE.md', 'tools/validate_print_linux_image.py')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, data):
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    with path.open('xb') as stream:
        stream.write(data)


def main():
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    assert platform.system() == 'Darwin', 'This regression wrapper is Mac-only; parser is data-only'
    assert digest(ROOT / BASE / 'assessment.json') == BASE_SHA
    assert digest(ROOT / PREP / 'validation.json') == PREP_SHA
    baseline = json.loads((ROOT / BASE / 'assessment.json').read_text())
    prior = json.loads((ROOT / PREP / 'validation.json').read_text())
    protected = {**prior['protected_hashes'], **prior['source_hashes'],
                 BASE + '/assessment.json': BASE_SHA, PREP + '/validation.json': PREP_SHA}
    protected.update({BASE + '/' + name: value for name, value in baseline['artifact_hashes'].items()})
    protected.update({PREP + '/' + name: value for name, value in prior['artifact_hashes'].items()})
    # Exact static inputs only. An outer wrapper's still-open stdout/stderr are
    # not immutable inputs and must not be swept into this inventory.
    for name in INITIAL_INPUTS:
        protected[INITIAL + '/' + name] = digest(ROOT / INITIAL / name)
    for path in (ROOT / FIRST_REJECTED).rglob('*'):
        if path.is_file(): protected[str(path.relative_to(ROOT))] = digest(path)
    for name, value in protected.items(): assert digest(ROOT / name) == value, name
    sources = {name: digest(ROOT / name) for name in SOURCES}
    work = ROOT / 'analysis/reimplementation/print-usb/linux-image' / datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    work.mkdir(parents=True, mode=0o700)
    for name in SOURCES:
        if name.endswith('.py'): ast.parse((ROOT / name).read_text(), feature_version=(3, 11))
        save(work / 'source-snapshot' / name, (ROOT / name).read_bytes())
    env = {k: v for k, v in os.environ.items() if not k.startswith(('M1136_', 'PYTHON', 'LD_', 'DYLD_'))}
    env.update(PATH='/usr/bin:/bin', LANG='C', LC_ALL='C', PYTHONDONTWRITEBYTECODE='1', TMPDIR=str(work))
    commands = []

    def run(args, label, cwd=ROOT):
        args = list(map(str, args))
        assert args[0] == sys.executable  # this wrapper invokes only fixed Python test programs
        record = {'command': args, 'cwd': str(cwd), 'state': 'starting'}
        save(work / (label + '.invocation.json'), (json.dumps(record, indent=2) + '\n').encode())
        try:
            result = subprocess.run(args, cwd=cwd, env=env, capture_output=True, timeout=360)
        except BaseException as exc:
            record.update(state='unknown', error_category=type(exc).__name__)
            save(work / (label + '.result.json'), (json.dumps(record, indent=2) + '\n').encode())
            for suffix, data in (('stdout', getattr(exc, 'stdout', None)), ('stderr', getattr(exc, 'stderr', None))):
                if type(data) is bytes: save(work / (label + '.' + suffix), data)
            raise
        record.update(state='returned', exit=result.returncode)
        commands.append(record)
        save(work / (label + '.stdout'), result.stdout)
        save(work / (label + '.stderr'), result.stderr)
        save(work / (label + '.result.json'), (json.dumps(record, indent=2) + '\n').encode())
        assert result.returncode == 0, ('Failure retained; no automatic rerun', work, label)
        return json.loads(result.stdout)

    code = ('import sys,unittest,json;sys.path.insert(0,"tools");'
            's=unittest.defaultTestLoader.loadTestsFromName(%r);'
            'r=unittest.TextTestRunner(verbosity=2).run(s);'
            'print(json.dumps(dict(tests=r.testsRun,failures=len(r.failures),errors=len(r.errors),skips=len(r.skipped))));'
            'sys.exit(not r.wasSuccessful() or bool(r.skipped))')
    focused = run([sys.executable, '-B', '-c', code % 'test_print_linux_image'], 'focused')
    assert focused == dict(tests=37, failures=0, errors=0, skips=0)
    sys.path.insert(0, str(ROOT))
    from driver_reimplementation.print_linux_image import inspect_arm_load_image, inspect_pinned_fake, REVIEWED_FAKE_DATA, ImageFault
    fixtures = [BASE + '/assessment.json'] + [BASE + '/remote-evidence-reviewed/build-evidence/' + name
                 for name in (*REVIEWED_FAKE_DATA, 'production-build-only/m1136-print-usb')]
    isolated = work / 'isolated'
    for name in ('driver_reimplementation/__init__.py', SOURCES[0], SOURCES[1], *fixtures):
        save(isolated / name, (ROOT / name).read_bytes())
    # Explicit isolated source root; -I ignores incidental PYTHONPATH/cwd import
    # state. -O proves the parser's checks are not removable Python assertions.
    isolated_code = f'import sys;sys.path.insert(0,{str(isolated)!r});' + code % 'test_print_linux_image'
    isolated_result = run([sys.executable, '-I', '-O', '-B', '-c', isolated_code], 'isolated-optimized', cwd=isolated)
    assert isolated_result == focused
    package = run([sys.executable, '-B', '-c', code % 'test_print_pi_v2_bundle'], 'package-boundaries')
    assert package == dict(tests=39, failures=0, errors=0, skips=0)
    samples = {}
    for name in (*REVIEWED_FAKE_DATA, 'production-build-only/m1136-print-usb'):
        data = (ROOT / BASE / 'remote-evidence-reviewed/build-evidence' / name).read_bytes()
        facts = inspect_arm_load_image(data)
        record = {'load_facts': asdict(facts)}
        if name in REVIEWED_FAKE_DATA:
            record['fake_data_facts'] = asdict(inspect_pinned_fake(data))
        else:
            try: inspect_pinned_fake(data)
            except ImageFault as exc: record['fake_classification_refused'] = str(exc)
            else: raise AssertionError('Production data classified as fake')
        samples[name] = record
    save(work / 'image-data-facts.json', (json.dumps(samples, indent=2) + '\n').encode())
    full = run([sys.executable, '-B', ROOT / 'tools/validate_print_parent_rehearsal.py'], 'prior-full-regression')
    assert full['python_tests'] == dict(tests=1147, failures=0, errors=0, skips=0)
    assert full['isolated_sanitized_tests'] == dict(tests=34, failures=0, errors=0, skips=0)
    for name, value in {**protected, **sources}.items(): assert digest(ROOT / name) == value, name
    result = dict(run_directory=str(work.relative_to(ROOT)), scope='local ARM image DATA inspection, no execution authority',
                  focused_tests=focused, isolated_optimized_tests=isolated_result, package_tests=package,
                  prior_full_regression=full,
                  full_regression_validation_sha256=digest(ROOT / full['run_directory'] / 'validation.json'),
                  source_hashes=sources, protected_hashes=protected, commands=commands,
                  image_samples=6, fake_data_pins=5, proper_prefix_checks_per_test_run=39572,
                  new_native_compilation=False, native_sources_changed=False, arm_images_executed=False,
                  pi_contacted=False, production_policy_enabled=False, real_usb_executed=False,
                  services_modified=False, private_documents_read=False, execution_authorization_implemented=False,
                  linux_launcher_implemented=False, dependency_closure_verified=False, running_image_attested=False,
                  new_pi_execution_permission=False,
                  sanitizer_scope='No new sanitizers. Nested unchanged regression reuses prior pinned Mac sanitized fake children.',
                  artifact_hashes={str(p.relative_to(work)): digest(p) for p in sorted(work.rglob('*')) if p.is_file()})
    save(work / 'validation.json', (json.dumps(result, indent=2) + '\n').encode())
    print(json.dumps({k: result[k] for k in ('run_directory', 'focused_tests', 'isolated_optimized_tests', 'package_tests',
                                           'prior_full_regression', 'pi_contacted', 'arm_images_executed')}, indent=2))


if __name__ == '__main__':
    main()
