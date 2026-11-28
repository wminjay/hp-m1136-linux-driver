"""Audit this preparation stage and existing Pi evidence without operating a VM/USB."""
from pathlib import Path
import hashlib
import json
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
LIVE = HERE.parent / 'status-ews-live'
DOCS = {'GOAL.md', 'driver_reimplementation/README.md',
        'analysis/full-driver/REIMPLEMENTATION-MATRIX.md'}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')


def check_file(path, pin):
    assert path.is_file(), str(path)
    assert path.stat().st_size == pin['bytes'], str(path)
    assert digest(path) == pin['sha256'], str(path)


def source_path(name):
    candidates = [ROOT/name, ROOT/'driver_reimplementation/native'/name]
    matches = [p for p in candidates if p.is_file()]
    assert len(matches) == 1, (name, matches)
    return matches[0]


def commands_ok(rows):
    for row in rows:
        key = 'wait' if 'wait' in row else 'returncode'
        assert row[key] == 0, row


def main():
    previous = read(HERE.parent/'ews-kernel/current-source-pins.json')
    assert len(previous) == 469
    changed = {name for name, pin in previous.items() if digest(ROOT/name) != pin}
    assert changed == DOCS, changed
    for stage in (HERE, LIVE):
        assert set(read(stage/'baseline.json')['planned_changes']) == DOCS
        for name in DOCS:
            assert digest(stage/'before'/name) == previous[name], name

    # Record existing loader inputs omitted from the preceding stage's scope.
    # This is newly indexed input coverage, not newly authored production code.
    inputs = set(previous)
    inputs.update({
        'tools/build_loader_win32.py', 'tools/build_loader_windows_fixture.py',
        'tools/verify_loader_native_pe.py', 'tools/generate_loader_native.py',
        'driver_reimplementation/data/loader_manifest.json',
        'driver_reimplementation/data/loader_unload_manifest.json',
        'test_loader_windows.c', 'test_loader_windows_fixture.c',
    })
    result = read(HERE/'build-probe-results.json')
    assert result['planned'] == result['completed'] == len(result['commands']) == 40
    failed = [row for row in result['commands'] if row['wait'] != 0]
    assert len(failed) == 1 and failed[0]['label'] == 'loader-x86'
    for row in result['commands']:
        for stream in ('stdout', 'stderr'):
            assert digest(HERE/'builds'/(row['label']+'.'+stream)) == row[stream+'_sha256']
    retry = read(HERE/'build-probe-retry.json')
    assert retry['wait'] == 0 and retry['argv'][1:3] == ['-m', 'tools.build_loader_win32']
    for stream in ('stdout', 'stderr'):
        assert digest(HERE/('loader-retry.'+stream)) == retry[stream+'_sha256']

    builds = sorted((HERE/'builds').glob('*/build-result.json'))
    assert len(builds) == 40
    source_checks = command_checks = 0
    for manifest in builds:
        built = read(manifest)
        commands_ok(built['commands'])
        command_checks += len(built['commands'])
        for name, pin in built['sources'].items():
            source = source_path(name)
            assert digest(source) == pin, str(source)
            assert digest(manifest.parent/name) == pin, str(manifest.parent/name)
            inputs.add(str(source.relative_to(ROOT)))
            source_checks += 1
        for name, pin in built.get('artifacts', {}).items():
            check_file(manifest.parent/name, pin)

    fixture_dir = HERE/'loader-fixture'
    fixture = read(fixture_dir/'fixture-result.json')
    assert fixture['fixture_dlls'] == 38 and fixture['pe_executions'] == 0
    assert not fixture['fixture_sdk_algorithms'] and not fixture['windows_runtime_verified']
    commands_ok(fixture['commands'])
    for name, pin in fixture['artifacts'].items():
        check_file(fixture_dir/name, pin)
    for name in ('test_loader_windows.c', 'test_loader_windows_fixture.c'):
        assert digest(fixture_dir/name) == digest(ROOT/name)
    loader = read(HERE/'builds/loader-x86/build-result.json')
    assert digest(fixture_dir/'m1136_loader_compat.dll') == loader['dll_sha256']

    media = ROOT/'toolchain/windows-driver-lab/probe-media-v2'
    media_inputs = read(HERE/'probe-media-v2-inputs.json')
    assert len(media_inputs) == 120
    assert {str(p.relative_to(media)) for p in media.rglob('*') if p.is_file()} == set(media_inputs)
    for name, pin in media_inputs.items():
        check_file(media/name, pin)
    manifest = read(HERE/'probe-media-manifest.json')
    assert read(media/'tests-manifest.json') == manifest
    assert len(manifest['cases']) == 37
    assert len({case['label'] for case in manifest['cases']}) == 37
    pe_count = 0
    for case in manifest['cases']:
        source = fixture_dir if case['label'] == 'loader-fixture-x86' else HERE/'builds'/case['label']
        names = {pin['name'] for pin in case['files']}
        assert case['exe'] in names
        for pin in case['files']:
            path = media/'tests'/case['label']/pin['name']
            check_file(path, pin)
            assert path.read_bytes() == (source/pin['name']).read_bytes()
            raw = path.read_bytes()
            assert raw[:2] == b'MZ'
            offset = struct.unpack_from('<I', raw, 60)[0]
            assert raw[offset:offset+4] == b'PE\0\0'
            expected = 0x8664 if case['label'].endswith('-x64') else 0x14c
            assert struct.unpack_from('<H', raw, offset+4)[0] == expected
            pe_count += 1
    assert pe_count == 112
    image = read(HERE/'probe-media-v2-image.json')
    check_file(ROOT/image['path'], image)
    serial = read(HERE/'serial-receipt.json')
    check_file(HERE/'serial.raw', serial)
    assert serial['bytes'] == 0 and serial['reason'] == 'stopped'

    # This subordinate verifier reads collected material only; it sends no USB.
    checked = subprocess.run([sys.executable, str(LIVE/'verify.py')],
                             capture_output=True, text=True, check=True)
    live = json.loads(checked.stdout)
    assert live['result'] == 'PASS-native-EWS-normal-fixed-GET-and-known-cleanup'
    assert live['original_units_restored'] == 4 and not live['driver_complete']
    current = {name: digest(ROOT/name) for name in sorted(inputs)}
    for stage in (HERE, LIVE):
        write(stage/'current-source-pins.json', current)
    report = dict(
        result='PASS-evidence-and-preparation-audit-NOT-full-driver-acceptance',
        previous_inputs=469, previous_inputs_unchanged=466,
        modified_inputs=sorted(DOCS), newly_indexed_existing_inputs=sorted(inputs-set(previous)),
        production_sources_authored_this_stage=0, current_inputs=len(current),
        Windows_build_groups=40, original_invocation_failures=1,
        successful_module_retries=1, build_commands_checked=command_checks,
        source_copy_hash_checks=source_checks, queued_probe_entries=37,
        queued_runtime_PE_files=pe_count, queued_media_files=len(media_inputs),
        verified_Windows_probe_results=0,
        initial_two_automatic_probes_actual_execution='unknown',
        Windows_EWS_kernel_loads=0, passive_serial_capture_bytes=serial['bytes'],
        native_EWS_fixed_GET=live['result'], native_EWS_restored_units=4,
        pending_user_answers=['non-sensitive-scan-page-present', 'force-stop-owned-Windows-lab'],
        driver_complete=False,
    )
    for stage in (HERE, LIVE):
        write(stage/'final-check.json', report)
        pins = {str(p.relative_to(stage)): dict(bytes=p.stat().st_size, sha256=digest(p))
                for p in sorted(stage.rglob('*'))
                if p.is_file() and '__pycache__' not in p.parts and p.name != 'evidence-pins.json'}
        write(stage/'evidence-pins.json', pins)
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
