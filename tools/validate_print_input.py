#!/usr/bin/env python3
"""PGM/CLI functional increment. Reuse hash-verified references; no device I/O.

Creates a unique run and leaves historical stage JSON and sources unchanged.
No new native/sanitizer build: existing repaired JBIG reference is explicitly
identified. Uses only the published JBIG-KIT example and prior synthetic page.
"""
import ast
import datetime
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

from reimplementation_provenance import digest, originals
from validate_process_provider import no_core

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / 'analysis/reimplementation/print-input'
NEW = ('driver_reimplementation/print_input.py', 'driver_reimplementation/print_export.py',
       'test_print_input.py', 'tools/validate_print_input.py')


def main():
    previous_path = ROOT / 'analysis/reimplementation/print-atmove/validation.json'
    previous = json.loads(previous_path.read_text())
    prior_sources = previous['source_hashes']
    historical = {**previous['historical_validation_hashes'],
                  str(previous_path.relative_to(ROOT)): digest(previous_path)}
    original = originals(ROOT)
    protected = {**prior_sources, **historical, **original}
    for key in ('reference_hashes', 'prior_binary_hashes', 'binary_hashes',
                'reference_object_hashes', 'generated_reference_cpp',
                'prior_reference_build_hashes', 'prior_synthetic_file_hashes', 'synthetic_file_hashes'):
        protected.update(previous[key])
    pgm_spec = ROOT / 'analysis/reference-source/jbigkit-2.2/jbigkit-2.2/pbmtools/pgm.txt'
    public_image = ROOT / 'analysis/reference-source/jbigkit-2.2/jbigkit-2.2/examples/sandra.pgm'
    for path in (pgm_spec, public_image):
        protected[str(path.relative_to(ROOT))] = digest(path)
    for name, expected in protected.items():
        assert digest(ROOT / name) == expected, name

    work = OUT / 'runs' / datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    work.mkdir(parents=True, mode=0o700)
    sources = {**prior_sources, **{name: digest(ROOT / name) for name in NEW}}
    for name in NEW:
        ast.parse((ROOT / name).read_text(), feature_version=(3, 11))
    for name in sources:
        dest = work / 'source-snapshot' / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, dest)

    env = {k: v for k, v in os.environ.items() if not k.startswith('M1136_')}
    env.update(ASAN_OPTIONS='halt_on_error=1:symbolize=0', UBSAN_OPTIONS='halt_on_error=1',
               TSAN_OPTIONS='halt_on_error=1:symbolize=0')
    def stage(name):
        return ROOT / json.loads((ROOT / 'analysis/reimplementation' / name / 'validation.json').read_text())['run_directory']
    adaptive = ROOT / previous['run_directory']
    render_stage = stage('print-render')
    native = stage('usbmon-offline')
    suffix = '.dylib' if platform.system() == 'Darwin' else '.so'
    pyenv = {**env, 'M1136_NATIVE_MEMORY_LIB': str(native / ('libmemory-normal' + suffix)),
             'M1136_USB_SIM_LIB': str(native / ('libsim-normal' + suffix))}
    reference_paths = {
        'M1136_MAPPED_TEST': stage('mapped-owner') / 'mapped-normal',
        'M1136_JBIG_REFERENCE': adaptive / 'repaired-core-reference',
        'M1136_PRINT_JOB_REFERENCE': adaptive / 'at-reference-normal',
        'M1136_RENDER_REFERENCE': render_stage / 'render-reference-normal',
        'M1136_AT_REFERENCE': adaptive / 'at-reference-normal',
    }
    for key, path in reference_paths.items():
        assert digest(path) == protected[str(path.relative_to(ROOT))]
        pyenv[key + '_BIN'] = str(path)
        pyenv[key + '_SHA256'] = digest(path)

    def run(args, name, *, cwd=ROOT, environment=pyenv):
        command = list(map(str, args))
        process = subprocess.run(command, cwd=cwd, env=environment, capture_output=True,
                                 text=True, timeout=240, preexec_fn=no_core)
        (work / name).write_text(json.dumps({'command': command, 'exit': process.returncode}) +
                                '\n--- stderr ---\n' + process.stderr + '\n--- stdout ---\n' + process.stdout)
        assert process.returncode == 0, (name, process.returncode)
        return process

    def runner(names=None, prefix=''):
        load = 'unittest.defaultTestLoader.discover(".", pattern="test_*.py")' if names is None else f'unittest.defaultTestLoader.loadTestsFromNames({names!r})'
        return prefix + 'import unittest,json,sys; s=' + load + '; r=unittest.TextTestRunner(verbosity=2).run(s); print(json.dumps({"tests":r.testsRun,"failures":len(r.failures),"errors":len(r.errors),"skips":len(r.skipped)})); sys.exit(not r.wasSuccessful() or bool(r.skipped))'

    tests = json.loads(run([sys.executable, '-c', runner()], 'python-all.log').stdout)
    assert tests == {'tests': 1016, 'failures': 0, 'errors': 0, 'skips': 0}, tests
    from driver_reimplementation.print_export import RUNTIME, read_regular
    with tempfile.TemporaryDirectory(prefix='m1136-input-isolated-') as temp:
        temp = Path(temp)
        for name in ['driver_reimplementation/' + n for n in RUNTIME] + ['test_print_input.py']:
            dest = temp / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, dest)
        prefix = f'import sys; sys.path.insert(0,{str(temp)!r}); '
        isoenv = {k: v for k, v in pyenv.items() if (not k.startswith('M1136_') or k.startswith('M1136_AT_')) and k not in ('PYTHONHOME', 'PYTHONPATH')}
        isolated = json.loads(run([sys.executable, '-I', '-c', runner(['test_print_input'], prefix)],
                                 'isolated.log', cwd=temp, environment=isoenv).stdout)
        pureenv = {k: v for k, v in isoenv.items() if not k.startswith('M1136_')}
        pure_names = ['test_print_input.' + n for n in ('PgmTests', 'PrepareTests', 'FileTests', 'CliTests')]
        pure = json.loads(run([sys.executable, '-I', '-c', runner(pure_names, prefix)],
                             'isolated-no-native.log', cwd=temp, environment=pureenv).stdout)
        assert isolated == {'tests': 38, 'failures': 0, 'errors': 0, 'skips': 0}
        assert pure == {'tests': 37, 'failures': 0, 'errors': 0, 'skips': 0}

    from driver_reimplementation.print_input import parse_pgm
    from driver_reimplementation.print_render import RenderPlan, render
    from driver_reimplementation.print_zjs import MonoPage, decode_stream
    from driver_reimplementation.print_job import PROLOGUE
    from test_print_render import reference as render_reference
    from test_print_atmove import reference, job_reference

    # Published Sandra is P5/maxval=63, NOT 255. Preserve it, demonstrate the
    # runtime rejection, then explicitly derive a labelled Gray8 test fixture.
    # This is test preparation, never an implicit conversion in the CLI/parser.
    from driver_reimplementation.print_zjs import WireFault
    public_raw = read_regular(public_image)
    prefix = b'P5\n       150\n       179\n63\n'
    assert public_raw.startswith(prefix)
    samples = public_raw[len(prefix):]
    assert len(samples) == 150 * 179 and max(samples) <= 63
    try:
        parse_pgm(public_raw)
    except WireFault:
        pass
    else:
        raise AssertionError('Unconverted maxval=63 must be rejected')
    converted = work / 'sandra.explicit-gray8.pgm'
    gray8 = b'P5\n# Explicit test conversion: round(sample*255/63), not implicit CLI behavior\n150 179\n255\n' + bytes((v * 255 + 31) // 63 for v in samples)
    converted.write_bytes(gray8)
    converted.chmod(0o600)
    retained = work / 'sandra.original-maxval63.pgm'
    retained.write_bytes(public_raw)
    retained.chmod(0o600)
    conversion = {'original': str(public_image.relative_to(ROOT)),
                  'original_sha256': digest(public_image), 'source_maxval': 63,
                  'derived_fixture': str(converted.relative_to(ROOT)),
                  'derived_sha256': digest(converted),
                  'formula': '(sample*255+31)//63', 'original_runtime_rejected': True,
                  'conversion_is_test_fixture_preparation_not_runtime_feature': True}
    cases = []
    # Full-page input is an unchanged synthetic fixture, not an original scan.
    for label, path, angle, mirror, px, py in (
        ('public-example-explicit-gray8', converted, 90, True, 1, 2),
        ('full-synthetic', render_stage / 'gray-to-job/input.synthetic.pgm', 0, False, 0, 0),
    ):
        data = read_regular(path)
        image = parse_pgm(data)
        w, h = image.raster.width, image.raster.height
        cw, ch = (h, w) if angle else (w, h)
        bundle = work / label
        args = [sys.executable, '-m', 'driver_reimplementation.print_export', str(path),
                '--output-dir', str(bundle), '--width', str(cw), '--height', str(ch),
                '--resolution-x', '600', '--resolution-y', '600', '--paper', '9',
                '--source', '7', '--media', '0', '--toner-save', '0', '--codec', 'two-line-at16',
                '--stripe-height', '128', '--method', 'bayer4', '--rotation', str(angle),
                '--phase-x', str(px), '--phase-y', str(py)]
        if mirror:
            args.append('--mirror-x')
        summary = json.loads(run(args, label + '-cli.log', environment=env).stdout)
        assert summary['transport_attempted'] is False
        manifest = json.loads((bundle / 'manifest.json').read_text())
        for name, facts in manifest['files'].items():
            assert digest(bundle / name) == facts['sha256']
            assert (bundle / name).stat().st_size == facts['bytes']
        assert (bundle / 'page-001.input.pgm').read_bytes() == data
        s = MonoPage(cw, ch, 600, 600, 9, 7, 0, 0)
        p = RenderPlan(angle, mirror, 0, 0, 'bayer4', None, px, py)
        own = render(image.raster, s, p, stripe_height=128, codec='two-line-at16')
        oracle = render_reference(reference_paths['M1136_RENDER_REFERENCE'], image.raster, s, p)
        assert own.raster.bitmap == oracle
        encoded = reference(reference_paths['M1136_AT_REFERENCE'], 'E', s.raster_width, ch, 128, oracle)
        job = (bundle / 'offline-only.job').read_bytes()
        assert job == job_reference(reference_paths['M1136_AT_REFERENCE'], (own.raster,))
        chunks = decode_stream(job[len(PROLOGUE):])
        bih = next(c.data for c in chunks if c.kind == 4)
        hid = b''.join(c.data for c in chunks if c.kind == 5)
        body_size = len(encoded) - 20
        assert bih + hid[:body_size] == encoded and hid[body_size:] == b'\0' * ((-body_size) % 16)
        decoded = reference(reference_paths['M1136_AT_REFERENCE'], 'D', s.raster_width, ch, 128, encoded)
        prefix = f'P4\n{s.raster_width} {ch}\n'.encode('ascii')
        assert decoded == oracle
        assert (bundle / 'page-001.rendered.pbm').read_bytes() == prefix + decoded
        if label == 'full-synthetic':
            assert job == (adaptive / 'valid-adaptive/offline-only.job').read_bytes()
        cases.append({'case': label, 'input': str(path.relative_to(ROOT)), 'input_sha256': digest(path),
                      'source_width': w, 'source_height': h, 'raster_width': s.raster_width,
                      'raster_height': ch, 'job_bytes': len(job),
                      'input_retained_exactly': True, 'render_c_model_equal': True,
                      'public_reference_job_equal': True, 'decoded_binary_equal': True,
                      'previous_full_job_equal': True if label == 'full-synthetic' else None})

    for name, expected in {**protected, **sources}.items():
        assert digest(ROOT / name) == expected, name
    result = {
        'time': datetime.datetime.now().astimezone().isoformat(),
        'run_directory': str(work.relative_to(ROOT)),
        'scope': 'P01/P02 partial: strict P5/255 real file input, bounded multi-page CLI and private offline artifacts',
        'python_tests': tests, 'new_python_tests': 38,
        'isolated_python_tests': isolated, 'isolated_no_native_tests': pure,
        'file_to_job_cases': cases, 'public_example_conversion': conversion,
        'first_validation_attempt': 'validation-run-first.log: all 1016 tests passed; direct maxval=63 example rejected as designed; validator fixture preparation corrected, runtime unchanged',
        'source_hashes': sources, 'prior_sources_checked_unchanged': len(prior_sources),
        'original_files_checked_unchanged': len(original),
        'historical_validation_hashes': historical,
        'protected_hashes': protected,
        'run_artifact_hashes': {str(p.relative_to(ROOT)): digest(p) for p in work.rglob('*')
                                if p.is_file() and 'source-snapshot' not in p.parts},
        'first_source_hashes': {str(p.relative_to(ROOT)): digest(p) for p in (OUT / 'source-first').rglob('*') if p.is_file()},
        'first_test_log_sha256': digest(OUT / 'tests-first.log'),
        'reference_repair_inherited': previous['static_findings']['reference_repair'],
        'fresh_native_or_sanitizer_build': False,
        'native_coverage': 'Existing Python integrations reuse verified native binaries; no separate C/sanitizer suite rerun this stage',
        'pi_contacted': False, 'device_access_or_service_changes': False,
        'vendor_dll_or_plugin_executed': False, 'new_downloads': False,
        'original_user_images_read': False, 'independent_print_verified': False,
        'linux_pi_windows_runtime_tested': False,
        'environment': {'system': platform.system(), 'machine': platform.machine(), 'python': platform.python_version()},
    }
    text = json.dumps(result, indent=2) + '\n'
    (work / 'validation.json').write_text(text)
    if not (OUT / 'validation-first.json').exists():
        (OUT / 'validation-first.json').write_text(text)
    (OUT / 'validation.json').write_text(text)
    print(json.dumps({'run_directory': result['run_directory'], 'python_tests': tests,
                      'new_python_tests': 38, 'cases': cases}, indent=2))


if __name__ == '__main__':
    main()
