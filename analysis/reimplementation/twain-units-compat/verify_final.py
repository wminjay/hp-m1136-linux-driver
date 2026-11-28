"""Read-only validation plus current source/evidence indexes for this stage."""
from pathlib import Path
import base64
import hashlib
import json
import struct
import subprocess
import zipfile

import pefile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def read(path):
    return json.loads(path.read_bytes())


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pin(raw):
    return dict(bytes=len(raw), sha256=sha(raw))


def check(path, item):
    assert pin(path.read_bytes()) == {k: item[k] for k in ('bytes', 'sha256')}, str(path)


def main():
    baseline = read(HERE / 'baseline.json')
    previous = read(HERE / 'previous-source-pins.json')
    assert len(previous) == 508
    modified = []
    for name, digest in previous.items():
        if sha((ROOT / name).read_bytes()) != digest:
            assert name in baseline['planned_changes'], name
            assert sha((HERE / 'before' / name).read_bytes()) == digest, name
            modified.append(name)
    assert set(modified) == set(baseline['planned_changes']) and len(modified) == 15
    assert len(baseline['new_sources']) == 2
    check(ROOT / read(HERE / 'original-source.json')['path'], read(HERE / 'original-source.json'))
    host = read(HERE / 'host-final.json')
    assert host['wait'] == 0
    assert b'Ran 24 tests' in (HERE / 'host-final.stderr').read_bytes()
    assert b'\nOK\n' in (HERE / 'host-final.stderr').read_bytes()
    ref = read(HERE / 'original-reference-results.json')
    assert ref['result'] == 'PASS-acquired-unit-selector-and-container-descriptors'
    assert ref['executable_paths'] == 1000 and ref['original_getter_calls'] == 2880 and ref['core_descriptors'] == 8640
    assert ref['real_CRT_code'] and ref['CRT_locale'] == 'C/default'
    assert not ref['original_container_allocation_executed'] and not ref['Windows_execution'] and not ref['physical_scan']
    check(HERE / 'original-selectors.bin', dict(bytes=2000,sha256=ref['selector_sha256']))
    check(HERE / 'original-descriptors.bin', dict(bytes=276480,sha256=ref['descriptor_sha256']))
    receipt = read(HERE / 'pi-native/ssh-result.json')
    assert receipt['ssh_wait'] == 0 and receipt['ssh.stderr']['bytes'] == 0
    for n in ('stdout', 'stderr'):
        check(HERE / 'pi-native' / ('ssh.' + n), receipt['ssh.' + n])
    pi = read(HERE / 'pi-native/result.json')
    raw_pi = read(HERE / 'pi-native/ssh.stdout')
    sources = read(HERE / 'pi-native/source-pins.json')
    assert sources == pi['source_pins'] == raw_pi['source_pins']
    for n, h in sources.items():
        assert sha((ROOT / n).read_bytes()) == h == sha((HERE / 'pi-native/sources' / n).read_bytes())
    assert len(pi['commands']) == 37 and len(pi['artifacts']) == 5
    assert pi['uid'] == 1000 and pi['root_invocations'] == 0
    for n in ('USB_opened', 'services_modified', 'documents_accessed', 'Windows_execution', 'driver_complete'):
        assert pi[n] is False
    assert all(r['wait'] == 0 and r['stderr']['bytes'] == 0 for r in pi['commands'])
    assert pi['shared_library_loaded'] and pi['selector_paths'] == 1000 and pi['descriptor_cases'] == 8640
    assert pi['selector_sha256'] == ref['selector_sha256'] and pi['descriptor_sha256'] == ref['descriptor_sha256']
    collection = read(HERE / 'pi-vector-collection/ssh-result.json')
    assert collection['ssh_wait'] == 0 and collection['ssh.stderr']['bytes'] == 0
    for n in ('stdout','stderr'):
        check(HERE / 'pi-vector-collection' / ('ssh.'+n), collection['ssh.'+n])
    for name, original in [('selectors.output','original-selectors.bin'),('descriptors.output','original-descriptors.bin')]:
        assert (HERE / 'pi-vector-collection' / name).read_bytes() == (HERE / original).read_bytes()
    elf_audit = {}
    for name, item in pi['artifacts'].items():
        raw = base64.b64decode(raw_pi['artifacts'][name]['data'], validate=True)
        path = HERE / 'pi-native/binaries' / name
        assert pin(raw) == item == pin(path.read_bytes())
        assert raw[:7] == b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H', raw, 18)[0] == 40
        result = subprocess.run(['/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-readelf', '-d', str(path)], capture_output=True, timeout=20)
        assert result.returncode == 0 and not result.stderr
        needed = [line.split('[')[1].split(']')[0] for line in result.stdout.decode().splitlines() if '(NEEDED)' in line]
        assert 'libc.so.6' in needed and set(needed) <= {'libc.so.6','libgcc_s.so.1'}
        elf_audit[name] = dict(**item, needed=needed)
    pe_audit = read(HERE / 'pe-audits.json')
    assert len(pe_audit) == 6
    for item in pe_audit:
        path = HERE / item['path']
        check(path, item)
        pe = pefile.PE(data=path.read_bytes())
        assert hex(pe.FILE_HEADER.Machine) == item['machine'] and item['executed'] is False
        if item['machine'] == '0x8664':
            assert len(pe.DIRECTORY_ENTRY_EXCEPTION) == item['unwind_records'] > 0
    for row in read(HERE / 'windows-results.json'):
        assert row['wait'] == 0
        build = read(HERE / 'windows' / (row['kind'] + '-' + row['arch']) / 'build-result.json')
        assert build['pe_executions'] == 0 and build['driver_complete'] is False
        assert all(r['returncode'] == 0 for r in build['commands'])
        for name, digest in build['sources'].items():
            source = ROOT / name if (ROOT / name).is_file() else ROOT / 'driver_reimplementation/native' / name
            assert sha(source.read_bytes()) == digest
    delivery = read(HERE / 'source-rebuild-result.json')
    assert delivery['files'] == 57 and delivery['isolated_tests'] == 26
    assert delivery['Windows_executions'] == delivery['physical_scans'] == 0
    check(ROOT / delivery['path'], delivery['archive'])
    assert b'Ran 26 tests' in (HERE / 'source-tests.stderr').read_bytes()
    assert b'\nOK\n' in (HERE / 'source-tests.stderr').read_bytes()
    with zipfile.ZipFile(ROOT / delivery['path']) as z:
        assert len(z.namelist()) == 57
        assert not any(n.lower().endswith(('.dll', '.exe', '.sys', '.ds', '.so', '.dylib', '.iso', '.lib')) for n in z.namelist())
        for name, item in json.loads(z.read('SOURCE-PINS.json')).items():
            raw = z.read(name)
            assert pin(raw) == item and raw == (HERE / 'source-only-rebuild' / name).read_bytes()
            if name not in ('README.md', 'BUILD.md', 'COPYING'):
                assert raw == (ROOT / name).read_bytes()
    for row in delivery['builds']:
        assert row['wait'] == 0 and row['source_pins_match'] and row['PE_byte_identical']
        work = HERE / 'source-rebuild-builds' / (row['kind'] + '-' + row['arch'])
        for name, item in row['artifacts'].items():
            check(work / name, item)
    report = (HERE / 'REPORT.md').read_text()
    assert delivery['archive']['sha256'] in report and '8,640' in report and '1,000' in report
    current = {n: sha((ROOT / n).read_bytes()) for n in sorted(set(previous) | set(baseline['new_sources']))}
    assert len(current) == 510
    (HERE / 'current-source-pins.json').write_text(json.dumps(current, indent=2) + '\n')
    evidence = {str(p.relative_to(HERE)): pin(p.read_bytes())
                for p in sorted(HERE.rglob('*')) if p.is_file()
                and p.name not in ('evidence-pins.json', 'final-check.json')}
    (HERE / 'evidence-pins.json').write_text(json.dumps(evidence, indent=2) + '\n')
    result = dict(result='PASS-TWAIN-unit-container-increment-NOT-S06-or-full-driver-acceptance',
                  previous_inputs=508, unchanged_inputs=493, modified_inputs=modified,
                  new_sources=baseline['new_sources'], current_inputs=510,
                  host_methods=24, original_selector_paths=1000, original_getter_calls=2880, matched_core_descriptors=8640,
                  Pi_commands=37, Pi_shared_library_loaded=True, Pi_ELFs=elf_audit, Pi_ssh_wait=receipt['ssh_wait'],
                  Windows_PE_files=6, source_only_PE_rebuilds=6, isolated_source_methods=26,
                  source_archive=delivery['archive'], evidence_pins=len(evidence),
                  Windows_executions=0, physical_scans_this_stage=0, USB_operations_this_stage=0,
                  service_changes_this_stage=0, VM_mutations_this_stage=0, driver_complete=False)
    (HERE / 'final-check.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
