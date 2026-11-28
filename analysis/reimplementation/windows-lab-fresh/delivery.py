"""Source-only delivery and six independent PE rebuilds for native GUI fix."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def pin(data):
    return dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def main():
    work = HERE/'source-delivery-01'
    work.mkdir(mode=0o700, exist_ok=False)
    old = json.loads((HERE.parent/'twain-export-staging/checkpoint.json').read_text())['source_package']
    with zipfile.ZipFile(ROOT/old['archive']) as z:
        names = set(json.loads(z.read('SOURCE-PINS.json')))-{'COPYING', 'BUILD.md', 'README.md'}
    names.update(('test_twain_native_ui_lab.h', 'test_twain_native_ui_source.c',
        'test_twain_native_ui_usb.c', 'test_twain_native_ui_windows.c', 'tools/build_twain_native_ui_lab.py'))
    names.update(str(p.relative_to(ROOT)) for p in (ROOT/'driver_reimplementation/native').glob('*.h'))
    files = {name: (ROOT/name).read_bytes() for name in sorted(names)}
    files['COPYING'] = (ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt').read_bytes()
    files['BUILD.md'] = (HERE/'BUILD.md').read_bytes()
    files['README.md'] = b'Independent partial driver source. Native WinPE x64 synthetic User32/GDI check passed 12 flows/36 pages; full Windows, x86, production async/DSM, WIA service and real hardware remain incomplete. Read BUILD.md.\n'
    files['SOURCE-PINS.json'] = (json.dumps({n: pin(b) for n, b in files.items()}, indent=2)+'\n').encode()
    archive = work/'m1136-native-draw-result-source.zip'
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as z:
        for name, data in sorted(files.items()):
            item = zipfile.ZipInfo(name, (2026, 11, 28, 0, 0, 0))
            item.compress_type = zipfile.ZIP_DEFLATED
            item.external_attr = 0o100644 << 16
            z.writestr(item, data)
    source = work/'source-only'
    source.mkdir(mode=0o700)
    with zipfile.ZipFile(archive) as z:
        assert len(z.namelist()) == len(files)
        for name in z.namelist():
            assert not name.lower().endswith(('.exe', '.dll', '.ds', '.sys', '.lib', '.obj', '.iso'))
            p = source/name
            assert p.resolve().is_relative_to(source.resolve())
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(z.read(name))
    options = ['--clang', '/opt/homebrew/Cellar/llvm/20.1.2/bin/clang',
        '--dlltool', '/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-dlltool',
        '--linker', '/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link',
        '--linker-library-path', '/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib']

    def rebuild(row):
        kind, arch = row
        script = 'build_capture_win32.py' if kind == 'capture' else 'build_twain_native_ui_lab.py'
        original = HERE/(('capture-' if kind == 'capture' else 'native-ui-r4-')+arch)
        dest = work/(kind+'-'+arch)
        r = subprocess.run([sys.executable, str(source/'tools'/script), '--arch', arch,
                           '--output', str(dest), *options], stdin=subprocess.DEVNULL,
                           capture_output=True, timeout=180)
        (work/(kind+'-'+arch+'.stdout')).write_bytes(r.stdout)
        (work/(kind+'-'+arch+'.stderr')).write_bytes(r.stderr)
        assert not r.returncode and not r.stderr, (row, r.stderr.decode())
        before = json.loads((original/'build-result.json').read_text())
        after = json.loads((dest/'build-result.json').read_text())
        assert before['sources'] == after['sources'], row
        artifacts = before.get('artifacts', {'m1136_twain_capture_partial.ds':
                     {k: before[k] for k in ('bytes', 'sha256')} if kind == 'capture' else {}})
        for name, expected in artifacts.items():
            assert pin((dest/name).read_bytes()) == expected, (row, name)
        return dict(kind=kind, arch=arch, artifacts=artifacts, byte_identical=True)

    with ThreadPoolExecutor(max_workers=2) as pool:
        builds = list(pool.map(rebuild, [(k, a) for k in ('capture', 'lab') for a in ('x86', 'x64')]))
    r = subprocess.run([sys.executable, '-s', '-E', '-B', '-m', 'unittest', '-v',
                       'test_capture_win32.Bound.test_ui_preview_decoding'], cwd=source,
                      stdin=subprocess.DEVNULL, capture_output=True, timeout=180)
    (work/'isolated.stdout').write_bytes(r.stdout)
    (work/'isolated.stderr').write_bytes(r.stderr)
    assert not r.returncode and b'Ran 1 test' in r.stderr and r.stderr.endswith(b'\nOK\n')
    for name in names:
        assert files[name] == (ROOT/name).read_bytes() == (source/name).read_bytes(), name
    result = dict(result='PASS-source-isolation-and-six-byte-identical-PEs', files=len(files),
        archive=str(archive.relative_to(ROOT)), archive_pin=pin(archive.read_bytes()),
        builds=builds, isolated_methods=1, host_methods=7, WinPE_x64_native_flows=12,
        WinPE_x64_native_pages=36, x86_executed=False, WIA_loaded=False,
        complete_Windows_installed=False, physical_scan=False, driver_complete=False)
    (HERE/'delivery-result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
