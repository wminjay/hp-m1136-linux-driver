#!/usr/bin/env python3
"""Mac-only offline DATA-fd binding validation; no Pi/ARM/native build/USB."""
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
BASE = 'analysis/reimplementation/print-usb/linux-image/20261114-074322-736491'
BASE_SHA = '133f16e598da58e343ffd8ab2ce78cba396b8299a55b21f75c364a6f668fb425'
VALIDATION_SHA = '8c67bfd362616d1921438d9f609c472e9a8e67f23dd1d64542dc092f34a627ab'
INITIAL = 'analysis/reimplementation/print-usb/image-binding/20261114-171144-747712'
INITIAL_INPUTS = ('source-snapshot/driver_reimplementation/print_image_binding.py',
                  'source-snapshot/tools/test_print_image_binding.py', 'invocation.json', 'stdout', 'stderr', 'result.json')
FIXTURES = 'analysis/reimplementation/print-usb/pi-v2-build/20261114-052202-412301/remote-evidence-reviewed/build-evidence'
SOURCES = ('driver_reimplementation/print_image_binding.py', 'tools/test_print_image_binding.py',
           'tools/PRINT-IMAGE-BINDING-OFFLINE.md', 'tools/validate_print_image_binding.py')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open('xb') as f: f.write(data)


