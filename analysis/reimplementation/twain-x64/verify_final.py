"""Verify the stage's input, test, archive and independent-build evidence."""
from pathlib import Path
import ast
import difflib
import hashlib
import json
import re
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CODE_CHANGES = {'driver_reimplementation/native/twain_core.h', 'driver_reimplementation/native/twain_win32.c',
                'driver_reimplementation/native/twain_file_win32.h', 'tools/build_twain_win32.py',
                'tools/build_capture_win32.py', 'test_capture_win32.c', 'test_twain_windows.c'}
DOCS = {'GOAL.md', 'driver_reimplementation/README.md', 'driver_reimplementation/native/README.md',
        'analysis/full-driver/REIMPLEMENTATION-MATRIX.md'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_text())


def main():
    before = read(HERE/'before-source-pins.json')
    for name, pin in before.items():
        assert sha((HERE/'before'/name).read_bytes()) == pin
    changed = {n for n, pin in before.items() if sha((ROOT/n).read_bytes()) != pin}
    assert changed == CODE_CHANGES | DOCS, changed
    diff = ''.join(''.join(difflib.unified_diff((HERE/'before'/n).read_text().splitlines(keepends=True),
                                              (ROOT/n).read_text().splitlines(keepends=True),
                                              fromfile='before/'+n, tofile='current/'+n)) for n in sorted(changed))
    (HERE/'existing-source-changes.diff').write_text(diff)
    previous = read(HERE/'previous-source-pins.json')
    previous_changed = {n for n, pin in previous.items() if sha((ROOT/n).read_bytes()) != pin}
    assert previous_changed == (CODE_CHANGES | DOCS) & set(previous)
    host = read(HERE/'host-tests.json')
    coordinate = read(HERE/'coordinate-tests.json')
    assert host['wait'] == coordinate['wait'] == 0
    assert 'Ran 12 tests' in host['stderr'] and host['stderr'].rstrip().endswith('OK')
    assert 'Ran 3 tests' in coordinate['stderr'] and coordinate['stderr'].rstrip().endswith('OK')
    oracle = read(HERE/'header-oracle/result.json')
    assert oracle['public_structures'] == 14 and oracle['layout_assertions_per_arch'] == 143
    assert all(c['wait'] == 0 for c in oracle['commands']) and oracle['pe_executions'] == 0
    pi = read(HERE/'pi-summary.json')
    assert pi['commands'] == 37 and pi['ssh_wait'] == 0 and pi['pointer_bytes'] == 4
    assert pi['root_invocations'] == 0 and not pi['usb_opened'] and not pi['services_modified']
    evidence = ROOT/pi['evidence']
    receipt = read(evidence/'ssh-result.json')
    for name in ('ssh.stdout', 'ssh.stderr'):
        data = (evidence/name).read_bytes()
        assert receipt[name] == dict(bytes=len(data), sha256=sha(data))
    remote = read(evidence/'ssh.stdout')
    assert all(c['wait'] == 0 for c in remote['commands'])
    for name, pin in remote['source_pins'].items():
        assert sha((ROOT/name).read_bytes()) == pin
    package = read(HERE/'package-result.json')
    archive = ROOT/package['path']
    assert archive.stat().st_size == package['bytes'] and sha(archive.read_bytes()) == package['sha256']
    pins = read(HERE/'source-pins.json')
    for name, pin in pins.items():
        assert sha((ROOT/name).read_bytes()) == pin
    audit = read(HERE/'pe-audit-final.json')
    assert len(audit) == 6 and [r['unwind_entries'] for r in audit[3:]] == [14, 3, 41]
    for r in audit:
        data = (ROOT/r['path']).read_bytes()
        assert len(data) == r['bytes'] and sha(data) == r['sha256'] and r['pe_executions'] == 0
    rebuilt = read(HERE/'source-only-rebuild/result.json')
    assert rebuilt['archive_sha256'] == package['sha256'] and len(rebuilt['artifacts']) == 6
    assert rebuilt['source_files'] == package['source_files'] == 47
    assert all(c['wait'] == 0 for c in rebuilt['commands']) and all(r['byte_identical'] for r in rebuilt['artifacts'])
    with zipfile.ZipFile(archive) as z:
        manifest = json.loads(z.read('manifest.json'))
        assert set(z.namelist()) == set(manifest['files']) | {'manifest.json'} and len(z.namelist()) == 64
        for name, fact in manifest['files'].items():
            data = z.read(name)
            assert len(data) == fact['bytes'] and sha(data) == fact['sha256']
            if name.startswith('source/'):
                if name == 'source/BUILD.md':
                    current = HERE/'BUILD.md'
                elif name == 'source/GPL-2.0.txt':
                    current = ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt'
                else:
                    current = ROOT/name[7:]
                assert data == current.read_bytes(), name
            elif name.startswith('windows/'):
                arch, filename = name.split('/')[1:]
                r = next(r for r in audit if r['arch'] == arch and Path(r['path']).name == filename)
                assert sha(data) == r['sha256']
    stage_files = ('audit_pe.py', 'make_package.py', 'rebuild_package.py', 'verify_final.py', 'BUILD.md')
    current_names = set(before) | set(pins) | {str((HERE/n).relative_to(ROOT)) for n in stage_files}
    current = {n: sha((ROOT/n).read_bytes()) for n in sorted(current_names)}
    for n in current:
        if n.endswith('.py'):
            ast.parse((ROOT/n).read_bytes())
    (HERE/'current-source-pins.json').write_text(json.dumps(current, indent=2)+'\n')
    report = HERE/'REPORT.md'
    links = re.findall(r'\]\(([^)]+)\)', report.read_text())
    for link in links:
        if '://' not in link and link != 'final-check.json':
            assert (HERE/link).exists(), link
    result = dict(result='twain-x86-x64-build-and-ABI-increment-verified',
                  previous_inputs=len(previous), previous_inputs_unchanged=len(previous)-len(previous_changed),
                  before_inputs=len(before), existing_code_or_comment_files_changed=len(CODE_CHANGES),
                  existing_documents_changed=len(DOCS), current_inputs_pinned=len(current),
                  host_checks=15, pi_commands=37, pi_bound_scenarios=14, pi_file_scenarios=15,
                  public_structures=14, layout_assertions_per_arch=143,
                  x64_unwind_entries=[14, 3, 41], x86_baseline_byte_identical=3,
                  packaged_source_files=47, packaged_PE_files=6, independent_PE_rebuilds_byte_identical=6,
                  archive_sha256=package['sha256'], report_sha256=sha(report.read_bytes()),
                  pe_executions=0, physical_scan_executed=False, usb_opened=False,
                  services_modified=False, driver_complete=False)
    (HERE/'final-check.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
