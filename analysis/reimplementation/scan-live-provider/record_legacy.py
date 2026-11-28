"""Record retained single-page Win32 pipeline outputs from BEFORE production sources."""
from pathlib import Path
import hashlib, json, shutil, subprocess
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[2]
import sys
sys.path.insert(0, str(ROOT))
from test_capture_win32 import STEMS
def pin(raw): return dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
def main():
    assert not (HERE / 'legacy-provider-references.json').exists()
    work = HERE / 'legacy-oracle'; work.mkdir(mode=0o700)
    n = HERE / 'before/driver_reimplementation/native'
    binary = work / 'legacy'
    args = [shutil.which('cc'), '-std=c11', '-Wall', '-Wextra', '-Werror', '-ffp-contract=off',
        '-DSW_TEST_API', '-DGOLD_LEGACY_ONLY', '-O2', '-pthread', '-I' + str(n),
        *[str(n / (s + '.c')) for s in STEMS if (n / (s + '.c')).is_file()], str(ROOT / 'test_scan_live_provider.c'), '-o', str(binary)]
    r = subprocess.run(args, capture_output=True, timeout=90)
    (work / 'compile.stdout').write_bytes(r.stdout); (work / 'compile.stderr').write_bytes(r.stderr)
    assert not r.returncode and not r.stderr, r.stderr.decode()
    commands = [dict(argv=args, wait=r.returncode)]; rows = []; data = bytearray()
    for pixel in range(4):
        for method in range(3):
            for variant in range(4):
                parameters = [pixel, method, variant]; args = [str(binary), 'legacy', *map(str, parameters)]
                r = subprocess.run(args, capture_output=True, timeout=30)
                assert not r.returncode and not r.stderr, (parameters, r.stderr.decode())
                rows.append(dict(parameters=parameters, offset=len(data), **pin(r.stdout))); data.extend(r.stdout)
                commands.append(dict(argv=args, wait=r.returncode, stdout=pin(r.stdout), stderr=pin(r.stderr)))
    names = [str(p.relative_to(HERE / 'before')) for p in n.glob('*.h')]
    names += ['driver_reimplementation/native/' + s + '.c' for s in STEMS if (n / (s + '.c')).is_file()]
    sources = {name: pin((HERE / 'before' / name).read_bytes())['sha256'] for name in sorted(set(names))}
    fixture_pins = {n: pin((ROOT / n).read_bytes())['sha256'] for n in ('test_scan_live_provider.c', 'test_capture_win32.c',
        'test_capture_high_dpi_vectors.h', 'test_capture_contrast_vectors.h', 'test_capture_indexed_vectors.h', 'test_capture_size_vectors.h', 'test_capture_roi_vectors.h')}
    result = dict(result='PASS-retained-BEFORE-capture-source-oracle', rows=rows, data=pin(data), source_pins=sources,
        fixture_pins=fixture_pins, commands=commands, binary=pin(binary.read_bytes()),
        original_commercial_driver_executed=False, Windows_execution=False, USB_opened=False, driver_complete=False)
    (HERE / 'legacy-provider-references.bin').write_bytes(data)
    (HERE / 'legacy-provider-references.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(dict(rows=len(rows), bytes=len(data), sha256=result['data']['sha256'])))
if __name__ == '__main__': main()
