#!/usr/bin/env python3
"""Offline PRINT transaction validation, preserving all prior evidence.

No native compilation, real libusb, Pi contact, source downloads or documents.
Reuses hash-verified prior local fake/model binaries for existing regressions;
new code is Python/file-I/O only, NOT sanitizer-covered or native-CLI wired.
"""
import ast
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
sys.path.insert(0, str(ROOT))
BASE = ROOT / 'analysis/reimplementation/print-usb/pi-build/20261112-172452-b2e84d/local-fix/full-regression/validation.json'
BASE_HASH = 'e060f8774dfc03b2c2f08326341460a3eaee192fbe2ea3fb9e7a0c1f0d310e26'
NEW = ('driver_reimplementation/print_transaction.py', 'test_print_transaction.py',
       'tools/validate_print_transaction.py')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open('xb') as stream:
        stream.write(data)


def child_limits():
    os.umask(0o022)  # Historical tests have explicit 0755 negative fixtures.
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def main():
    os.umask(0o077)
    assert digest(BASE) == BASE_HASH
    prior = json.loads(BASE.read_text())
    assert platform.system() == prior['environment']['system']
    assert platform.machine() == prior['environment']['machine']
    protected = {**prior['protected_hashes'], **prior['source_hashes'],
                 **prior['binary_hashes'], str(BASE.relative_to(ROOT)): BASE_HASH}
    for name, expected in protected.items():
        assert digest(ROOT / name) == expected, name
    assert all(str(p.relative_to(ROOT)) in protected or p.name == 'test_print_transaction.py'
               for p in ROOT.glob('test_*.py')), 'Unreviewed discovery input'
    sources = {name: digest(ROOT / name) for name in NEW}
    work = ROOT / 'analysis/reimplementation/print-usb/transaction-core' / datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    work.mkdir(mode=0o700, parents=True)
    for name in NEW:
        ast.parse((ROOT / name).read_text(), feature_version=(3, 11))
        save(work / 'source-snapshot' / name, (ROOT / name).read_bytes())
    env = {k: v for k, v in os.environ.items()
           if not k.startswith('M1136_') and k not in ('PYTHONHOME', 'PYTHONPATH')}
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    def stage(name):
        return ROOT / json.loads((ROOT / 'analysis/reimplementation' / name / 'validation.json').read_text())['run_directory']
    adaptive, old_native = stage('print-atmove'), stage('usbmon-offline')
    suffix = '.dylib' if platform.system() == 'Darwin' else '.so'
    for key, name in (('M1136_NATIVE_MEMORY_LIB', 'libmemory-normal'), ('M1136_USB_SIM_LIB', 'libsim-normal')):
        path = old_native / (name + suffix)
        assert digest(path) == protected[str(path.relative_to(ROOT))]
        env[key] = str(path)
    previous_run = ROOT / prior['run_directory']
    binaries = {
        'M1136_MAPPED_TEST': stage('mapped-owner') / 'mapped-normal',
        'M1136_JBIG_REFERENCE': adaptive / 'repaired-core-reference',
        'M1136_PRINT_JOB_REFERENCE': adaptive / 'at-reference-normal',
        'M1136_RENDER_REFERENCE': stage('print-render') / 'render-reference-normal',
        'M1136_AT_REFERENCE': adaptive / 'at-reference-normal',
        'M1136_PRINT_USB_TEST': previous_run / 'print-usb-normal',
        'M1136_PRINT_USB_CLI': previous_run / 'print-usb-cli-test',
        'M1136_PRINT_USB_GUARD': previous_run / 'print-usb-cli-platform-guard',
    }
    for key, path in binaries.items():
        expected = protected[str(path.relative_to(ROOT))]
        assert digest(path) == expected
        env[key + '_BIN'], env[key + '_SHA256'] = str(path), expected
    commands = []
    def run(command, label, cwd=ROOT, environment=env):
        process = subprocess.run(command, cwd=cwd, env=environment, capture_output=True,
                                 timeout=240, preexec_fn=child_limits)
        commands.append({'argv': list(map(str, command)), 'cwd': str(cwd), 'exit': process.returncode})
        save(work / (label + '.stdout'), process.stdout)
        save(work / (label + '.stderr'), process.stderr)
        save(work / (label + '.command.json'), (json.dumps(commands[-1], indent=2) + '\n').encode())
        assert process.returncode == 0, ('Preserved failure; no automatic rerun', work, label)
        return json.loads(process.stdout)
    runner = ('import unittest,json,sys; s=unittest.defaultTestLoader.%s; '
              'r=unittest.TextTestRunner(verbosity=2).run(s); '
              'print(json.dumps(dict(tests=r.testsRun,failures=len(r.failures),errors=len(r.errors),skips=len(r.skipped)))); '
              'sys.exit(not r.wasSuccessful() or bool(r.skipped))')
    full = run([sys.executable, '-B', '-c', runner % 'discover(".",pattern="test_*.py")'], 'full-regression')
    assert full == dict(tests=1076, failures=0, errors=0, skips=0), full

    from driver_reimplementation.print_export import RUNTIME
    isolated_root = work / 'isolated-package'
    for name in ['driver_reimplementation/' + n for n in RUNTIME] + list(NEW[:2]):
        save(isolated_root / name, (ROOT / name).read_bytes())
    isolated_env = {k: v for k, v in env.items() if not k.startswith('M1136_')}
    code = f'import sys;sys.path.insert(0,{str(isolated_root)!r});' + runner % 'loadTestsFromName("test_print_transaction")'
    isolated = run([sys.executable, '-I', '-B', '-c', code], 'isolated', isolated_root, isolated_env)
    assert isolated == dict(tests=48, failures=0, errors=0, skips=0)

    from driver_reimplementation import print_transaction as tx
    fixture = ROOT / 'analysis/reimplementation/print-input/runs/20261109-170518-288152/full-synthetic'
    assert digest(fixture / 'offline-only.job') == '30fa9475c3911332069d6b6c20bfc509ee0523aead2da8b6ead5347131561b47'
    # This retained fixture is the previously approved synthetic build input,
    # never a scan/copy document. Snapshot pin facts, without copying images.
    # Manifest pin comes from the preserved print-input validation record;
    # do not manufacture a review pin by hashing the candidate being loaded.
    pins = dict(manifest_sha256='2a715d9f3e850947e612180409abda7eed8ab1fe0a9a9e99ef2707f63f353c66',
                job_sha256='30fa9475c3911332069d6b6c20bfc509ee0523aead2da8b6ead5347131561b47', job_bytes=56455)
    fd = os.open(fixture, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        verified = tx.load_verified_job(fd, **pins)
    finally:
        os.close(fd)
    registry = work / 'offline-demo-registry'
    registry.mkdir(mode=0o700)
    directory = os.open(registry, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    examples = {}
    try:
        for label in ('complete-model', 'missing-bulk-return'):
            journal = tx.AttemptJournal(verified, approval_id='SYNTHETIC-' + label,
                                       target_sha256=hashlib.sha256(b'TEST-M1136/ports-1.2').hexdigest(),
                                       backend_sha256=sources['tools/validate_print_transaction.py'])
            try:
                journal.create(directory)
                journal.start()
                for operation in ('initialize', 'open', 'claim'):
                    journal.begin(operation)
                    journal.returned(0)
                memory_hash = hashlib.sha256()
                offset, calls = 0, 0
                for offset in range(0, len(verified.data), 8192):
                    chunk = verified.data[offset:offset+8192]
                    journal.begin('bulk', offset=offset, length=len(chunk))
                    # ONLY a memory digest, not a native/fake-libusb call.
                    memory_hash.update(chunk)
                    calls += 1
                    if label == 'missing-bulk-return':
                        break
                    journal.returned(0, count=len(chunk))
                if label == 'complete-model':
                    assert memory_hash.hexdigest() == pins['job_sha256']
                    for operation in tx.CLEANUP:
                        journal.begin(operation)
                        journal.returned(0 if operation == 'release' else None)
                    journal.finish()
            finally:
                journal.close()
            inspection = tx.inspect_journal((registry / journal.name).read_bytes())
            assert inspection['file_consistent'] == (label == 'complete-model')
            assert not inspection['safe_to_retry'] and not inspection['device_print_verified']
            examples[label] = {'memory_only_calls': calls, 'status': journal.status(),
                               'inspection': inspection, 'journal': journal.name}
    finally:
        os.close(directory)
    save(work / 'synthetic-examples.json', (json.dumps({'fixture_pins': pins, 'examples': examples}, indent=2) + '\n').encode())
    for name, expected in {**protected, **sources}.items():
        assert digest(ROOT / name) == expected, name
    result = {'created': datetime.datetime.now().astimezone().isoformat(),
              'run_directory': str(work.relative_to(ROOT)), 'python_tests': full,
              'isolated_tests': isolated, 'new_test_methods': 48,
              'scope': 'Python approval-byte checks + offline rehearsal journal, NOT native integration',
              'source_hashes': sources, 'protected_hashes': protected,
              'commands': commands, 'synthetic_examples': examples,
              'native_sources_changed': False, 'native_compilation': False,
              'fresh_sanitizers': False, 'old_hash_verified_fake_binaries_reused': True,
              'native_cli_transaction_integration': False, 'production_journal_enabled': False,
              'pi_contacted': False, 'real_usb_executed': False, 'service_changes': False,
              'private_documents_read': False, 'paper_output_verified': False,
              'artifact_hashes': {str(p.relative_to(work)): digest(p) for p in sorted(work.rglob('*')) if p.is_file()}}
    save(work / 'validation.json', (json.dumps(result, indent=2) + '\n').encode())
    print(json.dumps({'run_directory': result['run_directory'], 'python_tests': full,
                      'isolated_tests': isolated, 'native_cli_integrated': False}, indent=2))


if __name__ == '__main__':
    main()