def main():
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    assert platform.system() == 'Darwin', 'Local Mac regression only; not a Pi execution tool'
    assert digest(ROOT / BASE / 'assessment.json') == BASE_SHA
    assert digest(ROOT / BASE / 'validation.json') == VALIDATION_SHA
    assessment = json.loads((ROOT / BASE / 'assessment.json').read_text())
    prior = json.loads((ROOT / BASE / 'validation.json').read_text())
    protected = {**prior['protected_hashes'], **prior['source_hashes'],
                 BASE + '/assessment.json': BASE_SHA, BASE + '/validation.json': VALIDATION_SHA}
    protected.update({BASE + '/' + name: value for name, value in assessment['artifact_hashes'].items()})
    protected.update(assessment['outer_logs']); protected.update(assessment['initial_outer_logs_after_close'])
    for name in INITIAL_INPUTS: protected[INITIAL + '/' + name] = digest(ROOT / INITIAL / name)
    for name, value in protected.items(): assert digest(ROOT / name) == value, name
    sources = {name: digest(ROOT / name) for name in SOURCES}
    work = ROOT / 'analysis/reimplementation/print-usb/image-binding' / datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    work.mkdir(mode=0o700, parents=True)
    for name in SOURCES:
        if name.endswith('.py'): ast.parse((ROOT / name).read_text(), feature_version=(3, 11))
        save(work / 'source-snapshot' / name, (ROOT / name).read_bytes())
    env = {k: v for k, v in os.environ.items() if not k.startswith(('M1136_', 'PYTHON', 'LD_', 'DYLD_'))}
    env.update(PATH='/usr/bin:/bin', LANG='C', LC_ALL='C', PYTHONDONTWRITEBYTECODE='1', TMPDIR=str(work))
    commands = []

    def run(args, label, cwd=ROOT):
        args = list(map(str, args)); assert args[0] == sys.executable
        record = dict(command=args, cwd=str(cwd), state='starting')
        save(work / (label + '.invocation.json'), (json.dumps(record, indent=2) + '\n').encode())
        try:
            p = subprocess.run(args, cwd=cwd, env=env, capture_output=True, timeout=360)
        except BaseException as exc:
            record.update(state='unknown', error_category=type(exc).__name__)
            save(work / (label + '.result.json'), (json.dumps(record, indent=2) + '\n').encode())
            for suffix, data in (('stdout', getattr(exc, 'stdout', None)), ('stderr', getattr(exc, 'stderr', None))):
                if type(data) is bytes: save(work / (label + '.' + suffix), data)
            raise
        record.update(state='returned', exit=p.returncode); commands.append(record)
        save(work / (label + '.stdout'), p.stdout); save(work / (label + '.stderr'), p.stderr)
        save(work / (label + '.result.json'), (json.dumps(record, indent=2) + '\n').encode())
        assert p.returncode == 0, ('Failure retained; no automatic retry', work, label)
        return json.loads(p.stdout)

    code = ('import sys,unittest,json;sys.path.insert(0,"tools");'
            's=unittest.defaultTestLoader.loadTestsFromName("test_print_image_binding");'
            'r=unittest.TextTestRunner(verbosity=2).run(s);'
            'print(json.dumps(dict(tests=r.testsRun,failures=len(r.failures),errors=len(r.errors),skips=len(r.skipped))));'
            'sys.exit(not r.wasSuccessful() or bool(r.skipped))')
    focused = run([sys.executable, '-B', '-c', code], 'focused')
    assert focused == dict(tests=36, failures=0, errors=0, skips=0)
    sys.path.insert(0, str(ROOT))
    from driver_reimplementation.print_linux_image import REVIEWED_FAKE_DATA
    from driver_reimplementation.print_image_binding import FakeImageBinding, BindingFault
    isolated = work / 'isolated'
    names = (*REVIEWED_FAKE_DATA, 'production-build-only/m1136-print-usb')
    for name in ('driver_reimplementation/__init__.py', 'driver_reimplementation/print_linux_image.py',
                 SOURCES[0], SOURCES[1], *(FIXTURES + '/' + n for n in names)):
        save(isolated / name, (ROOT / name).read_bytes())
    iso = run([sys.executable, '-I', '-O', '-B', '-c', f'import sys;sys.path.insert(0,{str(isolated)!r});' + code],
              'isolated-optimized', cwd=isolated)
    assert iso == focused
    # Retained nonsensitive local DATA examples; no executable permission or launch.
    samples = {}
    for case in ('complete', 'changed-after-open', 'production-data-refused', 'uncertain-close'):
        anchor = work / 'examples' / case / 'anchor'; directory = anchor / 'image'
        directory.mkdir(mode=0o700, parents=True)
        source = 'production-build-only/m1136-print-usb' if case == 'production-data-refused' else 'fake-cli'
        data = (ROOT / FIXTURES / source).read_bytes()
        save(directory / 'backend.data', data)
        parent = os.open(anchor, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        s = directory.stat(); obj = FakeImageBinding(parent, 'image', expected_directory=(s.st_dev, s.st_ino))
        trace = []
        try:
            if case == 'production-data-refused':
                try: obj.acquire()
                except BindingFault: pass
                else: raise AssertionError('Production data admitted')
                trace.append(asdict(obj.status()))
            else:
                trace.append(asdict(obj.acquire()))
                if case == 'complete': trace.append(asdict(obj.check()))
                if case == 'changed-after-open':
                    changed = bytearray(data); changed[-1] ^= 1
                    (directory / 'backend.data').write_bytes(changed)
                    try: obj.check()
                    except BindingFault: pass
                    else: raise AssertionError('Changed data retained')
                    trace.append(asdict(obj.status()))
                if case == 'uncertain-close':
                    original = os.close; image_fd = obj._image.number; calls = []
                    def close(fd):
                        calls.append(fd); original(fd)
                        if fd == image_fd: raise OSError('injected lost close receipt')
                    with patch.object(os, 'close', side_effect=close):
                        trace.append(asdict(obj.close())); obj.close()
                    assert len(calls) == 2 and obj.status().close_uncertain
            trace.append(asdict(obj.close()))
            assert all(not x['execution_authorized'] and not x['executable_fd_bound'] for x in trace)
            samples[case] = trace
        finally:
            obj.close(); os.close(parent)
    save(work / 'binding-examples.json', (json.dumps(samples, indent=2) + '\n').encode())
    regression = run([sys.executable, '-B', ROOT / 'tools/validate_print_linux_image.py'], 'prior-inclusive-regression')
    assert regression['focused_tests'] == dict(tests=37, failures=0, errors=0, skips=0)
    assert regression['isolated_optimized_tests'] == regression['focused_tests']
    assert regression['package_tests'] == dict(tests=39, failures=0, errors=0, skips=0)
    assert regression['prior_full_regression']['python_tests'] == dict(tests=1147, failures=0, errors=0, skips=0)
    for name, value in {**protected, **sources}.items(): assert digest(ROOT / name) == value, name
    result = dict(run_directory=str(work.relative_to(ROOT)), scope='local POSIX fake DATA descriptor binding; not exec',
                  focused_tests=focused, isolated_optimized_tests=iso, prior_inclusive_regression=regression,
                  prior_validation_sha256=digest(ROOT / regression['run_directory'] / 'validation.json'),
                  source_hashes=sources, protected_hashes=protected, commands=commands, retained_examples=4,
                  arm_images_executed=False, pi_contacted=False, new_native_compilation=False,
                  native_sources_changed=False, prior_image_parser_changed=False,
                  production_policy_enabled=False, real_usb_executed=False, services_modified=False,
                  private_documents_read=False, linux_fd_exec_implemented=False, public_descriptor_handoff=False,
                  trusted_fixed_root_implemented=False, execution_authorization_implemented=False,
                  dependency_closure_verified=False, running_image_attested=False,
                  platform_scope='New component tested on Darwin only; Python3.11 syntax check is not Pi runtime evidence',
                  sanitizer_scope='No new sanitizer builds; nested existing regression uses fixed prior Mac fake children',
                  artifact_hashes={str(p.relative_to(work)): digest(p) for p in sorted(work.rglob('*')) if p.is_file()})
    save(work / 'validation.json', (json.dumps(result, indent=2) + '\n').encode())
    print(json.dumps({k: result[k] for k in ('run_directory', 'focused_tests', 'isolated_optimized_tests',
                                           'prior_inclusive_regression', 'pi_contacted', 'arm_images_executed')}, indent=2))


if __name__ == '__main__': main()
