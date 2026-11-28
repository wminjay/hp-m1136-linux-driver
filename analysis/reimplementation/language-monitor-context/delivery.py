"""Create a GPL source-only bundle and independently rebuild its eight PEs."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent


def pin(data):
    return dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def main():
    inputs = set(json.loads((HERE/'pi-model-v3/source-pins.json').read_text()))
    inputs.update({'tools/build_language_monitor_ipc_win32.py',
                   'tools/build_language_monitor_factory_win32.py',
                   'test_language_monitor_ipc_windows.c',
                   'test_language_monitor_factory_windows.c',
                   'driver_reimplementation/licenses/JBIG-GPL-2.0.txt'})

    def python_source(name):
        if name in inputs:
            return
        inputs.add(name)
        for node in ast.walk(ast.parse((ROOT/name).read_text())):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith('test_'):
                python_source(node.module+'.py')

    for name in ('test_language_monitor_context.py', 'test_language_monitor_ipc.py',
                 'test_language_monitor_factory.py'):
        python_source(name)
    files = {name: (ROOT/name).read_bytes() for name in sorted(inputs)}
    files['BUILD.md'] = (HERE/'BUILD.md').read_bytes()
    files['README.md'] = b'Partial independent language-monitor context source. Read BUILD.md for build commands, layout ABI 2, licensing and remaining work. No Windows execution or complete driver acceptance is claimed.\n'
    files['SOURCE-PINS.json'] = (json.dumps({name: pin(data) for name, data in files.items()}, indent=2)+'\n').encode()
    delivery = HERE/'delivery'
    delivery.mkdir(mode=0o700)
    archive = delivery/'m1136-language-monitor-context-source.zip'
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for name, data in sorted(files.items()):
            item = zipfile.ZipInfo(name, (2026,11,27,0,0,0))
            item.compress_type = zipfile.ZIP_DEFLATED
            item.external_attr = 0o100644 << 16
            bundle.writestr(item, data)
    os.chmod(archive, 0o600)
    source = HERE/'source-only-rebuild'
    source.mkdir(mode=0o700)
    with zipfile.ZipFile(archive) as bundle:
        assert set(bundle.namelist()) == set(files)
        assert not any(name.lower().endswith(('.dll','.exe','.sys','.lib','.iso')) for name in bundle.namelist())
        for name in bundle.namelist():
            data = bundle.read(name)
            assert data == files[name]
            path = source/name
            assert path.resolve().is_relative_to(source.resolve())
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('xb') as stream:
                stream.write(data)
    output = HERE/'source-rebuild-builds'
    output.mkdir(mode=0o700)
    rows = json.loads((HERE/'build-final-results.json').read_text())

    def rebuild(row):
        args = list(row['argv'])
        args[0] = sys.executable
        args[1] = str(source/'tools'/Path(args[1]).name)
        work = output/row['label']
        args[args.index('--output')+1] = str(work)
        result = subprocess.run(args, capture_output=True, timeout=180)
        for stream in ('stdout','stderr'):
            (output/(row['label']+'.'+stream)).write_bytes(getattr(result, stream))
        assert result.returncode == 0, result.stderr.decode(errors='replace')
        original = HERE/'builds-final'/row['label']
        built = json.loads((work/'build-result.json').read_text())
        old = json.loads((original/'build-result.json').read_text())
        assert built['sources'] == old['sources']
        assert built['artifacts'] == old['artifacts']
        for name, expected in built['artifacts'].items():
            assert pin((work/name).read_bytes()) == expected
            assert (work/name).read_bytes() == (original/name).read_bytes()
        return dict(label=row['label'], argv=args, wait=0, artifacts=built['artifacts'],
                    source_pins_match=True, PE_byte_identical=True)

    with ThreadPoolExecutor(max_workers=2) as pool:
        rebuilt = list(pool.map(rebuild, rows))
    result = dict(result='PASS-source-only-eight-PE-rebuild', archive=pin(archive.read_bytes()),
        path=str(archive.relative_to(ROOT)), files=len(files), build_groups=rebuilt,
        Windows_executions=0, driver_complete=False)
    (HERE/'source-rebuild-result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='build_groups'}))


if __name__=='__main__':
    main()
