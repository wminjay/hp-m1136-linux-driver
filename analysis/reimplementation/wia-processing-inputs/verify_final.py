"""Verify the parameter compatibility revision and its source/target evidence."""
from pathlib import Path
import ast
import difflib
import hashlib
import json
import re
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CHANGED = {'driver_reimplementation/native/wia_acquire.c', 'test_wia_acquire.c', 'test_wia_acquire.py',
           'test_wia_acquire_fixture.c', 'test_wia_com.c', 'tools/wia_com_pi_validate.py', 'tools/wia_com_pi_validate_remote.py'}
DOCS = {'GOAL.md', 'driver_reimplementation/README.md', 'driver_reimplementation/native/README.md',
        'analysis/full-driver/REIMPLEMENTATION-MATRIX.md'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_text())


def main():
    before = read(HERE/'before-source-pins.json')
    for n, pin in before.items():
        assert sha((HERE/'before'/n).read_bytes()) == pin
    changed = {n for n, pin in before.items() if sha((ROOT/n).read_bytes()) != pin}
    assert changed == CHANGED | DOCS, changed
    diff = ''.join(''.join(difflib.unified_diff((HERE/'before'/n).read_text().splitlines(keepends=True),
                                              (ROOT/n).read_text().splitlines(keepends=True),
                                              fromfile='before/'+n, tofile='current/'+n)) for n in sorted(changed))
    (HERE/'existing-source-changes.diff').write_text(diff)
    name = 'driver_reimplementation/native/wia_acquire.c'
    old_guard = '    if(i==7 || values[1]!=dpi || values[7] || values[8])return WQ_NOTIMPL;\n'
    new_guard = ('    if(i==7 || values[1]!=dpi)return WQ_NOTIMPL;\n'
                 '    /* The original reads nine properties but copies only the first seven\n'
                 '       into its acquisition configuration. Brightness/contrast do not alter\n'
                 "       this layer's request or pixels; their nonzero values must not reject\n"
                 '       acquisition. This does not implement an image adjustment filter. */\n')
    old = (HERE/'before'/name).read_text()
    assert old.count(old_guard) == 1 and old.replace(old_guard, new_guard) == (ROOT/name).read_text()
    host = read(HERE/'host-result.json')
    assert host['wait'] == 0 and 'Ran 8 tests' in host['stderr'] and host['stderr'].rstrip().endswith('OK')
    assert host['stream_scenarios'] == 96 and host['decoded_outputs'] == 46
    pi = read(HERE/'pi-summary.json')
    assert pi['ssh_wait'] == 0 and pi['commands'] == 125 and pi['stream_scenarios'] == 96 and pi['decoded_outputs'] == 46
    assert pi['decoded_bmp'] == 26 and pi['decoded_raw'] == 20 and pi['source_files'] == 54
    assert pi['root_invocations'] == 0 and not pi['usb_opened'] and not pi['services_modified'] and pi['real_file_deletions'] == 0
    directory = ROOT/pi['evidence']
    receipt = read(directory/'ssh-result.json')
    for n in ('ssh.stdout', 'ssh.stderr'):
        data = (directory/n).read_bytes()
        assert receipt[n] == dict(bytes=len(data), sha256=sha(data))
    remote = read(directory/'ssh.stdout')
    assert all(c['wait'] == 0 for c in remote['commands']) and len(remote['commands']) == 125
    for n, pin in remote['source_pins'].items():
        assert sha((ROOT/n).read_bytes()) == pin
    assert (directory/'remote.py').read_bytes().endswith((ROOT/'tools/wia_com_pi_validate_remote.py').read_bytes())
    original = read(HERE/'original-copy-evidence.json')
    assert len(original) == 2
    for r in original:
        assert sha((ROOT/r['path']).read_bytes()) == r['sha256'] and r['copied_variant_indices'] == list(range(7))
        assert len(r['copied_value_offsets']) == 7 and len(r['brightness_contrast_value_offsets']) == 2
    registration = read(HERE/'filter-registration.json')
    assert sha((ROOT/registration['path']).read_bytes()) == registration['sha256'] and registration['filter_dll'] == 'HPImgFlt.dll'
    audit = read(HERE/'windows-audit.json')
    assert len(audit['artifacts']) == 4 and audit['x64_unwind_entries'] == 141 and audit['x64_targets_checked'] == 88
    for r in audit['artifacts']:
        data = (HERE/('windows-'+r['arch'])/r['name']).read_bytes()
        assert len(data) == r['bytes'] and sha(data) == r['sha256']
    package = read(HERE/'package-result.json')
    archive = ROOT/package['path']
    assert archive.stat().st_size == package['bytes'] and sha(archive.read_bytes()) == package['sha256']
    pins = read(HERE/'source-pins.json')
    for n, pin in pins.items():
        assert sha((ROOT/n).read_bytes()) == pin
    rebuilt = read(HERE/'source-only-rebuild/result.json')
    assert rebuilt['archive_sha256'] == package['sha256'] and rebuilt['source_files'] == package['source_files'] == 62
    assert len(rebuilt['artifacts']) == 4 and all(r['byte_identical'] for r in rebuilt['artifacts'])
    assert len(rebuilt['commands']) == 2 and all(c['wait'] == 0 for c in rebuilt['commands'])
    with zipfile.ZipFile(archive) as z:
        manifest = json.loads(z.read('manifest.json'))
        assert set(z.namelist()) == set(manifest['files']) | {'manifest.json'} and len(z.namelist()) == 76
        assert not manifest['image_adjustment_filter_implemented'] and manifest['pe_executions'] == 0
        for name, fact in manifest['files'].items():
            data = z.read(name)
            assert len(data) == fact['bytes'] and sha(data) == fact['sha256']
            if name.startswith('source/'):
                if name == 'source/BUILD.md':
                    path = HERE/'BUILD.md'
                elif name == 'source/GPL-2.0.txt':
                    path = ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt'
                else:
                    path = ROOT/name[7:]
                assert data == path.read_bytes(), name
            elif name.startswith('windows/'):
                _, arch, filename = name.split('/')
                assert data == (HERE/('windows-'+arch)/filename).read_bytes()
    stage_files = ('extract_evidence.py', 'audit_windows.py', 'package.py', 'rebuild.py', 'verify_final.py', 'BUILD.md')
    names = set(before) | set(pins) | {str((HERE/n).relative_to(ROOT)) for n in stage_files}
    current = {n: sha((ROOT/n).read_bytes()) for n in sorted(names)}
    for n in current:
        if n.endswith('.py'):
            ast.parse((ROOT/n).read_bytes())
    (HERE/'current-source-pins.json').write_text(json.dumps(current, indent=2)+'\n')
    report = HERE/'REPORT.md'
    for link in re.findall(r'\]\(([^)]+)\)', report.read_text()):
        if '://' not in link and link != 'final-check.json':
            assert (HERE/link).exists(), link
    result = dict(result='WIA-acquisition-processing-input-compatibility-increment-verified',
                  previous_inputs=len(before), previous_inputs_unchanged=len(before)-len(changed),
                  current_inputs_pinned=len(current), existing_code_test_tool_inputs_changed=7, existing_documents_changed=4,
                  runtime_C_files_changed=1, host_checks=8, pi_commands=125, pi_source_files=54,
                  stream_scenarios=96, independent_image_decodes=46, bmp_decodes=26, raw_decodes=20,
                  nonzero_output_files_byte_identical_to_zero_baseline=7, COM_tone_pairs_checked=3,
                  original_architectures_checked=2, separate_original_filter_registration_confirmed=True,
                  x64_unwind_entries=141, x64_code_targets_checked=88,
                  source_files=62, independent_PE_rebuilds_byte_identical=4, archive_sha256=package['sha256'],
                  report_sha256=sha(report.read_bytes()), image_adjustment_filter_implemented=False,
                  pe_executions=0, physical_scan_executed=False, real_file_deletions=0, driver_complete=False)
    (HERE/'final-check.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
