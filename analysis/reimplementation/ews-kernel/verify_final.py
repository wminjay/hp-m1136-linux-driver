"""Verify this incremental candidate delivery; no Windows/Pi/USB execution."""
from pathlib import Path
import hashlib
import json
import plistlib
import sys
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
from audit_kernel import audit


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def main():
    baseline = read(HERE / 'baseline.json')
    old = read(HERE.parent / 'status-ews-channel/current-source-pins.json')
    assert len(old) == baseline['previous_inputs'] == 464
    changed = [n for n, pin in old.items() if sha(ROOT / n) != pin]
    assert set(changed) == set(baseline['planned_changes']) and len(changed) == 3
    for n in changed:
        assert sha(HERE / 'before' / n) == old[n]
    added = ['driver_reimplementation/kernel/' + n for n in
             ('ews.c', 'm1136ews.inf', 'README.md', 'LICENSE')]
    added += ['tools/build_ews_kernel.py']
    assert not set(added).intersection(old)
    current = {n: sha(ROOT / n) for n in (*old, *added)}
    assert len(current) == 469
    a, b = audit(HERE / 'build-x64-final'), audit(HERE / 'source-rebuild-final')
    assert a == b
    for work in ('build-x64-final', 'source-rebuild-final'):
        r = read(HERE / work / 'build-result.json')
        assert r['source_sha256'] == current['driver_reimplementation/kernel/ews.c']
        for n, pin in r['inputs'].items():
            assert sha(Path(n)) == pin
    archive = HERE / 'ews-kernel-candidate-source-v2.zip'
    pins = read(HERE / 'delivery-v2-source-pins.json')
    with zipfile.ZipFile(archive) as z:
        assert len(z.namelist()) == len(pins) == 12 and set(z.namelist()) == set(pins)
        for n, pin in pins.items():
            assert hashlib.sha256(z.read(n)).hexdigest() == sha(ROOT / n) == pin
            assert sha(HERE / 'isolated-final' / n) == pin
    media = read(HERE / 'windows-media-verification.json')
    assert media['sha256'] == media['expected_from_pdf'].lower()
    assert media['bytes'] == 4898582528 and not media['booted']
    vm = read(HERE / 'vm-prepared-configuration.json')
    assert vm['uuid'] == 'BDC3CA04-069D-4028-8525-97170877F939' and not vm['booted']
    cfg = plistlib.loads((ROOT / vm['source']).read_bytes())
    assert sha(ROOT / vm['source']) == vm['config_sha256']
    assert not cfg['Network'] and not cfg['Sharing']['ClipboardSharing']
    assert cfg['Sharing']['DirectoryShareMode'] == 'None' and not cfg['Input']['UsbSharing']
    assert cfg['Information']['UUID'] == vm['uuid']
    original = read(HERE / 'original-bind-facts.json')
    for item in original.values():
        assert sha(ROOT / item['path']) == item['sha256']
        assert item['version'] == [1, 5, 6000] and item['function_count'] == 387
    (HERE / 'current-source-pins.json').write_text(json.dumps(current, indent=2) + '\n')
    result = dict(result='PASS-incremental-structural-delivery-only', previous_inputs=464,
                  unchanged_previous_inputs=461, modified_documentation=changed,
                  new_root_files=added, current_inputs=469, source_files_in_archive=12,
                  archive_bytes=archive.stat().st_size, archive_sha256=sha(archive),
                  report_sha256=sha(HERE / 'REPORT.md'), binary=a['binary'],
                  source_only_rebuild_byte_identical=True, unwind_records=a['unwind_records'],
                  unwind_versions=a['unwind_versions'], source_functions_with_unwind=len(a['covered_source_functions']),
                  inspected_leaf_functions=len(a['leaf_source_functions']),
                  original_binary_kmdf=[1, 5, 6000], original_installer_kmdf='1.9', candidate_kmdf='1.15',
                  windows_media_verified=True, isolated_empty_VM_prepared=True,
                  kernel_candidate_source=True, kernel_accepted=False, kernel_loads=0,
                  new_pi_executions=0, windows_executions=0, usb_transfers=0,
                  signed=False, independent_scan_images=0, driver_complete=False)
    (HERE / 'final-check.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
