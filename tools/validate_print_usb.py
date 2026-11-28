#!/usr/bin/env python3
"""Native Linux binding validation on FAKE libusb; never link/run real libusb.

Unique run, preserved prior sources/evidence, fresh normal and ASan+UBSan C
builds, CLI/guard integration, full Python regression and isolated new tests.
"""
import ast
import datetime
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

from reimplementation_provenance import digest
from validate_process_provider import no_core
from inspect_print_usb import inspect, ALLOWED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / 'analysis/reimplementation/print-usb'
NEW = ['driver_reimplementation/native/' + name for name in
       ('print_usb_linux.h', 'print_usb_linux.c', 'print_usb_main.c')]
NEW += ['tools/' + name for name in ('print_usb_fake.h', 'print_usb_fake.c',
        'build_print_usb.sh', 'inspect_print_usb.py', 'validate_print_usb.py')]
NEW += ['test_print_usb_linux.c', 'test_print_usb_linux.py']


def main():
    previous_path = ROOT / 'analysis/reimplementation/print-input/validation.json'
    previous = json.loads(previous_path.read_text())
    prior = previous['source_hashes']
    protected = {**previous['protected_hashes'], **prior,
                 str(previous_path.relative_to(ROOT)): digest(previous_path)}
    contract = inspect()
    protected.update(contract['reference_hashes'])
    header = 'analysis/reference-source/libusb-1.0.26/libusb/libusb.h'
    protected[header] = digest(ROOT / header)
    for name, expected in protected.items():
        assert digest(ROOT / name) == expected, name
    work = OUT / 'runs' / datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    work.mkdir(parents=True)
    sources = {**prior, **{name: digest(ROOT / name) for name in NEW}}
    for name in sources:
        dest = work / 'source-snapshot' / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, dest)
        if name in NEW and name.endswith('.py'):
            ast.parse((ROOT / name).read_text(), feature_version=(3, 11))
    (work / 'static-evidence.json').write_text(json.dumps(contract, indent=2) + '\n')
    env = {k: v for k, v in os.environ.items() if not k.startswith('M1136_')}
    env.update(ASAN_OPTIONS='halt_on_error=1:symbolize=0', UBSAN_OPTIONS='halt_on_error=1',
               TSAN_OPTIONS='halt_on_error=1:symbolize=0')
    def run(args, name, *, environment=env, cwd=ROOT, required=True):
        command = list(map(str, args))
        process = subprocess.run(command, env=environment, cwd=cwd, capture_output=True,
                                 text=True, timeout=240, preexec_fn=no_core)
        (work / name).write_text(json.dumps({'command': command, 'exit': process.returncode}) +
                                '\n--- stderr ---\n' + process.stderr + '\n--- stdout ---\n' + process.stdout)
        if required:
            assert process.returncode == 0, (name, process.returncode)
        return process
    native = ROOT / 'driver_reimplementation/native'
    base = ['/usr/bin/clang', '-std=c11', '-D_POSIX_C_SOURCE=200809L', '-Wall', '-Wextra', '-Werror',
            '-I' + str(ROOT / Path(header).parent), '-I' + str(native), '-I' + str(ROOT / 'tools')]
    backend = native / 'print_usb_linux.c'
    fake = ROOT / 'tools/print_usb_fake.c'
    fixture = ROOT / previous['run_directory'] / 'full-synthetic/offline-only.job'
    expected_fixture_hash = previous['run_artifact_hashes'][str(fixture.relative_to(ROOT))]
    assert digest(fixture) == expected_fixture_hash
    protected[str(fixture.relative_to(ROOT))] = expected_fixture_hash
    programs = {}
    native_results = {}
    compiler = run(['/usr/bin/clang', '--version'], 'compiler-version.log').stdout
    for mode, flags in (('normal', ['-O2']), ('asan_ubsan', ['-O1', '-g', '-fsanitize=address,undefined', '-fno-omit-frame-pointer'])):
        binary = work / ('print-usb-' + mode)
        run(base + ['-DPU_OFFLINE_TEST', *flags, backend, fake, ROOT / 'test_print_usb_linux.c', '-o', binary], 'compile-' + mode + '.log')
        result = json.loads(run([binary, fixture], 'native-' + mode + '.log').stdout)
        assert result == {'native_cases': 64, 'fixture_bytes_compared': fixture.stat().st_size,
                          'live_resources': 0, 'fake_usb': True}
        native_results[mode] = result
        programs[mode] = binary
    for label, defines in (('cli-test', ['-DPU_OFFLINE_TEST']), ('cli-platform-guard', [])):
        binary = work / ('print-usb-' + label)
        run(base + [*defines, '-O2', backend, fake, native / 'print_usb_main.c', '-o', binary], 'compile-' + label + '.log')
        programs[label] = binary
    # Actual binding object references exactly the reviewed APIs. No real library
    # is needed or executed; fake symbols are supplied ONLY to test executables.
    obj = work / 'production-binding.o'
    run(base + ['-O2', '-c', backend, '-o', obj], 'compile-production-object.log')
    # Darwin optimizes out live code after the early platform return. Compile a
    # test-platform object too to audit all outbound symbols without running it.
    audit_obj = work / 'binding-audit.o'
    run(base + ['-DPU_OFFLINE_TEST', '-O2', '-c', backend, '-o', audit_obj], 'compile-audit-object.log')
    symbols = run(['/usr/bin/nm', '-u', audit_obj], 'undefined-symbols.log').stdout
    found = set(re.findall(r'\b_?(libusb_[a-z_]+)\b', symbols))
    assert found == ALLOWED, found ^ ALLOWED
    run(['/bin/sh', '-n', ROOT / 'tools/build_print_usb.sh'], 'builder-syntax.log')
    if platform.system() != 'Linux':
        rejected = run(['/bin/sh', ROOT / 'tools/build_print_usb.sh', work / 'must-not-build'], 'builder-platform-refusal.log', required=False)
        assert rejected.returncode != 0 and not (work / 'must-not-build').exists()
    # Existing intentional sanitizer faults are hash-checked positive controls.
    controls = {}
    bridge_record = json.loads((ROOT / 'analysis/reimplementation/usb-bridge/validation.json').read_text())
    at_record = json.loads((ROOT / 'analysis/reimplementation/print-atmove/validation.json').read_text())
    for name, diagnostic in (('asan', 'heap-use-after-free'), ('ubsan', 'signed integer overflow')):
        path = ROOT / bridge_record['run_directory'] / ('expected-' + name)
        expected = at_record['sanitizer_controls'][name]['binary_sha256']
        assert digest(path) == expected
        protected[str(path.relative_to(ROOT))] = expected
        p = run([path], 'positive-control-' + name + '.log', required=False)
        assert p.returncode != 0 and diagnostic in p.stderr
        controls[name] = {'path': str(path.relative_to(ROOT)), 'sha256': digest(path), 'exit': p.returncode, 'diagnostic': diagnostic}

    def stage(name):
        return ROOT / json.loads((ROOT / 'analysis/reimplementation' / name / 'validation.json').read_text())['run_directory']
    adaptive = stage('print-atmove')
    old_native = stage('usbmon-offline')
    suffix = '.dylib' if platform.system() == 'Darwin' else '.so'
    pyenv = {**env, 'M1136_NATIVE_MEMORY_LIB': str(old_native / ('libmemory-normal' + suffix)),
             'M1136_USB_SIM_LIB': str(old_native / ('libsim-normal' + suffix))}
    paths = {
        'M1136_MAPPED_TEST': stage('mapped-owner') / 'mapped-normal',
        'M1136_JBIG_REFERENCE': adaptive / 'repaired-core-reference',
        'M1136_PRINT_JOB_REFERENCE': adaptive / 'at-reference-normal',
        'M1136_RENDER_REFERENCE': stage('print-render') / 'render-reference-normal',
        'M1136_AT_REFERENCE': adaptive / 'at-reference-normal',
        'M1136_PRINT_USB_TEST': programs['normal'],
        'M1136_PRINT_USB_CLI': programs['cli-test'],
        'M1136_PRINT_USB_GUARD': programs['cli-platform-guard'],
    }
    for key, path in paths.items():
        if not key.startswith('M1136_PRINT_USB_'):
            assert digest(path) == protected[str(path.relative_to(ROOT))]
        pyenv[key + '_BIN'] = str(path)
        pyenv[key + '_SHA256'] = digest(path)
    def runner(names=None, prefix=''):
        load = 'unittest.defaultTestLoader.discover(".", pattern="test_*.py")' if names is None else f'unittest.defaultTestLoader.loadTestsFromNames({names!r})'
        return prefix + 'import unittest,json,sys; s=' + load + '; r=unittest.TextTestRunner(verbosity=2).run(s); print(json.dumps({"tests":r.testsRun,"failures":len(r.failures),"errors":len(r.errors),"skips":len(r.skipped)})); sys.exit(not r.wasSuccessful() or bool(r.skipped))'
    tests = json.loads(run([sys.executable, '-c', runner()], 'python-all.log', environment=pyenv).stdout)
    assert tests == {'tests': 1028, 'failures': 0, 'errors': 0, 'skips': 0}, tests
    from driver_reimplementation.print_export import RUNTIME
    with tempfile.TemporaryDirectory(prefix='m1136-print-usb-isolated-') as temp:
        temp = Path(temp)
        for name in ['driver_reimplementation/' + n for n in RUNTIME] + ['test_print_usb_linux.py']:
            target = temp / name; target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, target)
        isoenv = {k: v for k, v in pyenv.items() if (not k.startswith('M1136_') or k.startswith('M1136_PRINT_USB_')) and k not in ('PYTHONHOME', 'PYTHONPATH')}
        prefix = f'import sys;sys.path.insert(0,{str(temp)!r});'
        isolated = json.loads(run([sys.executable, '-I', '-c', runner(['test_print_usb_linux'], prefix)],
                                 'isolated.log', cwd=temp, environment=isoenv).stdout)
        assert isolated == {'tests': 12, 'failures': 0, 'errors': 0, 'skips': 0}
    for name, expected in {**protected, **sources}.items():
        assert digest(ROOT / name) == expected, name
    result = {
        'time': datetime.datetime.now().astimezone().isoformat(), 'run_directory': str(work.relative_to(ROOT)),
        'scope': 'P04/U01 partial: real Linux libusb API binding + dedicated CLI, tested ONLY with fake library symbols',
        'python_tests': tests, 'new_python_tests': 12, 'isolated_python_tests': isolated,
        'native_results': native_results, 'native_tests_use_fake_libusb': True,
        'source_hashes': sources, 'prior_sources_checked_unchanged': len(prior),
        'protected_hashes': protected, 'static_evidence': contract, 'sanitizer_controls': controls,
        'binary_hashes': {str(p.relative_to(ROOT)): digest(p) for p in programs.values()},
        'run_artifact_hashes': {str(p.relative_to(ROOT)): digest(p) for p in work.rglob('*')
                                if p.is_file() and 'source-snapshot' not in p.parts},
        'development_hashes': {str(p.relative_to(ROOT)): digest(p) for p in OUT.rglob('*')
                               if p.is_file() and ('source-first' in p.relative_to(OUT).parts or
                                   p.parent == OUT and p.name in ('compile-first.log', 'compile-reviewed.log',
                                       'tests-reviewed.log', 'compile-cli-first.log', 'compile-cli-reviewed.log'))},
        'fresh_sanitizers': 'ASan+UBSan on C backend and fake provider, NOT real libusb/kernel/CPython',
        'real_libusb_linked_or_executed': False, 'linux_pi_runtime_tested': False,
        'pi_contacted': False, 'device_access_or_service_changes': False,
        'new_downloads': False, 'original_user_images_read': False, 'independent_print_verified': False,
        'environment': {'system': platform.system(), 'machine': platform.machine(),
                        'python': platform.python_version(), 'compiler': compiler},
    }
    text = json.dumps(result, indent=2) + '\n'
    (work / 'validation.json').write_text(text)
    if not (OUT / 'validation-first.json').exists():
        (OUT / 'validation-first.json').write_text(text)
    (OUT / 'validation.json').write_text(text)
    print(json.dumps({'run_directory': result['run_directory'], 'python_tests': tests,
                      'native_results': native_results, 'real_libusb_executed': False}, indent=2))


if __name__ == '__main__':
    main()
