"""Extract only packaged source and rebuild six PE files without executing them."""
from pathlib import Path, PurePosixPath
import ast
import hashlib
import json
import subprocess
import sys
import time
import zipfile

HERE = Path(__file__).resolve().parent


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    work = HERE/'source-only-rebuild'
    work.mkdir(mode=0o700)
    package = json.loads((HERE/'package-result.json').read_text())
    archive = HERE/'m1136-twain-x86-x64-partial.zip'
    assert sha(archive.read_bytes()) == package['sha256']
    expected = {}
    with zipfile.ZipFile(archive) as z:
        manifest = json.loads(z.read('manifest.json'))
        assert set(z.namelist()) == set(manifest['files']) | {'manifest.json'}
        for name, fact in manifest['files'].items():
            data = z.read(name)
            assert len(data) == fact['bytes'] and sha(data) == fact['sha256']
            if name.startswith('source/'):
                assert not PurePosixPath(name).is_absolute() and '..' not in PurePosixPath(name).parts
                target = work/name
                target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                with target.open('xb') as stream:
                    stream.write(data)
                if name.endswith('.py'):
                    ast.parse(data)
            elif name.startswith('windows/'):
                expected[name] = data
    toolchain = ['--clang', '/opt/homebrew/Cellar/llvm/20.1.2/bin/clang', '--dlltool',
                 '/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-dlltool', '--linker',
                 '/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link', '--linker-library-path',
                 '/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:'
                 '/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:'
                 '/opt/homebrew/Cellar/lz4/1.11.1/lib']
    records = []
    artifacts = []
    started = time.monotonic()
    for arch in ('x86', 'x64'):
        for role, script in [('unbound', 'build_twain_win32.py'), ('bound', 'build_capture_win32.py')]:
            output = work/(role+'-'+arch)
            argv = [sys.executable, '-B', str(work/'source/tools'/script), '--output', str(output), *toolchain]
            if arch != 'x86':
                argv += ['--arch', arch]
            if role == 'unbound':
                argv += ['--client']
            result = subprocess.run(argv, cwd=work/'source', stdin=subprocess.DEVNULL,
                                    capture_output=True, close_fds=True, timeout=90)
            label = role+'-'+arch
            (work/(label+'.stdout')).write_bytes(result.stdout)
            (work/(label+'.stderr')).write_bytes(result.stderr)
            records.append(dict(label=label, argv=argv, wait=result.returncode))
            assert result.returncode == 0 and not result.stderr, result.stderr
            names = ('m1136_twain_capture_partial.ds',) if role == 'bound' else ('m1136_twain_partial.ds', 'test-twain-'+arch+'.exe')
            for name in names:
                data = (output/name).read_bytes()
                assert data == expected['windows/'+arch+'/'+name], name
                artifacts.append(dict(arch=arch, name=name, bytes=len(data), sha256=sha(data), byte_identical=True))
    result = dict(result='six-PE-files-byte-identical-from-packaged-source',
                  archive_sha256=package['sha256'], source_files=package['source_files'],
                  seconds=time.monotonic()-started, commands=records, artifacts=artifacts,
                  vendor_material_required=False, pe_executions=0, driver_complete=False)
    (work/'result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({k: v for k, v in result.items() if k not in ('commands', 'artifacts')}))


if __name__ == '__main__':
    main()
