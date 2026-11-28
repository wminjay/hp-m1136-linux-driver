"""Verify final revision, artifact and packaged-source evidence for this stage."""
from pathlib import Path
import ast
import difflib
import hashlib
import json
import re
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BUILDERS = {'tools/build_wia_com_win32.py', 'tools/build_wia_properties_win32.py', 'tools/build_scan_port_win32.py'}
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
    assert changed == BUILDERS | DOCS, changed
    diffs = ''.join(''.join(difflib.unified_diff((HERE/'before'/n).read_text().splitlines(keepends=True),
                                               (ROOT/n).read_text().splitlines(keepends=True),
                                               fromfile='before/'+n, tofile='current/'+n)) for n in sorted(changed))
    (HERE/'existing-source-changes.diff').write_text(diffs)
    for n in BUILDERS:
        prefix = 'a.clang' if n.endswith('build_scan_port_win32.py') else 'args.clang'
        old_line = "    flags=["+prefix+",'--target='+target,'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding','-fno-builtin','-fno-stack-protector','-fno-ident','-c']\n"
        replacement = ("    # Freestanding disables unwind tables; Windows x64 non-leaf code needs them.\n"
                       "    flags=["+prefix+",'--target='+target,'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding',\n"
                       "           *([] if x86 else ['-fasynchronous-unwind-tables']),\n"
                       "           '-fno-builtin','-fno-stack-protector','-fno-ident','-c']\n")
        old = (HERE/'before'/n).read_text()
        assert old.count(old_line) == 1 and old.replace(old_line, replacement) == (ROOT/n).read_text()
    audit = read(HERE/'audit-result.json')
    assert len(audit['artifacts']) == 12 and audit['x86_unchanged'] == 6
    assert audit['x64_unwind_entries'] == 176 and audit['x64_targets_checked'] == 110
    assert audit['table_covered_targets'] == 66 and audit['leaf_targets'] == 44
    for n, pin in audit['product_source_pins'].items():
        assert sha((ROOT/n).read_bytes()) == before[n] == pin, n
    for r in audit['artifacts']:
        data = (ROOT/r['path']).read_bytes()
        assert len(data) == r['bytes'] and sha(data) == r['sha256'] and r['pe_executions'] == 0
        if r['arch'] == 'x86':
            assert data == (HERE/('baseline-'+r['role']+'-x86')/r['name']).read_bytes()
    coverage = read(HERE/'builder-coverage.json')
    assert len(coverage['builders']) == 5 and coverage['x64_compiles'] == 43
    for r in coverage['builders']:
        assert sha((ROOT/r['builder']).read_bytes()) == r['sha256'] and r['unwind_tables_explicit']
    package = read(HERE/'package-result.json')
    archive = ROOT/package['path']
    assert archive.stat().st_size == package['bytes'] and sha(archive.read_bytes()) == package['sha256']
    pins = read(HERE/'source-pins.json')
    for n, pin in pins.items():
        assert sha((ROOT/n).read_bytes()) == pin
    rebuilt = read(HERE/'source-only-rebuild/result.json')
    assert rebuilt['archive_sha256'] == package['sha256'] and rebuilt['source_files'] == package['source_files'] == 68
    assert len(rebuilt['artifacts']) == 12 and len(rebuilt['commands']) == 7 and rebuilt['source_tests'] == 8
    assert all(c['wait'] == 0 for c in rebuilt['commands']) and all(r['byte_identical'] for r in rebuilt['artifacts'])
    tests = (HERE/'source-only-rebuild/source-tests.stderr').read_text()
    assert 'Ran 8 tests' in tests and tests.rstrip().endswith('OK')
    with zipfile.ZipFile(archive) as z:
        manifest = json.loads(z.read('manifest.json'))
        assert set(z.namelist()) == set(manifest['files']) | {'manifest.json'} and len(z.namelist()) == 89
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
                _, arch, role, filename = name.split('/')
                r = next(r for r in audit['artifacts'] if (r['arch'], r['role'], r['name']) == (arch, role, filename))
                assert sha(data) == r['sha256']
    previous = read(HERE/'previous-source-pins.json')
    stage_files = ('audit.py', 'package.py', 'rebuild.py', 'verify_final.py', 'BUILD.md')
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
    prior_pi = read(ROOT/'analysis/reimplementation/wia-item-actions/pi-validation/20261126-180145-1e2c1f/source-pins.json')
    matching_pi = {n for n, pin in prior_pi.items() if sha((ROOT/n).read_bytes()) == pin}
    assert matching_pi == set(prior_pi)
    result = dict(result='WIA-and-existing-port-x64-unwind-increment-verified',
                  previous_inputs=len(previous), previous_inputs_unchanged=sum(sha((ROOT/n).read_bytes()) == pin for n, pin in previous.items()),
                  before_inputs=len(before), current_inputs_pinned=len(current), changed_builders=3, changed_documents=4,
                  build_product_inputs_unchanged=len(audit['product_source_pins']), prior_pi_inputs_still_matching=len(matching_pi),
                  x86_PEs_byte_identical=6, x64_unwind_entries=176, x64_targets_checked=110,
                  table_covered_targets=66, leaf_targets=44, all_current_x64_builders_checked=5,
                  x64_compile_commands_checked=43, source_files=68, source_tests=8,
                  independent_PE_rebuilds_byte_identical=12, archive_sha256=package['sha256'],
                  report_sha256=sha(report.read_bytes()), pe_executions=0, windows_service_executions=0,
                  new_pi_invocations=0, physical_scan_executed=False, driver_complete=False)
    (HERE/'final-check.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
