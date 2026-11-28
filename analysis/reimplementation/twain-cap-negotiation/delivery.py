"""Source-only bundle, standalone host tests and six identical PE rebuilds."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import ast
import hashlib
import json
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def pin(raw):
    return dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())


def main():
    previous = json.loads((ROOT / 'analysis/reimplementation/twain-units-compat/source-rebuild-result.json').read_text())
    with zipfile.ZipFile(ROOT / previous['path']) as old:
        names = set(json.loads(old.read('SOURCE-PINS.json'))) - {'COPYING', 'BUILD.md', 'README.md'}
    names.update(('test_twain_cap_negotiation.c', 'test_twain_cap_negotiation.py'))
    for builder in ('build_twain_win32.py', 'build_capture_win32.py'):
        path = 'tools/' + builder
        names.add(path)
        tree = ast.parse((ROOT / path).read_bytes())
        sources = next(ast.literal_eval(n.value) for n in tree.body
                       if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name)
                       and t.id == 'SOURCES' for t in n.targets))
        names.update('driver_reimplementation/native/' + n for n in sources)
    names.add('test_twain_windows.c')
    names.add('test_twain_settings_bridge.c')
    names.update('test_twain_' + n + '.py' for n in
                 ('units', 'core', 'scan_settings', 'native', 'file', 'settings_reference'))
    files = {n: (ROOT / n).read_bytes() for n in sorted(names)}
    files['COPYING'] = (ROOT / 'driver_reimplementation/licenses/JBIG-GPL-2.0.txt').read_bytes()
    files['BUILD.md'] = (HERE / 'BUILD.md').read_bytes()
    files['README.md'] = b'Independent partial TWAIN capability negotiation and frontends. Read BUILD.md for behavior and limits. Full driver, Windows runtime and physical scanner acceptance remain open.\n'
    files['SOURCE-PINS.json'] = (json.dumps({n: pin(b) for n, b in files.items()}, indent=2) + '\n').encode()
    out = HERE / 'delivery'
    out.mkdir(mode=0o700)
    archive = out / 'm1136-twain-cap-negotiation-source.zip'
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, raw in sorted(files.items()):
            item = zipfile.ZipInfo(name, (2026, 11, 27, 0, 0, 0))
            item.compress_type = zipfile.ZIP_DEFLATED
            item.external_attr = 0o100644 << 16
            z.writestr(item, raw)
    archive.chmod(0o600)
    source = HERE / 'source-only-rebuild'
    source.mkdir(mode=0o700)
    with zipfile.ZipFile(archive) as z:
        assert set(z.namelist()) == set(files)
        assert not any(n.lower().endswith(('.dll', '.exe', '.so', '.dylib', '.sys', '.lib', '.ds', '.iso')) for n in z.namelist())
        for name in z.namelist():
            raw = z.read(name)
            assert raw == files[name]
            p = source / name
            assert p.resolve().is_relative_to(source.resolve())
            p.parent.mkdir(parents=True, exist_ok=True)
            with p.open('xb') as stream:
                stream.write(raw)
    rebuilds = HERE / 'source-rebuild-builds'
    rebuilds.mkdir(mode=0o700)

    def rebuild(row):
        label = row['kind'] + '-' + row['arch']
        args = list(row['argv'])
        args[0] = sys.executable
        args[1] = str(source / 'tools' / Path(args[1]).name)
        work = rebuilds / label
        args[args.index('--output') + 1] = str(work)
        result = subprocess.run(args, capture_output=True, timeout=90)
        for n in ('stdout', 'stderr'):
            (rebuilds / (label + '.' + n)).write_bytes(getattr(result, n))
        assert result.returncode == 0 and not result.stderr, result.stderr.decode()
        built = json.loads((work / 'build-result.json').read_text())
        original = HERE / 'windows' / label
        previous = json.loads((original / 'build-result.json').read_text())
        assert built['sources'] == previous['sources']
        binaries = ['m1136_twain_partial.ds' if row['kind'] == 'unbound'
                    else 'm1136_twain_capture_partial.ds']
        if row['kind'] == 'unbound':
            binaries.append('test-twain-' + row['arch'] + '.exe')
        artifacts = {}
        for name in binaries:
            raw = (work / name).read_bytes()
            assert raw == (original / name).read_bytes()
            artifacts[name] = pin(raw)
        return dict(kind=row['kind'], arch=row['arch'], argv=args, wait=result.returncode,
                    source_pins_match=True, PE_byte_identical=True, artifacts=artifacts)

    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(rebuild, json.loads((HERE / 'windows-results.json').read_text())))
    args = [sys.executable, '-s', '-E', '-B', '-m', 'unittest', '-v',
            'test_twain_cap_negotiation', 'test_twain_cap_units', 'test_twain_brightness', 'test_twain_bw', 'test_capture_win32', 'test_twain_core', 'test_twain_scan_settings',
            'test_twain_native', 'test_twain_file', 'test_twain_units', 'test_twain_settings_reference', 'test_twain_dib_reference', 'test_twain_bmp_reference']
    result = subprocess.run(args, cwd=source, env={'PATH': '/usr/bin:/bin', 'LANG': 'C', 'LC_ALL': 'C'},
                            capture_output=True, timeout=90)
    for n in ('stdout', 'stderr'):
        (HERE / ('source-tests.' + n)).write_bytes(getattr(result, n))
    assert result.returncode == 0 and b'Ran 28 tests' in result.stderr and b'\nOK\n' in result.stderr, result.stderr.decode()
    record = dict(result='PASS-source-only-six-PE-rebuild-and-28-isolated-tests',
                  archive=pin(archive.read_bytes()), path=str(archive.relative_to(ROOT)),
                  files=len(files), builds=rows, isolated_test_argv=args, isolated_tests=28,
                  Windows_executions=0, physical_scans=0, driver_complete=False)
    (HERE / 'source-rebuild-result.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps({k: v for k, v in record.items() if k not in ('builds', 'isolated_test_argv')}))


if __name__ == '__main__':
    main()
