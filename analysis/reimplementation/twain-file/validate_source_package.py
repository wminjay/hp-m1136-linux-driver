"""Rebuild and test source extracted from the ZIP, without vendor files or PE execution."""
from pathlib import Path, PurePosixPath
import hashlib
import json
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
work = HERE/'independent-source-validation'
work.mkdir(exist_ok=False)
archive_path = HERE/'m1136-twain-file-partial.zip'
records = []


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(label, args, cwd):
    result = subprocess.run(list(map(str, args)), cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True,
                            close_fds=True, timeout=120)
    (work/(label+'.stdout')).write_bytes(result.stdout)
    (work/(label+'.stderr')).write_bytes(result.stderr)
    records.append(dict(label=label, argv=list(map(str, args)), wait=result.returncode))
    (work/'commands.json').write_text(json.dumps(records, indent=2)+'\n')
    assert result.returncode == 0, result.stderr.decode(errors='replace')


with tempfile.TemporaryDirectory(prefix='m1136-file-source-only-') as temporary:
    fresh = Path(temporary)
    with zipfile.ZipFile(archive_path) as archive:
        manifest = json.loads(archive.read('manifest.json'))
        assert set(archive.namelist()) == set(manifest['files'])|{'manifest.json'}
        source_files = 0
        for name, pin in manifest['files'].items():
            data = archive.read(name)
            assert len(data) == pin['bytes'] and sha(data) == pin['sha256']
            relative = PurePosixPath(name)
            assert not relative.is_absolute() and '..' not in relative.parts
            if relative.parts[0] == 'source':
                assert not name.endswith(('.ds', '.dll', '.exe', '.obj', '.lib'))
                target = fresh/name;target.parent.mkdir(parents=True, exist_ok=True);target.write_bytes(data);source_files += 1
        root = fresh/'source'
        flags = ['--clang', '/opt/homebrew/Cellar/llvm/20.1.2/bin/clang', '--dlltool', '/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-dlltool',
                 '--linker', '/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link', '--linker-library-path',
                 '/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib']
        run('build-bound', [sys.executable, '-B', root/'tools/build_capture_win32.py', '--output', fresh/'bound', *flags], root)
        run('build-unbound', [sys.executable, '-B', root/'tools/build_twain_win32.py', '--output', fresh/'unbound', '--client', *flags], root)
        comparisons = {}
        for directory, name in [('bound', 'm1136_twain_capture_partial.ds'), ('unbound', 'm1136_twain_partial.ds'), ('unbound', 'test-twain-x86.exe')]:
            data = (fresh/directory/name).read_bytes();assert data == archive.read(name)
            comparisons[name] = dict(bytes=len(data), sha256=sha(data), byte_identical=True)
        modules = ['test_twain_core', 'test_twain_scan_settings', 'test_twain_native', 'test_twain_file', 'test_capture_win32', 'test_twain_settings_reference', 'test_twain_dib_reference', 'test_twain_bmp_reference']
        run('source-tests', [sys.executable, '-B', '-m', 'unittest', '-v', *modules], root)
        tests = (work/'source-tests.stderr').read_text();assert 'Ran 15 tests' in tests and tests.rstrip().endswith('OK')
result = dict(result='zip-source-only-three-pe-rebuild-and-tests-passed', archive_sha256=sha(archive_path.read_bytes()),
              source_files=source_files, binaries=comparisons, commands=records, python_tests=15, dib_decode_cases=192, bmp_decode_cases=192,
              math_reference_cases=12917, vendor_materials_required=False, pe_executions=0, physical_scan_executed=False, driver_complete=False)
(work/'result.json').write_text(json.dumps(result, indent=2)+'\n')
print(json.dumps({key: value for key, value in result.items() if key != 'commands'}))
