#!/usr/bin/env python3
"""Mac-only private fake DATA snapshot validation. No Pi/ARM execution/C build."""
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
BASE = 'analysis/reimplementation/print-usb/image-binding/20261114-171703-372326'
BASE_SHA = 'e39f6b2130a562cbdb4fb9173bfe71c0b6cd4f1bfd88a4c6e622ddb2f06fcd30'
VALIDATION_SHA = 'bdf56dc6152ddc94630ba535846e1f5ecdbc85d5cfd1ce6272ac6e61e82925fa'
FIRST = 'analysis/reimplementation/print-usb/image-snapshot/20261114-174133-119067'
REVIEWED = 'analysis/reimplementation/print-usb/image-snapshot/20261114-174533-040318'
STATIC_TEST_FILES = ('source-snapshot/driver_reimplementation/print_image_snapshot.py',
                     'source-snapshot/tools/test_print_image_snapshot.py', 'invocation.json', 'stdout', 'stderr', 'result.json')
FIRST_EXTRAS = ('FAILURE-NOTES.md', 'diagnostic.json', 'diagnostic-fixture/snapshot/backend.data')
FIXTURES = 'analysis/reimplementation/print-usb/pi-v2-build/20261114-052202-412301/remote-evidence-reviewed/build-evidence'
SOURCES = ('driver_reimplementation/print_image_snapshot.py', 'tools/test_print_image_snapshot.py',
           'tools/PRINT-IMAGE-SNAPSHOT-OFFLINE.md', 'tools/validate_print_image_snapshot.py')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open('xb') as f: f.write(data)


