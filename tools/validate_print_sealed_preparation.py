#!/usr/bin/env python3
"""Mac-only sealed DATA preparation validation; no launcher/Pi/ARM/C build."""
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
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
BASE = 'analysis/reimplementation/print-usb/image-snapshot/20261114-175237-851528'
BASE_SHA = '166d2371292e6601e3f98b30988b6544fba46e1845fbafbf999eb601cb33889c'
VALIDATION_SHA = '16aa30aa5fd576698533272cb1058482ccbb234d58b467983f757e135ba713f7'
INITIAL = 'analysis/reimplementation/print-usb/sealed-preparation/20261114-182030-050711'
INITIAL_FILES = ('source-snapshot/driver_reimplementation/print_sealed_preparation.py',
                 'source-snapshot/tools/test_print_sealed_preparation.py', 'invocation.json', 'stdout', 'stderr', 'result.json')
FIXTURES = 'analysis/reimplementation/print-usb/pi-v2-build/20261114-052202-412301/remote-evidence-reviewed/build-evidence'
SOURCES = ('driver_reimplementation/print_sealed_preparation.py', 'tools/test_print_sealed_preparation.py',
           'tools/PRINT-SEALED-PREPARATION-OFFLINE.md', 'tools/validate_print_sealed_preparation.py')


def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open('xb') as f: f.write(data)


