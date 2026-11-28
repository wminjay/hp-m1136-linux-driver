"""Rebuild and test only source extracted from this stage's archive."""
from pathlib import Path, PurePosixPath
import ast
import hashlib
import json
import subprocess
import sys
import time
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    work = HERE/'source-only-rebuild'
    work.mkdir(mode=0o700)
    package = json.loads((HERE/'package-result.json').read_text())
    archive = ROOT/package['path']
    assert sha(archive.read_bytes()) == package['sha256']
    expected = {}
    with zipfile.ZipFile(archive) as z:
        manifest = json.loads(z.read('manifest.json'))
        assert set(z.namelist()) == set(manifest['files']) | {'manifest.json'}
        for name, pin in manifest['files'].items():
            data = z.read(name)
            assert len(data) == pin['bytes'] and sha(data) == pin['sha256']
            parts = PurePosixPath(name)
            assert not parts.is_absolute() and '..' not in parts.parts
            if name.startswith('source/'):
                path = work/name
                path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                with path.open('xb') as stream:
                    stream.write(data)
                if name.endswith('.py'):
                    ast.parse(data)
            elif name.startswith('windows/'):
                expected[name] = data
    source = work/'source'
    commands = []
    artifacts = []
    started = time.monotonic()

    def run(label, argv):
        result = subprocess.run(argv, cwd=source, stdin=subprocess.DEVNULL,
                                capture_output=True, close_fds=True, timeout=120)
        (work/(label+'.stdout')).write_bytes(result.stdout)
        (work/(label+'.stderr')).write_bytes(result.stderr)
        commands.append(dict(label=label, argv=argv, wait=result.returncode))
        (work/'commands.json').write_text(json.dumps(commands, indent=2)+'\n')
        assert result.returncode == 0, result.stderr.decode(errors='replace')
        return result

    builds = json.loads((HERE/'builds.json').read_text())
    for c in builds['commands']:
        argv = c['argv'][:]
        argv[0] = sys.executable
        argv[2] = str(source/argv[2])
        output = work/c['label']
        argv[argv.index('--output')+1] = str(output)
        run(c['label'], argv)
        build = json.loads((output/'build-result.json').read_text())
        role, arch = c['label'].split('-')
        for name in build['artifacts']:
            data = (output/name).read_bytes()
            assert data == expected['windows/'+arch+'/'+role+'/'+name]
            artifacts.append(dict(role=role, arch=arch, name=name, bytes=len(data), sha256=sha(data), byte_identical=True))
    tests = run('source-tests', [sys.executable, '-B', '-m', 'unittest', '-v',
                               'test_wia_com', 'test_wia_acquire', 'test_scanner_capture_port', 'test_wia_item_actions'])
    assert b'Ran 8 tests' in tests.stderr and tests.stderr.rstrip().endswith(b'OK') and not tests.stdout
    result = dict(result='twelve-PEs-rebuilt-byte-identical-and-eight-source-tests-passed',
                  archive_sha256=package['sha256'], source_files=package['source_files'],
                  artifacts=artifacts, commands=commands, source_tests=8, seconds=time.monotonic()-started,
                  vendor_material_required=False, pe_executions=0, usb_opened=False,
                  windows_service_executions=0, physical_scan_executed=False, driver_complete=False)
    (work/'result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({k: v for k, v in result.items() if k not in ('artifacts', 'commands')}))


if __name__ == '__main__':
    main()