def main():
    os.umask(0o077); resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    assert platform.system() == 'Darwin', 'This is local Mac validation, not a Pi execution tool'
    assert digest(ROOT / BASE / 'assessment.json') == BASE_SHA
    assert digest(ROOT / BASE / 'validation.json') == VALIDATION_SHA
    assessment = json.loads((ROOT / BASE / 'assessment.json').read_text())
    prior = json.loads((ROOT / BASE / 'validation.json').read_text())
    protected = {**prior['protected_hashes'], **prior['source_hashes'],
                 BASE + '/assessment.json': BASE_SHA, BASE + '/validation.json': VALIDATION_SHA}
    protected.update({BASE + '/' + name: value for name, value in assessment['artifact_hashes'].items()})
    protected.update(assessment['outer_logs'])
    # Explicit closed input files only; never sweep an outer wrapper's open logs.
    for directory, names in ((FIRST, STATIC_TEST_FILES + FIRST_EXTRAS), (REVIEWED, STATIC_TEST_FILES)):
        for name in names: protected[directory + '/' + name] = digest(ROOT / directory / name)
    for name, value in protected.items(): assert digest(ROOT / name) == value, name
    sources = {name: digest(ROOT / name) for name in SOURCES}
    work = ROOT / 'analysis/reimplementation/print-usb/image-snapshot' / datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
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
        try:
            p = subprocess.run(args, cwd=cwd, env=environment, capture_output=True, timeout=360)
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
            's=unittest.defaultTestLoader.loadTestsFromName("test_print_image_snapshot");'
            'r=unittest.TextTestRunner(verbosity=2).run(s);'
            'print(json.dumps(dict(tests=r.testsRun,failures=len(r.failures),errors=len(r.errors),skips=len(r.skipped))));'
            'sys.exit(not r.wasSuccessful() or bool(r.skipped))')
    focused = run([sys.executable, '-B', '-c', code], 'focused')
    assert focused == dict(tests=36, failures=0, errors=0, skips=0)
    sys.path.insert(0, str(ROOT))
    from driver_reimplementation.print_linux_image import REVIEWED_FAKE_DATA
    from driver_reimplementation.print_image_snapshot import PrivateFakeSnapshot, SnapshotFault
    isolated = work / 'isolated'
    for name in ('driver_reimplementation/__init__.py', 'driver_reimplementation/print_linux_image.py',
                 'driver_reimplementation/print_image_binding.py', SOURCES[0], SOURCES[1],
                 *(FIXTURES + '/' + n for n in (*REVIEWED_FAKE_DATA, 'production-build-only/m1136-print-usb'))):
        save(isolated / name, (ROOT / name).read_bytes())
    optimized = run([sys.executable, '-I', '-O', '-B', '-c', f'import sys;sys.path.insert(0,{str(isolated)!r});' + code],
                    'isolated-optimized', cwd=isolated)
    assert optimized == focused
    data = (ROOT / FIXTURES / 'fake-cli').read_bytes()
    samples = {}
    for case in ('complete', 'startup-sync-failure', 'partial-write', 'final-sync-failure',
                 'uncertain-writer-close', 'uncertain-final-close'):
        anchor = work / 'examples' / case / 'anchor'; anchor.mkdir(mode=0o700, parents=True)
        parent = os.open(anchor, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        obj = PrivateFakeSnapshot(parent, 'snapshot'); trace = []; sync_calls = []; write_calls = []; close_calls = []
        real_sync, real_write, real_close = os.fsync, os.write, os.close
        def sync(fd):
            sync_calls.append(fd)
            if case == 'startup-sync-failure' and len(sync_calls) == 1: raise OSError('injected startup sync failure')
            real_sync(fd)
            if case == 'final-sync-failure' and len(sync_calls) == 5: raise OSError('injected final sync return loss')
        def write(fd, content):
            write_calls.append(len(content))
            if case == 'partial-write': real_write(fd, content[:7]); raise OSError('injected write return loss')
            return real_write(fd, content)
        def close(fd):
            close_calls.append(fd); real_close(fd)
            if case == 'uncertain-writer-close' and obj._writer is not None and fd == obj._writer.number:
                raise OSError('injected writer close return loss')
            if case == 'uncertain-final-close' and obj._root is not None and fd == obj._root.number:
                raise OSError('injected creator close return loss')
        try:
            with patch.object(os, 'fsync', side_effect=sync), patch.object(os, 'write', side_effect=write), \
                 patch.object(os, 'close', side_effect=close):
                try:
                    trace.append(asdict(obj.prepare(data)))
                    assert case in ('complete', 'uncertain-final-close')
                    trace.append(asdict(obj.check()))
                except SnapshotFault:
                    assert case not in ('complete', 'uncertain-final-close')
                    trace.append(asdict(obj.status()))
                trace.append(asdict(obj.close()))
                count = len(close_calls); obj.close(); assert len(close_calls) == count
            leaf = anchor / 'snapshot/backend.data'
            before = leaf.read_bytes() if leaf.exists() else None
            repeat = PrivateFakeSnapshot(parent, 'snapshot')
            try:
                try: repeat.prepare(data)
                except SnapshotFault: pass
                else: raise AssertionError('Existing snapshot name reused')
                assert not repeat.status().readback_observed
            finally: repeat.close()
            assert (leaf.read_bytes() if leaf.exists() else None) == before
            assert all(not r['execution_authorized'] and not r['power_loss_durability_proven'] for r in trace)
            samples[case] = dict(trace=trace, fsync_calls=len(sync_calls), write_calls=len(write_calls),
                                 close_calls=len(close_calls), same_name_refused_without_changes=True,
                                 file_bytes=None if before is None else len(before),
                                 file_sha256=None if before is None else hashlib.sha256(before).hexdigest(),
                                 file_mode=None if before is None else leaf.stat().st_mode & 0o777,
                                 scope='Independent nonsensitive DATA fixture, not a retry of any printer transaction')
        finally:
            obj.close(); os.close(parent)
    save(work / 'snapshot-examples.json', (json.dumps(samples, indent=2) + '\n').encode())
    regression = run([sys.executable, '-B', ROOT / 'tools/validate_print_image_binding.py'], 'prior-inclusive-regression')
    assert regression['focused_tests'] == dict(tests=36, failures=0, errors=0, skips=0)
    assert regression['isolated_optimized_tests'] == regression['focused_tests']
    old_image = regression['prior_inclusive_regression']
    assert old_image['focused_tests'] == dict(tests=37, failures=0, errors=0, skips=0)
    assert old_image['package_tests'] == dict(tests=39, failures=0, errors=0, skips=0)
    assert old_image['prior_full_regression']['python_tests'] == dict(tests=1147, failures=0, errors=0, skips=0)
    for name, value in {**protected, **sources}.items(): assert digest(ROOT / name) == value, name
    result = dict(run_directory=str(work.relative_to(ROOT)), scope='Local non-executable fake DATA snapshot creation and binding',
                  focused_tests=focused, isolated_optimized_tests=optimized, prior_inclusive_regression=regression,
                  prior_validation_sha256=digest(ROOT / regression['run_directory'] / 'validation.json'),
                  source_hashes=sources, protected_hashes=protected, commands=commands, retained_examples=6,
                  first_failure_preserved=True, arm_images_executed=False, pi_contacted=False, new_native_compilation=False,
                  native_sources_changed=False, prior_binding_or_parser_changed=False,
                  production_policy_enabled=False, real_usb_executed=False, services_modified=False, private_documents_read=False,
                  executable_snapshot_created=False, linux_fd_exec_implemented=False, public_descriptor_handoff=False,
                  trusted_fixed_root_or_authorization_implemented=False, registry_wide_seal_implemented=False,
                  running_image_attested=False, dependency_closure_verified=False, power_loss_durability_proven=False,
                  platform_scope='Darwin only; directory link-accounting models and Python3.11 syntax are not Pi execution',
                  sanitizer_scope='No new sanitizer builds; nested old regression uses fixed prior Mac fake children',
                  artifact_hashes={str(p.relative_to(work)): digest(p) for p in sorted(work.rglob('*')) if p.is_file()})
    save(work / 'validation.json', (json.dumps(result, indent=2) + '\n').encode())
    print(json.dumps({k: result[k] for k in ('run_directory', 'focused_tests', 'isolated_optimized_tests',
                                           'prior_inclusive_regression', 'pi_contacted', 'arm_images_executed')}, indent=2))


if __name__ == '__main__': main()
