"""Qualify current WIA build/INF identity and preserve prior evidence."""
import hashlib
import json
from pathlib import Path
import sys
import pefile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
from tools.package_wia_scanner import class_identity, validate_inf, inspect_dll


def pin(data):
    return dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def main():
    baseline = json.loads((HERE/'baseline.json').read_text())
    expected_changes = {'GOAL.md', 'driver_reimplementation/native/wia_com.c',
        'test_wia_com.c', 'test_wia_com_windows.c', 'tools/build_wia_com_win32.py'}
    changed = set()
    for name, digest in baseline['sources'].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest() != digest:
            changed.add(name)
            assert hashlib.sha256((HERE/'before'/name).read_bytes()).hexdigest() == digest
    assert changed == expected_changes, changed
    previous = ROOT/baseline['previous_stage']
    evidence = json.loads((previous/'evidence-pins.json').read_text())
    for name, expected in evidence.items():
        assert pin((previous/name).read_bytes()) == expected, name
    native = ROOT/'driver_reimplementation/native'
    identity = class_identity((native/'wia_identity.h').read_text())
    inf = validate_inf((native/'m1136wia.inf').read_text(), identity)
    artifacts = []
    for arch in ('x86', 'x64'):
        work = HERE/('build-'+arch)
        result = json.loads((work/'build-result.json').read_text())
        for c in result['commands']:
            assert c['wait'] == 0 and not (work/(c['label']+'.stderr')).read_bytes()
        for name, expected in result['artifacts'].items():
            b = (work/name).read_bytes()
            assert pin(b) == expected
            pe = pefile.PE(data=b)
            assert pe.FILE_HEADER.Machine == {'x86': 0x14c, 'x64': 0x8664}[arch]
            assert pe.OPTIONAL_HEADER.DllCharacteristics & 0x140 == 0x140
            assert not pe.OPTIONAL_HEADER.DATA_DIRECTORY[9].Size
            assert not pe.OPTIONAL_HEADER.DATA_DIRECTORY[13].Size
            imports = {d.dll.decode(): [s.name.decode() for s in d.imports]
                       for d in pe.DIRECTORY_ENTRY_IMPORT}
            allowed = {'WIASERVC.dll', 'OLEAUT32.dll', 'KERNEL32.dll', 'USER32.dll',
                       'ADVAPI32.dll', 'SHLWAPI.dll', 'OLE32.dll', 'SETUPAPI.dll'}
            assert set(imports) <= allowed
            if name.endswith('.dll'):
                inspect_dll(b, arch, identity)
                assert len(pe.DIRECTORY_ENTRY_EXPORT.symbols) == 5
                assert pe.OPTIONAL_HEADER.DATA_DIRECTORY[5].Size
                if arch == 'x64':
                    assert pe.OPTIONAL_HEADER.DATA_DIRECTORY[3].Size
            else:
                assert set(imports) == {'KERNEL32.dll'}
            artifacts.append(dict(arch=arch, name=name, **expected, imports=imports))
    delivery = json.loads((HERE/'delivery-result.json').read_text())
    assert delivery['isolated_host_tests'] == 8 and delivery['candidate_byte_identical']
    for path, expected in (('source_archive', 'source_pin'), ('candidate_archive', 'candidate_pin')):
        assert pin((ROOT/delivery[path]).read_bytes()) == delivery[expected]
    result = dict(result='PASS-current-builds-and-prior-evidence', INF=inf, artifacts=artifacts,
        changed_previous_sources=sorted(changed), unchanged_previous_sources=len(baseline['sources'])-len(changed),
        previous_evidence_files=len(evidence), PE_executions=0, WDK_INF_verified=False,
        Windows_installs=0, Windows_uninstalls=0, signed=False, driver_complete=False)
    (HERE/'audit-result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({k: v for k, v in result.items() if k not in ('artifacts', 'INF')}))


if __name__ == '__main__':
    main()
