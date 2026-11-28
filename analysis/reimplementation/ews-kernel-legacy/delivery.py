"""Create a source-only archive and rebuild all five targets from its contents."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
FILES = [
    'driver_reimplementation/kernel/ews.c',
    'driver_reimplementation/kernel/m1136ews.inf',
    'driver_reimplementation/kernel/README.md',
    'driver_reimplementation/kernel/LICENSE',
    'tools/build_ews_kernel.py',
    'analysis/reimplementation/ews-kernel-legacy/audit_kernel.py',
    'analysis/reimplementation/ews-kernel-legacy/BUILD.md',
]


def pin(data):
    return dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def main():
    output = HERE/'delivery-v2'
    output.mkdir(mode=0o700)
    files = {name: (ROOT/name).read_bytes() for name in FILES}
    files['README.md'] = (
        '# Independent EWS kernel candidate source\n\n'
        'Unvalidated Windows 7/10 x86/x64 build targets. No kernel load, USB,\n'
        'catalog/signature or installation acceptance has been performed.\n'
        'This is not the full replicated driver.\n\n'
        'Read analysis/reimplementation/ews-kernel-legacy/BUILD.md for external\n'
        'toolchain inputs, commands and structural-audit scope. Microsoft WDK/SDK\n'
        'components must be obtained separately under their licenses.\n'
        'Independent kernel/build/audit source is MIT licensed; see\n'
        'driver_reimplementation/kernel/LICENSE.\n\n'
        'Workspace evidence/matrix links in the kernel README refer to the full\n'
        'research workspace; those historical materials are not in this archive.\n'
    ).encode()
    pins = {name: pin(data) for name, data in sorted(files.items())}
    files['SOURCES.json'] = (json.dumps(pins, indent=2, sort_keys=True)+'\n').encode()
    archive = output/'m1136-ews-kernel-source.zip'
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for name, data in sorted(files.items()):
            entry = zipfile.ZipInfo(name, (2026, 11, 27, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o100644 << 16
            bundle.writestr(entry, data)
    os.chmod(archive, 0o600)
    isolated = HERE/'source-only-rebuild-v2'
    isolated.mkdir(mode=0o700)
    with zipfile.ZipFile(archive) as bundle:
        assert set(bundle.namelist()) == set(files)
        assert all(not name.lower().endswith(('.exe', '.dll', '.sys', '.lib', '.iso')) for name in bundle.namelist())
        for name in bundle.namelist():
            data = bundle.read(name)
            assert data == files[name]
            destination = isolated/name
            assert destination.resolve().is_relative_to(isolated.resolve())
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open('xb') as stream:
                stream.write(data)
    builds = HERE/'source-rebuild-builds-v2'
    builds.mkdir(mode=0o700)
    original = json.loads((HERE/'build-target-final.json').read_text())

    def rebuild(row):
        args = list(row['argv'])
        args[0] = sys.executable
        args[1] = str(isolated/'tools/build_ews_kernel.py')
        args[args.index('--output')+1] = str(builds/row['label'])
        result = subprocess.run(args, capture_output=True, timeout=180)
        for stream in ('stdout', 'stderr'):
            (builds/(row['label']+'.'+stream)).write_bytes(getattr(result, stream))
        assert result.returncode == 0, result.stderr.decode(errors='replace')
        audit = subprocess.run([sys.executable, str(isolated/'analysis/reimplementation/ews-kernel-legacy/audit_kernel.py'),
                                str(builds/row['label'])], capture_output=True, timeout=60)
        for stream in ('stdout', 'stderr'):
            (builds/(row['label']+'.audit.'+stream)).write_bytes(getattr(audit, stream))
        assert audit.returncode == 0, audit.stderr.decode(errors='replace')
        matched = {}
        for name in ('m1136_ews_candidate.sys', 'm1136ews.inf'):
            data = (builds/row['label']/name).read_bytes()
            assert data == (HERE/'builds-final'/row['label']/name).read_bytes()
            matched[name] = pin(data)
        obj = (builds/row['label']/'ews.obj').read_bytes()
        original_obj = (HERE/'builds-final'/row['label']/'ews.obj').read_bytes()
        assert obj[:4]+b'\0'*4+obj[8:] == original_obj[:4]+b'\0'*4+original_obj[8:]
        return dict(label=row['label'], argv=args, build_wait=0, audit_wait=0, byte_identical=matched,
                    COFF_object_raw_identical=obj == original_obj,
                    COFF_object_equal_except_TimeDateStamp=True,
                    COFF_object_source_rebuild=pin(obj), COFF_object_original=pin(original_obj))

    with ThreadPoolExecutor(max_workers=2) as pool:
        rebuilt = list(pool.map(rebuild, original))
    result = dict(result='PASS-five-source-only-target-rebuilds', archive=pin(archive.read_bytes()),
                  archive_path=str(archive.relative_to(ROOT)), files=len(files), source_pins=pins,
                  rebuilds=rebuilt, kernel_loads=0, Windows_executions=0, driver_complete=False)
    (HERE/'source-rebuild-result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({k: v for k, v in result.items() if k not in ('source_pins', 'rebuilds')}))


if __name__ == '__main__':
    main()
