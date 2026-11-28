"""Rebuild four PE files from this archive's source without executing them."""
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
        for name, fact in manifest['files'].items():
            data = z.read(name)
            assert len(data) == fact['bytes'] and sha(data) == fact['sha256']
            parts = PurePosixPath(name)
            assert not parts.is_absolute() and '..' not in parts.parts
            if name.startswith('source/'):
                target = work/name
                target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                with target.open('xb') as stream:
                    stream.write(data)
                if name.endswith('.py'):
                    ast.parse(data)
            elif name.startswith('windows/'):
                expected[name] = data
    records, artifacts = [], []
    started = time.monotonic()
    for c in json.loads((HERE/'builds.json').read_text()):
        arch = c['arch']
        argv = c['argv'][:]
        argv[0] = sys.executable
        argv[2] = str(work/'source'/argv[2])
        output = work/arch
        argv[argv.index('--output')+1] = str(output)
        r = subprocess.run(argv, cwd=work/'source', stdin=subprocess.DEVNULL,
                           capture_output=True, close_fds=True, timeout=90)
        (work/(arch+'.stdout')).write_bytes(r.stdout)
        (work/(arch+'.stderr')).write_bytes(r.stderr)
        records.append(dict(arch=arch, argv=argv, wait=r.returncode))
        assert r.returncode == 0 and not r.stderr, r.stderr
        for name in ('m1136_wia2_com_partial.dll', 'test-wia-com.exe'):
            data = (output/name).read_bytes()
            assert data == expected['windows/'+arch+'/'+name]
            artifacts.append(dict(arch=arch, name=name, bytes=len(data), sha256=sha(data), byte_identical=True))
    result = dict(result='four-WIA-PEs-byte-identical-from-packaged-source',
                  archive_sha256=package['sha256'], source_files=package['source_files'],
                  commands=records, artifacts=artifacts, seconds=time.monotonic()-started,
                  vendor_material_required=False, pe_executions=0, driver_complete=False)
    (work/'result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({k: v for k, v in result.items() if k not in ('commands', 'artifacts')}))


if __name__ == '__main__':
    main()
