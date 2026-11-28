"""Package synthetic fixtures and independently rebuild from source-only ZIP."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def pin(b):
    return dict(bytes=len(b), sha256=hashlib.sha256(b).hexdigest())


def archive(path, files):
    with zipfile.ZipFile(path, 'x', compression=zipfile.ZIP_DEFLATED) as z:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(name, (2026, 11, 28, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            z.writestr(info, data)


def main():
    sys.path.insert(0, str(ROOT/'tools'))
    import build_twain_native_ui_lab as builder
    work = HERE/'delivery-02'
    work.mkdir(mode=0o700, exist_ok=False)
    names = {'tools/build_twain_native_ui_lab.py', *builder.LAB}
    names.update(str(p.relative_to(ROOT)) for p in (ROOT/'driver_reimplementation/native').glob('*.h'))
    names.update('driver_reimplementation/native/'+s+'.c' for s in builder.STEMS)
    names.update('driver_reimplementation/native/'+s for s in
                 ('scanner_kernel32.def', 'twain_kernel32.def', 'twain_file_kernel32.def'))
    files = {n: (ROOT/n).read_bytes() for n in sorted(names)}
    files['COPYING'] = (ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt').read_bytes()
    files['driver_reimplementation/licenses/FDLIBM-SUN.txt'] = (ROOT/'driver_reimplementation/licenses/FDLIBM-SUN.txt').read_bytes()
    files['BUILD.md'] = (HERE/'BUILD.md').read_bytes()
    files['SOURCE-PINS.json'] = (json.dumps({n: pin(b) for n, b in files.items()}, indent=2)+'\n').encode()
    package = work/'m1136-native-ui-lab-source.zip'
    archive(package, files)
    source = work/'source-only'
    source.mkdir(mode=0o700)
    with zipfile.ZipFile(package) as z:
        assert len(z.namelist()) == len(files)
        for n in z.namelist():
            assert not n.lower().endswith(('.exe', '.ds', '.dll', '.lib', '.obj', '.sys'))
            dest = source/n
            assert dest.resolve().is_relative_to(source.resolve())
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(z.read(n))
    tools = {'clang': '/opt/homebrew/Cellar/llvm/20.1.2/bin/clang',
             'dlltool': '/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-dlltool',
             'linker': '/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link',
             'linker-library-path': '/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib'}

    def rebuild(arch):
        dest = work/('rebuild-'+arch)
        argv = [sys.executable, str(source/'tools/build_twain_native_ui_lab.py'),
                '--arch', arch, '--output', str(dest)]
        for k, v in tools.items():
            argv.extend(['--'+k, v])
        r = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, timeout=180)
        (work/(arch+'.stdout')).write_bytes(r.stdout)
        (work/(arch+'.stderr')).write_bytes(r.stderr)
        assert r.returncode == 0 and not r.stderr, (arch, r.stderr.decode())
        old = json.loads((HERE/('build-02-'+arch)/'build-result.json').read_text())
        new = json.loads((dest/'build-result.json').read_text())
        assert old['sources'] == new['sources']
        assert old['artifacts'] == new['artifacts']
        assert all(c['returncode'] == 0 for c in new['commands'])
        for n, p in old['artifacts'].items():
            assert pin((dest/n).read_bytes()) == p
        return dict(arch=arch, artifacts=new['artifacts'], byte_identical=True, PE_executions=0)

    with ThreadPoolExecutor(max_workers=2) as pool:
        builds = list(pool.map(rebuild, ('x86', 'x64')))
    native = {'README.md': (HERE/'BUILD.md').read_bytes(), 'COPYING': files['COPYING'],
              'FDLIBM-SUN.txt': files['driver_reimplementation/licenses/FDLIBM-SUN.txt']}
    for row in builds:
        for name in row['artifacts']:
            native[row['arch']+'/'+name] = (HERE/('build-02-'+row['arch'])/name).read_bytes()
    native['ARTIFACT-PINS.json'] = (json.dumps({n: pin(b) for n, b in native.items()}, indent=2)+'\n').encode()
    executable = work/'m1136-native-ui-lab-run.zip'
    archive(executable, native)
    for n in names:
        assert files[n] == (ROOT/n).read_bytes() == (source/n).read_bytes(), n
    result = dict(result='PASS-four-reproducible-PEs-not-executed',
                  source_archive=str(package.relative_to(ROOT)), source_pin=pin(package.read_bytes()),
                  source_files=len(files), run_archive=str(executable.relative_to(ROOT)),
                  run_pin=pin(executable.read_bytes()), builds=builds, PE_executions=0,
                  physical_scan=False, driver_complete=False)
    (HERE/'delivery-result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
