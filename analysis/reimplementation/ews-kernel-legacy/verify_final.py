"""Verify local build/delivery receipts without VM, kernel, USB or installer execution."""
from pathlib import Path
import hashlib
import json
import re
import struct
import zipfile
import capstone
import pefile

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def check(path, pin):
    assert path.stat().st_size == pin['bytes'] and sha(path) == pin['sha256'], str(path)


def main():
    previous = read(HERE/'previous-source-pins.json')
    baseline = read(HERE/'baseline.json')
    assert len(previous) == baseline['previous_inputs'] == 484
    changes = sorted(n for n, h in previous.items() if sha(ROOT/n) != h)
    assert set(changes) == set(baseline['planned_changes'])
    for name in changes:
        assert sha(HERE/'before'/name) == previous[name]

    kit = ROOT/'toolchain/windows-driver-lab/wdk-19041.5738'
    receipts = read(kit/'payload-receipts.json')
    assert len(receipts['files']) == 19 and receipts['total_bytes'] == 44038109
    assert receipts['manifest_sha256'] == sha(kit/'bootstrap/0')
    for row in receipts['files']:
        path = kit/'payloads'/row['name']
        check(path, row)
        assert hashlib.sha1(path.read_bytes()).hexdigest() == row['manifest_sha1']
    extracted = read(kit/'extracted-inputs.json')
    assert len(extracted['files']) == 1801 and extracted['executed_installers'] == 0
    for row in extracted['files']:
        check(kit/'c'/row['path'], row)
    sdk = ROOT/'toolchain/windows-driver-lab/sdk-cpp-10.0.19041.5'
    sdk_archive = sdk.parent/'sdk-cpp-10.0.19041.5.nupkg'
    assert sha(sdk_archive) == '35074cafacc99a47e87c25641f98e0952576487fe29607103f83d61540ad0523'
    for row in read(sdk/'extracted-inputs.json'):
        check(sdk/row['path'], row)

    for receipt_name, directory in [('build-target-results.json', 'builds-v1'),
                                     ('build-target-retry.json', 'builds-v2'),
                                     ('build-target-final.json', 'builds-final')]:
        rows = read(HERE/receipt_name)
        assert len(rows) == 5
        assert sum(row['wait'] != 0 for row in rows) == (4 if directory == 'builds-v1' else 0)
        for row in rows:
            for stream in ('stdout', 'stderr'):
                assert sha(HERE/directory/(row['label']+'.'+stream)) == row[stream+'_sha256']

    delivered = read(HERE/'source-rebuild-result.json')
    assert delivered['result'] == 'PASS-five-source-only-target-rebuilds'
    assert len(delivered['rebuilds']) == 5 and delivered['files'] == 9
    archive = ROOT/delivered['archive_path']
    check(archive, delivered['archive'])
    with zipfile.ZipFile(archive) as bundle:
        assert len(bundle.namelist()) == 9
        pins = json.loads(bundle.read('SOURCES.json'))
        assert pins == delivered['source_pins']
        for name, pin in pins.items():
            data = bundle.read(name)
            assert pin == dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
            assert data == (HERE/'source-only-rebuild-v2'/name).read_bytes()
            if name != 'README.md':
                assert data == (ROOT/name).read_bytes()

    targets = []
    for row in delivered['rebuilds']:
        label = row['label']
        current = HERE/'builds-final'/label
        rebuilt = HERE/'source-rebuild-builds-v2'/label
        assert row['build_wait'] == row['audit_wait'] == 0
        manifest = read(current/'build-result.json')
        audit = read(current/'structural-audit.json')
        rebuilt_audit = read(rebuilt/'structural-audit.json')
        assert audit['result'] == rebuilt_audit['result'] == 'PASS-structural-only-not-kernel-runtime'
        assert len(audit['callbacks']) == 22
        assert audit['kernel_loads'] == audit['Windows_executions'] == audit['USB_transfers'] == 0
        assert audit['binary'] == rebuilt_audit['binary'] == manifest['binary']
        for path, pin in manifest['inputs'].items():
            assert sha(Path(path)) == pin, path
        for name in ('m1136_ews_candidate.sys', 'm1136ews.inf'):
            check(current/name, row['byte_identical'][name])
            assert (current/name).read_bytes() == (rebuilt/name).read_bytes()
        obj, rebuilt_obj = (current/'ews.obj').read_bytes(), (rebuilt/'ews.obj').read_bytes()
        assert obj[:4]+obj[8:] == rebuilt_obj[:4]+rebuilt_obj[8:]
        assert row['COFF_object_raw_identical'] == (obj == rebuilt_obj)

        # Bound this corroboration to the actual entry's next mapped symbol,
        # rather than letting a fixed disassembly window include another body.
        pe = pefile.PE(current/'m1136_ews_candidate.sys')
        base = pe.OPTIONAL_HEADER.ImageBase
        x86 = manifest['architecture'] == 'x86'
        symbols = {name: int(address, 16)-base for name, address in re.findall(
            r'^\s+\S+\s+(\S+)\s+([0-9A-Fa-f]{16})\s', (current/'driver.map').read_text(), re.M)}
        entry = pe.OPTIONAL_HEADER.AddressOfEntryPoint
        end = min(value for value in symbols.values() if value > entry)
        decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32 if x86 else capstone.CS_MODE_64)
        initializer = base + symbols['___security_init_cookie' if x86 else '__security_init_cookie']
        assert any(i.mnemonic == 'call' and i.op_str == hex(initializer)
                   for i in decoder.disasm(pe.get_data(entry, end-entry), base+entry))
        targets.append(dict(label=label, binary=manifest['binary'], inf=manifest['inf'],
                            kmdf=audit['kmdf'], function_count=audit['function_count'],
                            callbacks=22, source_rebuild_SYS_INF_byte_identical=True))
    default = HERE/'builds-final/win10-x64-26100/m1136_ews_candidate.sys'
    assert default.read_bytes() == (HERE.parent/'ews-kernel/build-x64-final/m1136_ews_candidate.sys').read_bytes()
    vm = read(HERE/'windows-state-observation.json')
    assert vm['wait'] == 0 and vm['stdout'].strip() == 'paused' and not vm['mutations']
    current = {n: sha(ROOT/n) for n in sorted(previous)}
    (HERE/'current-source-pins.json').write_text(json.dumps(current, indent=2)+'\n')
    result = dict(result='PASS-platform-build-and-source-delivery-NOT-runtime-acceptance',
        previous_inputs=484, unchanged_inputs=484-len(changes), modified_inputs=changes,
        new_production_files=0, current_inputs=len(current), targets=targets,
        default_current_kit_SYS_unchanged=True, source_archive=delivered['archive'],
        source_archive_files=9, original_old_kit_link_failures=4,
        raw_COFF_object_rebuild_identity=False, COFF_equal_except_timestamp=True,
        Windows_kernel_loads=0, USB_transfers=0, signed=False, installed=False,
        Pi_operations_this_stage=0, Windows_VM_mutations_this_stage=0,
        pending_answers=['force-stop-owned-Windows-lab', 'non-sensitive-scan-page-present'],
        driver_complete=False)
    (HERE/'final-check.json').write_text(json.dumps(result, indent=2)+'\n')
    pins = {str(p.relative_to(HERE)): dict(bytes=p.stat().st_size, sha256=sha(p))
            for p in sorted(HERE.rglob('*')) if p.is_file()
            and '__pycache__' not in p.parts and p.name != 'evidence-pins.json'}
    (HERE/'evidence-pins.json').write_text(json.dumps(pins, indent=2)+'\n')
    print(json.dumps({k: v for k, v in result.items() if k != 'targets'}))


if __name__ == '__main__':
    main()
