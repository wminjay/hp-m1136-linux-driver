"""Read-only qualification of source changes, PE inputs and observed WinPE run."""
import hashlib
import json
from pathlib import Path
import pefile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def pin(data):
    return dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def main():
    baseline = json.loads((HERE/'baseline.json').read_text())
    changed = []
    for name, digest in baseline['sources'].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest() != digest:
            changed.append(name)
            assert hashlib.sha256((HERE/'before'/name).read_bytes()).hexdigest() == digest, name
    expected = {'driver_reimplementation/native/twain_settings_win32.c',
        'driver_reimplementation/native/twain_settings_win32_api.h', 'test_capture_win32.c',
        'test_twain_native_ui_windows.c', 'tools/build_capture_win32.py',
        'tools/build_twain_native_ui_lab.py'}
    assert set(changed) in (expected, expected | {'GOAL.md'}), changed
    old = ROOT/baseline['previous_stage']
    evidence = json.loads((old/'evidence-pins.json').read_text())
    for name, wanted in evidence.items():
        assert pin((old/name).read_bytes()) == wanted, name
    regression = (HERE/'regression.stderr').read_bytes()
    assert b'Ran 7 tests' in regression and regression.endswith(b'\nOK\n')
    assert not (HERE/'regression.stdout').read_bytes()
    artifacts = []
    for kind in ('capture', 'lab'):
        for arch in ('x86', 'x64'):
            work = HERE/(('capture-' if kind == 'capture' else 'native-ui-r4-')+arch)
            receipt = json.loads((work/'build-result.json').read_text())
            for name, digest in receipt['sources'].items():
                root_file = ROOT/name if name.startswith('test_') else ROOT/'driver_reimplementation/native'/name
                assert (work/name).read_bytes() == root_file.read_bytes(), name
                assert hashlib.sha256((work/name).read_bytes()).hexdigest() == digest, name
            for command in receipt['commands']:
                assert command['returncode'] == 0
                assert not (work/(command['label']+'.stderr')).read_bytes()
            pins = receipt.get('artifacts') or {'m1136_twain_capture_partial.ds':
                    {k: receipt[k] for k in ('bytes', 'sha256')}}
            for name, wanted in pins.items():
                data = (work/name).read_bytes()
                assert pin(data) == wanted
                pe = pefile.PE(data=data)
                assert pe.FILE_HEADER.Machine == (0x14c if arch == 'x86' else 0x8664)
                assert pe.OPTIONAL_HEADER.DllCharacteristics & 0x140 == 0x140
                imports = {d.dll.decode(): [s.name.decode() for s in d.imports]
                           for d in pe.DIRECTORY_ENTRY_IMPORT}
                if name.endswith('.ds'):
                    setter = 'SetWindowLongW' if arch == 'x86' else 'SetWindowLongPtrW'
                    assert setter in imports['USER32.dll']
                    assert pe.OPTIONAL_HEADER.DATA_DIRECTORY[5].Size
                if kind == 'lab':
                    assert set(imports) <= {'KERNEL32.dll', 'USER32.dll', 'GDI32.dll', 'COMCTL32.dll'}
                    assert all('DeviceIoControl' not in values and 'CreateThread' not in values
                               for values in imports.values())
                artifacts.append(dict(kind=kind, arch=arch, name=name, **wanted, imports=imports))
    media = json.loads((HERE/'media-r4.json').read_text())
    assert pin((ROOT/media['path']).read_bytes()) == {k: media[k] for k in ('bytes', 'sha256')}
    for name, wanted in media['payload'].items():
        assert pin((HERE/'probe-media-r4'/name).read_bytes()) == wanted
    native = json.loads((HERE/'native-final-observation.json').read_text())
    assert native['TWAIN_UI_exit'] == 0 and native['TWAIN_UI_result']['flows'] == 12
    assert native['TWAIN_UI_result']['pages'] == 36 and native['WIA_ABI_exit'] == 2
    assert native['source'].startswith('CUA screenshot') and not native['installed_Windows']
    delivery = json.loads((HERE/'delivery-result.json').read_text())
    assert pin((ROOT/delivery['archive']).read_bytes()) == delivery['archive_pin']
    assert len(artifacts) == 6 and all(b['byte_identical'] for b in delivery['builds'])
    result = dict(result='PASS-source-PE-and-WinPE-observation-chain', artifacts=artifacts,
        changed_existing=changed, unchanged_existing=len(baseline['sources'])-len(changed),
        previous_evidence_files=len(evidence), native_profile='WinPE-x64-synthetic-User32-GDI',
        native_flows=12, native_pages=36, x86_native=False, WIA_loaded=False,
        Windows_installed=False, hardware_scan=False, driver_complete=False)
    (HERE/'audit-result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({k: v for k, v in result.items() if k != 'artifacts'}))


if __name__ == '__main__':
    main()
