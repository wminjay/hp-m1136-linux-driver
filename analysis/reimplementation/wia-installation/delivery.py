"""Source-only WIA installation delivery and independent PE/package rebuild."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def pin(data):
    return dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def main():
    sys.path.insert(0, str(ROOT))
    from tools.build_wia_com_win32 import SOURCES
    work = HERE/'delivery-01'
    work.mkdir(mode=0o700, exist_ok=False)
    names = {'driver_reimplementation/native/'+n for n in SOURCES}
    names.update(('driver_reimplementation/native/m1136wia.inf',
        'driver_reimplementation/WINDOWS-SCANNER.md', 'tools/build_wia_com_win32.py',
        'tools/package_wia_scanner.py', 'test_wia_com_windows.c', 'test_wia_com.py',
        'test_wia_installation.py', 'test_wia_com.c'))
    pending = ['test_wia_com.c']
    while pending:
        name = pending.pop()
        for child in re.findall(r'^#include "(test_[^"]+\.c)"', (ROOT/name).read_text(), re.M):
            if child not in names:
                names.add(child)
                pending.append(child)
    files = {n: (ROOT/n).read_bytes() for n in sorted(names)}
    files['COPYING'] = (ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt').read_bytes()
    # The packager resolves the license from its source tree.
    files['driver_reimplementation/licenses/JBIG-GPL-2.0.txt'] = files['COPYING']
    files['README.md'] = b'Independent partial WIA2 scanner installation candidate. Unsigned, no WDK or native Windows install/uninstall qualification. Read driver_reimplementation/WINDOWS-SCANNER.md. Build modules with tools/build_wia_com_win32.py, then assemble with tools/package_wia_scanner.py (requires pefile). Host regression: python3 -m unittest -v test_wia_com test_wia_installation.\n'
    files['SOURCE-PINS.json'] = (json.dumps({n: pin(b) for n, b in files.items()}, indent=2)+'\n').encode()
    archive = work/'m1136-wia-scanner-source.zip'
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as z:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(name, (2026, 11, 28, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            z.writestr(info, data)
    source = work/'source-only'
    source.mkdir(mode=0o700)
    with zipfile.ZipFile(archive) as z:
        assert len(z.namelist()) == len(files)
        for name in z.namelist():
            assert not name.endswith(('.exe', '.dll', '.sys', '.obj', '.lib', '.cat'))
            p = source/name
            assert p.resolve().is_relative_to(source.resolve())
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(z.read(name))
    options = ['--clang', '/opt/homebrew/Cellar/llvm/20.1.2/bin/clang',
        '--dlltool', '/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-dlltool',
        '--linker', '/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link',
        '--linker-library-path', '/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib']

    def run(label, argv, cwd=source, expected=0):
        r = subprocess.run(list(map(str, argv)), cwd=cwd, stdin=subprocess.DEVNULL,
                           capture_output=True, timeout=180)
        (work/(label+'.stdout')).write_bytes(r.stdout)
        (work/(label+'.stderr')).write_bytes(r.stderr)
        assert r.returncode == expected, (label, r.stderr.decode())
        return r

    def rebuild(arch):
        dest = work/('rebuild-'+arch)
        r = run(arch, [sys.executable, source/'tools/build_wia_com_win32.py',
                      '--arch', arch, '--output', dest, *options])
        assert not r.stderr
        current = json.loads((HERE/('build-'+arch)/'build-result.json').read_text())
        rebuilt = json.loads((dest/'build-result.json').read_text())
        assert current['sources'] == rebuilt['sources']
        assert current['artifacts'] == rebuilt['artifacts']
        for name, expected in current['artifacts'].items():
            assert pin((dest/name).read_bytes()) == expected
        return dict(arch=arch, artifacts=rebuilt['artifacts'], byte_identical=True)

    with ThreadPoolExecutor(max_workers=2) as pool:
        builds = list(pool.map(rebuild, ('x86', 'x64')))
    args = [sys.executable, source/'tools/package_wia_scanner.py',
        '--x86-build', work/'rebuild-x86', '--x64-build', work/'rebuild-x64']
    package = work/'repackaged'
    result = run('repackage', [*args, '--output', package])
    assert not result.stderr
    first = HERE/'package-01/m1136-wia-scanner-unsigned.zip'
    second = package/'m1136-wia-scanner-unsigned.zip'
    assert first.read_bytes() == second.read_bytes()
    rejected = work/'rejected-architecture'
    r = run('reject-swapped-architecture', [sys.executable, source/'tools/package_wia_scanner.py',
        '--x86-build', work/'rebuild-x64', '--x64-build', work/'rebuild-x86',
        '--output', rejected], expected=1)
    assert b'Incorrect cross-build receipt' in r.stderr and not rejected.exists()
    r = run('isolated-tests', [sys.executable, '-s', '-E', '-B', '-m', 'unittest',
                             '-v', 'test_wia_com', 'test_wia_installation'])
    assert not r.stdout and b'Ran 8 tests' in r.stderr and r.stderr.endswith(b'\nOK\n')
    for name in names:
        assert (ROOT/name).read_bytes() == files[name] == (source/name).read_bytes(), name
    result = dict(result='PASS-isolated-source-rebuild-and-package', source_files=len(files),
        source_archive=str(archive.relative_to(ROOT)), source_pin=pin(archive.read_bytes()),
        candidate_archive=str(first.relative_to(ROOT)), candidate_pin=pin(first.read_bytes()),
        builds=builds, candidate_byte_identical=True, swapped_architecture_rejected=True,
        isolated_host_tests=8, PE_executions=0, Windows_installations=0,
        catalog_generated=False, driver_complete=False)
    (HERE/'delivery-result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
