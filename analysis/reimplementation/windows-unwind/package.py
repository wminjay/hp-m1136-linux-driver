"""Package current build inputs and twelve PE artifacts without executing them."""
from pathlib import Path
import hashlib
import importlib
import json
import sys
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
BUILDERS = {'com': 'build_wia_com_win32', 'properties': 'build_wia_properties_win32', 'port': 'build_scan_port_win32'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    # Preserve the established C/test closure, refreshing each file from the
    # current tree, and add both standalone builder/client closures explicitly.
    prior = ROOT/'analysis/reimplementation/wia-item-actions/m1136-wia-item-actions-partial.zip'
    with zipfile.ZipFile(prior) as z:
        names = {n[7:] for n in z.namelist() if n.startswith('source/') and n not in ('source/BUILD.md', 'source/GPL-2.0.txt')}
    clients = {'com': 'test_wia_com_windows.c', 'properties': 'test_wia_windows.c', 'port': 'test_scanner_port_windows.c'}
    for role, module in BUILDERS.items():
        builder = importlib.import_module('tools.'+module)
        names.update('driver_reimplementation/native/'+n for n in builder.SOURCES)
        names.update(('tools/'+module+'.py', clients[role]))
    payload = {'source/'+n: (ROOT/n).read_bytes() for n in sorted(names)}
    payload['source/BUILD.md'] = (HERE/'BUILD.md').read_bytes()
    payload['source/GPL-2.0.txt'] = (ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt').read_bytes()
    audit = json.loads((HERE/'audit-result.json').read_text())
    for r in audit['artifacts']:
        payload['windows/'+r['arch']+'/'+r['role']+'/'+r['name']] = (ROOT/r['path']).read_bytes()
    for role in BUILDERS:
        for arch in ('x86', 'x64'):
            payload['evidence/'+role+'-'+arch+'-build.json'] = (HERE/(role+'-'+arch)/'build-result.json').read_bytes()
    payload['evidence/audit-result.json'] = (HERE/'audit-result.json').read_bytes()
    pins = {n: sha((ROOT/n).read_bytes()) for n in sorted(names)}
    payload['evidence/source-pins.json'] = (json.dumps(pins, indent=2)+'\n').encode()
    manifest = dict(profile='partial-wia-and-existing-port-x86-x64',
                    files={n: dict(bytes=len(b), sha256=sha(b)) for n, b in sorted(payload.items())},
                    pe_executions=0, physical_scan_executed=False, driver_complete=False)
    payload['manifest.json'] = (json.dumps(manifest, indent=2)+'\n').encode()
    archive = HERE/'m1136-wia-port-unwind-partial.zip'
    with archive.open('xb') as stream, zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, data in sorted(payload.items()):
            entry = zipfile.ZipInfo(name, (2026, 11, 26, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o100600 << 16
            z.writestr(entry, data, compresslevel=9)
    result = dict(path=str(archive.relative_to(ROOT)), bytes=archive.stat().st_size, sha256=sha(archive.read_bytes()),
                  files=len(payload), source_files=len(names)+2, pe_files=len(audit['artifacts']),
                  pe_executions=0, driver_complete=False)
    (HERE/'source-pins.json').write_text(json.dumps(pins, indent=2)+'\n')
    (HERE/'package-result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