def main():
    os.umask(0o077); resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    assert platform.system() == 'Darwin', 'Local Mac validation only; not a Pi execution tool'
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
    work = ROOT / 'analysis/reimplementation/print-usb/sealed-preparation' / datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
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
        try: p = subprocess.run(args, cwd=cwd, env=environment, capture_output=True, timeout=420)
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
            's=unittest.defaultTestLoader.loadTestsFromName("test_print_sealed_preparation");'
            'r=unittest.TextTestRunner(verbosity=2).run(s);'
            'print(json.dumps(dict(tests=r.testsRun,failures=len(r.failures),errors=len(r.errors),skips=len(r.skipped))));'
            'sys.exit(not r.wasSuccessful() or bool(r.skipped))')
    focused = run([sys.executable, '-B', '-c', code], 'focused')
    assert focused == dict(tests=32, failures=0, errors=0, skips=0)
    sys.path.insert(0, str(ROOT))
    from driver_reimplementation.print_linux_image import REVIEWED_FAKE_DATA
    from driver_reimplementation.print_sealed_preparation import SealedFakePreparation, PreparationFault, SEAL
    from driver_reimplementation.print_image_snapshot import PrivateFakeSnapshot
    isolated = work / 'isolated'
    for name in ('driver_reimplementation/__init__.py', 'driver_reimplementation/print_linux_image.py',
                 'driver_reimplementation/print_image_binding.py', 'driver_reimplementation/print_image_snapshot.py',
                 SOURCES[0], SOURCES[1],
                 *(FIXTURES + '/' + n for n in (*REVIEWED_FAKE_DATA, 'production-build-only/m1136-print-usb'))):
        save(isolated / name, (ROOT / name).read_bytes())
    optimized = run([sys.executable, '-I', '-O', '-B', '-c', f'import sys;sys.path.insert(0,{str(isolated)!r});' + code],
                    'isolated-optimized', cwd=isolated)
    assert optimized == focused
    data = (ROOT / FIXTURES / 'fake-cli').read_bytes(); samples = {}
    for case in ('complete', 'partial-seal-write', 'seal-root-sync-loss', 'invalid-image',
                 'lost-snapshot-return', 'uncertain-seal-close'):
        anchor = work / 'examples' / case / 'anchor'; anchor.mkdir(mode=0o700, parents=True)
        parent = os.open(anchor, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        identity = os.fstat(parent); expected = (identity.st_dev, identity.st_ino)
        obj = SealedFakePreparation(parent, expected_root=expected, attempt_id='a'*64, directory_name='image')
        sync_calls = []; close_calls = []; write_calls = []
        real_sync, real_write, real_close, real_prepare = os.fsync, os.write, os.close, PrivateFakeSnapshot.prepare
        def sync(fd):
            sync_calls.append(fd); real_sync(fd)
            if case == 'seal-root-sync-loss' and len(sync_calls) == 2: raise OSError('injected seal sync return loss')
        def write(fd, content):
            write_calls.append(fd)
            if case == 'partial-seal-write' and fd == obj._fd:
                real_write(fd, content[:7]); raise OSError('injected seal write return loss')
            return real_write(fd, content)
        def close(fd):
            close_calls.append(fd); real_close(fd)
            if case == 'uncertain-seal-close' and fd == obj._fd: raise OSError('injected seal close return loss')
        def prepare(child, content):
            result = real_prepare(child, content)
            if case == 'lost-snapshot-return': raise OSError('injected snapshot return loss')
            return result
        try:
            with patch.object(os, 'fsync', side_effect=sync), patch.object(os, 'write', side_effect=write), \
                 patch.object(os, 'close', side_effect=close), patch.object(PrivateFakeSnapshot, 'prepare', prepare):
                try: result = obj.run(b'unreviewed' if case == 'invalid-image' else data)
                except PreparationFault: result = obj.status()
                assert result.preparation_completed == (case == 'complete')
                assert result.failed == (case != 'complete')
                count = len(close_calls); obj.close(); assert len(close_calls) == count
            before = (anchor / SEAL).read_bytes()
            second = SealedFakePreparation(parent, expected_root=expected, attempt_id='b'*64, directory_name='different')
            try:
                try: second.run(data)
                except PreparationFault: pass
                else: raise AssertionError('Root reused under different ID/name')
                assert not second.status().snapshot_call_started
            finally: second.close()
            assert (anchor / SEAL).read_bytes() == before and not (anchor / 'different').exists()
            samples[case] = dict(result=asdict(result), seal_bytes=len(before), seal_sha256=hashlib.sha256(before).hexdigest(),
                                 fsync_calls=len(sync_calls), write_calls=len(write_calls), close_calls=len(close_calls),
                                 different_id_and_name_blocked=True, original_seal_unchanged=True,
                                 scope='Independent DATA-only fixture, not an unknown printer transaction retry')
        finally: obj.close(); os.close(parent)
    save(work / 'preparation-examples.json', (json.dumps(samples, indent=2) + '\n').encode())
    regression = run([sys.executable, '-B', ROOT / 'tools/validate_print_image_snapshot.py'], 'prior-inclusive-regression')
    assert regression['focused_tests'] == dict(tests=36, failures=0, errors=0, skips=0)
    assert regression['isolated_optimized_tests'] == regression['focused_tests']
    binding = regression['prior_inclusive_regression']; image = binding['prior_inclusive_regression']
    assert binding['focused_tests'] == dict(tests=36, failures=0, errors=0, skips=0)
    assert image['focused_tests'] == dict(tests=37, failures=0, errors=0, skips=0)
    assert image['package_tests'] == dict(tests=39, failures=0, errors=0, skips=0)
    assert image['prior_full_regression']['python_tests'] == dict(tests=1147, failures=0, errors=0, skips=0)
    for name, value in {**protected, **sources}.items(): assert digest(ROOT / name) == value, name
    result = dict(run_directory=str(work.relative_to(ROOT)), scope='Root-local permanent seal before fake DATA preparation only',
                  focused_tests=focused, isolated_optimized_tests=optimized, prior_inclusive_regression=regression,
                  prior_validation_sha256=digest(ROOT / regression['run_directory'] / 'validation.json'),
                  source_hashes=sources, protected_hashes=protected, commands=commands, retained_examples=6,
                  cooperative_same_root_cross_id_and_name_exclusion_tested=True, two_python_process_race_tested=True,
                  intent_only_not_persistent_outcome_journal=True, old_parent_shared_name_not_format=True,
                  trusted_fixed_root_or_genuine_authorization_implemented=False, system_global_admission_implemented=False,
                  arm_images_executed=False, pi_contacted=False, new_native_compilation=False,
                  native_sources_or_prior_modules_changed=False, production_policy_enabled=False,
                  real_usb_executed=False, services_modified=False, private_documents_read=False,
                  executable_snapshot_created=False, linux_fd_exec_or_launcher_implemented=False, public_descriptor_handoff=False,
                  running_image_attested=False, dependency_closure_verified=False, power_loss_durability_proven=False,
                  platform_scope='Darwin only; Python3.11 syntax is not Pi runtime evidence',
                  sanitizer_scope='No new sanitizer builds; nested regression uses fixed previous Mac fake children',
                  artifact_hashes={str(p.relative_to(work)): digest(p) for p in sorted(work.rglob('*')) if p.is_file()})
    save(work / 'validation.json', (json.dumps(result, indent=2) + '\n').encode())
    print(json.dumps({k: result[k] for k in ('run_directory', 'focused_tests', 'isolated_optimized_tests',
                                           'prior_inclusive_regression', 'pi_contacted', 'arm_images_executed')}, indent=2))


if __name__ == '__main__': main()
