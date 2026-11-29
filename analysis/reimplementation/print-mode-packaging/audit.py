"""Audit SU mode packaging, original fault differences, PDEV bridge and sealed lineage."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tarfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CHANGED = {'.gitignore', 'GOAL.md', 'analysis/full-driver/REIMPLEMENTATION-MATRIX.md'}
FAULTS = {364: 0x1105F5D0, 419: 0x1105F52A, 424: 0x1105F5D0,
          449: 0x1105F52A, 479: 0x1105F52A}


def pin(b):
    return dict(bytes=len(b), sha256=hashlib.sha256(b).hexdigest())


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read(n):
    return json.loads((HERE / n).read_text())


def source(n):
    return ROOT / ('driver_reimplementation/native/' + n if n.startswith('print_') else n)


def inputs():
    base = read('baseline.json')
    previous = ROOT / base['previous_stage']
    checkpoint = json.loads((previous / 'checkpoint.json').read_text())
    assert base['implementation_commit'] == checkpoint['implementation_commit'] == 'ac17d1052078a655cf4d9998260e9f5f1dcdd87a'
    assert base['sources'] == json.loads((previous / 'current-source-pins.json').read_text())
    changed = []
    for n, h in base['sources'].items():
        if digest(ROOT / n) != h:
            changed.append(n)
            assert n in CHANGED and digest(HERE / 'before' / n) == h, n
    assert set(changed) == CHANGED
    for n, wanted in checkpoint['manifests'].items():
        assert pin((previous / n).read_bytes()) == wanted
    evidence = json.loads((previous / 'evidence-pins.json').read_text())
    for n, wanted in evidence.items():
        assert pin((previous / n).read_bytes()) == wanted, n

    ref = read('original-03/validation.json')
    assert ref == read('original-reproduced-03/validation.json')
    for n in ('cases.bin', 'reference-source.py'):
        assert (HERE / 'original-03' / n).read_bytes() == (HERE / 'original-reproduced-03' / n).read_bytes()
    assert ref['generator_sha256'] == digest(HERE / 'reference.py') == digest(HERE / 'original-03/reference-source.py')
    for field, name, sha in (
        ('SU_sha256', 'HPM1210SU.DLL', 'f10a693f5f04053fc14109501d49c390b8ca1218bcea7218015737b0d438010c'),
        ('GC_sha256', 'HPM1210GC.dll', '346efc7fba909b0a8f1d723478c2078f6ff8015e138cb617d92a2b84a789c1e6'),
        ('SD_sha256', 'HPM1210SD.DLL', '54d1114392f917d0b25fa6e39e23b16b85b104e968a2aba43d84e98ea8db83aa'),
    ):
        assert ref[field] == digest(ROOT / 'extracted/drv32' / name) == sha
    assert ref['method'] == 'complete-original-SU-DrvDocumentEvent-with-original-converters-GC-context-and-SD-parameters-explicit-environment-fixtures'
    assert ref['cases'] == len(ref['rows']) == 480
    assert all(ref[k] for k in ('configuration_provider_fixture', 'codepage_service_fixture', 'document_properties_fixture'))
    assert not ref['Windows_native'] and not ref['spooler']
    b = (HERE / 'original-03/cases.bin').read_bytes()
    assert pin(b) == dict(bytes=ref['fixture_bytes'], sha256=ref['fixture_sha256'])
    assert b[:8] == b'PMREF01\0' and struct.unpack_from('<I', b, 8) == (480,)
    offset = 12
    returns, event_counts, path_counts = Counter(), Counter(), Counter()
    bridges = refused = successes = converters = instructions = 0
    for index, row in enumerate(ref['rows']):
        case, value, cn, n, fn, pn, gn, hn = struct.unpack_from('<8I', b, offset)
        offset += 32
        payload = b[offset:offset + cn + n * 2 + fn + pn + gn + hn]
        assert len(payload) == cn + n * 2 + fn + pn + gn + hn
        offset += len(payload)
        cfg, before, after = payload[:cn], payload[cn:cn+n], payload[cn+n:cn+2*n]
        fallback = payload[cn+2*n:cn+2*n+fn]
        packed = payload[cn+2*n+fn:cn+2*n+fn+pn]
        caps = payload[cn+2*n+fn+pn:cn+2*n+fn+pn+gn]
        helpers = payload[-hn:] if hn else b''
        assert case == index == row['index'] and value == row['native_expected_return']
        assert len(before) == len(after) == len(fallback) == n == fn == 1040
        for suffix, data in (('before', before), ('after', after), ('packed', packed)):
            assert data == (HERE / f'original-03/case-{index:03d}.{suffix}').read_bytes()
            assert data == (HERE / f'original-reproduced-03/case-{index:03d}.{suffix}').read_bytes()
        assert digest(HERE / f'original-03/case-{index:03d}.before') == row['input_sha256']
        assert pin(after)['sha256'] == row['after_sha256'] and pin(packed)['sha256'] == row['sha256']
        assert pin(helpers)['sha256'] == row['converter_sha256'] and len(helpers) == row['converter_bytes']
        assert bool(hn) == (index % 8 == 0)
        if hn:
            assert hn == 4 * n - 64
            converters += 4
        nb, np, nr = struct.unpack_from('<3I', cfg)
        gm_offset = 4 * (14 + nb + np + 2 * nr)
        nf, nm, nn = struct.unpack_from('<3I', cfg, gm_offset)
        control_offset = gm_offset + 4 * (10 + nf + nm + nn + 20 + 14)
        controls = struct.unpack_from('<10I', cfg, control_offset)
        expected = struct.unpack_from('<8I', cfg, control_offset + 40)
        fault_pc, = struct.unpack_from('<I', cfg, control_offset + 72)
        assert cn == control_offset + 76
        event_counts[controls[0]] += 1
        path_counts.update(row['paths'])
        assert row['instructions'] > 0
        instructions += row['instructions']
        fault = row['original_fault']
        assert bool(fault) == bool(fault_pc) == (index in FAULTS)
        if fault:
            assert fault_pc == FAULTS[index]
            assert fault == dict(error='UC_ERR_EXCEPTION', PC=fault_pc, GC_RVA=fault_pc - 0x11000000, divisor=0)
            assert row['returned'] is None and value == pn == gn == 0
            assert not row['stdcall_stack'] and not row['nonvolatile_GP']
            assert row['begins'] == 1 and row['ends'] == 0 and len(row['live_after_post']) == 1
            assert expected == (1, 1, len(row['defaults']), 1, 0, 1, 0, 0)
        else:
            assert row['returned'] == value and row['stdcall_stack'] and row['nonvolatile_GP']
            returns[value] += 1
            api = Counter(r['API'] for r in row['api'])
            assert expected == (row['begins'], row['ends'], len(row['defaults']), api['LocalAlloc'], api['HeapAlloc'], api['LocalFree'], api['HeapFree'], len(row['live_after_post']))
        assert bool(pn) == bool(value == 1) and pn == row['packed_bytes']
        if not packed:
            assert not caps and not row['consumer'] and not row['post']
            continue
        successes += 1
        assert pn == n + 744 and gn == 304 and row['post'] == [1, 1, 0]
        assert pin(caps)['sha256'] == row['consumer']['caps_sha256']
        size, extra = struct.unpack_from('<HH', packed, 68)
        old_extra, = struct.unpack_from('<I', packed, size + 0x174)
        assert size == 220 and old_extra == 820 and extra == old_extra + 744
        context = packed[size + old_extra:]
        assert len(context) == struct.unpack_from('<I', context, 4)[0] == 744
        x, y = struct.unpack_from('<II', context, 0x104)
        dx, dy = struct.unpack_from('<II', context, 0x11c)
        stride = (x * 3 + 3) & ~3
        accepted = bool(x and y and y <= 0x7fffffff and stride <= 0x7fffffff and stride * y <= 0xffffffff and 0 < dx <= 65535 and 0 < dy <= 65535)
        bridges += accepted
        refused += not accepted
    assert offset == len(b) and returns == {0: 310, 1: 165} and successes == returns[1]
    expected_native = dict(result='passed', original_cases=480, events=480, post_events=successes*3, converter_cases=converters, PDEV_bridges=bridges, PDEV_refused=refused, zero_size_contracts=2, bounds=2016, original_faults=len(FAULTS))

    host, pi, package = (read(n + '/validation.json') for n in ('host-01', 'pi-01', 'delivery-01'))
    assert host['result'] == 'passed' and host['native'] == dict(optimized=expected_native, sanitized=expected_native)
    assert not host['Windows_native'] and host['configuration_provider_fixture']
    assert pi['result'] == 'passed' and pi['native'] == dict(O0=expected_native, O2=expected_native)
    assert read('pi-01/ssh-result.json')['exit'] == 0
    assert pi['uid'] == 1000 and pi['machine'] == 'armv6l' and pi['ELF'] == dict(class_byte=1, machine=40)
    for n, h in host['sources'].items():
        assert digest(source(n)) == digest(HERE / 'host-01' / n) == pi['source_sha256'][n] == h, n
    assert host['fixture_sha256'] == pi['source_sha256']['cases.bin'] == ref['fixture_sha256']
    assert len(read('host-01/commands.json')) == 4 and all(c['exit'] == 0 for c in read('host-01/commands.json'))
    assert len(pi['commands']) == 4 and all(c['exit'] == 0 for c in pi['commands'])
    assert package['result'] == 'passed-isolated-source-build' and package['native'] == expected_native
    assert not any(package[k] for k in ('original_binaries', 'Windows_native', 'full_driver'))
    archive = HERE / 'delivery-01/m1136-packaging-source.tar.gz'
    assert pin(archive.read_bytes()) == package['bundle']
    with tarfile.open(archive, 'r:gz') as tar:
        names = set()
        for m in tar.getmembers():
            assert m.isfile() and not Path(m.name).is_absolute() and '..' not in Path(m.name).parts
            payload = tar.extractfile(m).read()
            assert m.name not in names
            names.add(m.name)
            if m.name == 'manifest.json':
                assert json.loads(payload) == package['members']
                continue
            assert pin(payload) == package['members'][m.name]
            if m.name != 'README.md':
                path = HERE / 'original-03/cases.bin' if m.name == 'cases.bin' else ROOT / m.name
                assert pin(path.read_bytes()) == package['members'][m.name]
        assert names == set(package['members']) | {'manifest.json'}
    coff = read('coff-01/validation.json')
    assert not any(coff[k] for k in ('linked', 'executed', 'Windows_native')) and all(c['exit'] == 0 for c in coff['commands'])
    for n, h in coff['sources'].items():
        assert digest(source(n)) == h
    for arch, machine in (('x86', 0x14c), ('x64', 0x8664)):
        raw = (HERE / 'coff-01' / f'packaging-{arch}.obj').read_bytes()
        assert struct.unpack_from('<H', raw)[0] == machine and dict(machine=machine, **pin(raw)) == coff['artifacts'][arch]
    return dict(changed_existing=sorted(changed), baseline_sources=len(base['sources']), previous_evidence_files=len(evidence), original_returns=dict(returns), original_fault_indices=sorted(FAULTS), original_instructions=instructions, original_events=dict(event_counts), original_paths=dict(path_counts), native=expected_native,
                SU_pre_post_computation=True, original_A_W_converters=True, native_bounded_fault_rejection=True, original_fault_compatibility=False, full_mode_PDEV_bridge=True, Pi_ELF32_O0_O2=True, source_only_isolated=True, previous_production_changed=False,
                configuration_provider_fixture=True, codepage_service_fixture=True, document_properties_fixture=True, Windows_native=False, original_SU_GC_ABI=False, GC_configuration=False, renderer=False, spooler=False, driver_complete=False)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group()
    g.add_argument('--preflight', action='store_true')
    g.add_argument('--seal', action='store_true')
    a = p.parse_args()
    result = inputs()
    if a.preflight:
        print(json.dumps(dict(result='passed-packaging-inputs', **result)))
        return
    if a.seal:
        assert not (HERE / 'checkpoint.json').exists() and not subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT), 'Commit implementation first'
        (HERE / 'audit-result.json').write_text(json.dumps(result, indent=2) + '\n')
        names = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')
        sources = {n: digest(ROOT / n) for n in sorted(names) if n}
        (HERE / 'current-source-pins.json').write_text(json.dumps(sources, indent=2) + '\n')
        excluded = {'checkpoint.json', 'current-source-pins.json', 'evidence-pins.json'}
        evidence = {str(path.relative_to(HERE)): pin(path.read_bytes()) for path in sorted(HERE.rglob('*')) if path.is_file() and path.name not in excluded and '__pycache__' not in path.parts and not ('source' in path.relative_to(HERE).parts and path.relative_to(HERE).parts[0].startswith('delivery-'))}
        (HERE / 'evidence-pins.json').write_text(json.dumps(evidence, indent=2) + '\n')
        commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT).decode().strip()
        receipt = dict(implementation_commit=commit, sources=len(sources), evidence_files=len(evidence), manifests={n: pin((HERE / n).read_bytes()) for n in ('current-source-pins.json', 'evidence-pins.json')}, **result)
        (HERE / 'checkpoint.json').write_text(json.dumps(receipt, indent=2) + '\n')
    receipt = read('checkpoint.json')
    for n, wanted in receipt['manifests'].items():
        assert pin((HERE / n).read_bytes()) == wanted
    for n, h in read('current-source-pins.json').items():
        assert digest(ROOT / n) == h, n
    for n, wanted in read('evidence-pins.json').items():
        assert pin((HERE / n).read_bytes()) == wanted, n
    print(json.dumps(dict(result='passed-sealed-packaging', commit=receipt['implementation_commit'], **result)))


if __name__ == '__main__':
    main()
