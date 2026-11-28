"""Build a source-complete partial TWAIN file-transfer artifact ZIP from verified local files."""
from pathlib import Path
import hashlib
import json
import zipfile
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
from tools.build_capture_win32 import SOURCES as CAPTURE
from tools.build_twain_win32 import SOURCES as UNBOUND

payload = {}
for name in sorted(set(CAPTURE+UNBOUND)):
    payload['source/driver_reimplementation/native/'+name] = (ROOT/'driver_reimplementation/native'/name).read_bytes()
for name in ('test_twain_core.c', 'test_twain_core.py', 'test_twain_scan_settings.c', 'test_twain_scan_settings.py',
             'test_twain_native.c', 'test_twain_native.py', 'test_twain_file.c', 'test_twain_file.py', 'test_twain_bmp_reference.py', 'test_twain_dib_reference.py', 'test_twain_settings_bridge.c',
             'test_twain_settings_reference.py', 'test_capture_win32.c', 'test_capture_win32.py', 'test_twain_windows.c',
             'tools/build_capture_win32.py', 'tools/build_twain_win32.py'):
    payload['source/'+name] = (ROOT/name).read_bytes()
for prefix in ('', 'source/'):
    payload[prefix+'BUILD.md'] = (HERE/'package/BUILD.md').read_bytes()
    with zipfile.ZipFile(ROOT/'analysis/reimplementation/twain-settings/m1136-twain-settings-partial.zip') as previous:
        payload[prefix+'GPL-2.0.txt'] = previous.read('GPL-2.0.txt')
for directory, name in [('windows-x86', 'm1136_twain_capture_partial.ds'), ('unbound-x86', 'm1136_twain_partial.ds'), ('unbound-x86', 'test-twain-x86.exe')]:
    payload[name] = (HERE/directory/name).read_bytes()
for label, directory in [('bound', 'windows-x86'), ('unbound', 'unbound-x86')]:
    for name in ('build-result.json', 'static-verification.json', 'DS_Entry-prefix.asm'):
        payload['evidence/'+label+'-'+name] = (HERE/directory/name).read_bytes()
for name, path in [('original-contract.json', HERE/'original-contract.json'), ('header-oracle.json', HERE/'header-oracle/result.json'),
                   ('host-result.json', HERE/'validation-20261126-142623/result.json'),
                   ('pi-result.json', HERE/json.loads((HERE/'revision-verification.json').read_text())['pi']/'ssh.stdout'),
                   ('revision-verification.json', HERE/'revision-verification.json')]:
    payload['evidence/'+name] = path.read_bytes()
manifest = dict(result='partial-twain-file-transfer-source-complete-package',
                files={name: dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest()) for name, data in sorted(payload.items())},
                default_transfer='native for bound DS; file/memory selectable; fixed memory for unbound DS',
                pe_executions=0, physical_scan_executed=False, driver_complete=False)
payload['manifest.json'] = (json.dumps(manifest, indent=2)+'\n').encode()
path = HERE/'m1136-twain-file-partial.zip'
with zipfile.ZipFile(path, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
    for name, data in sorted(payload.items()):
        info = zipfile.ZipInfo(name, date_time=(2026, 11, 26, 0, 0, 0));info.compress_type=zipfile.ZIP_DEFLATED
        info.external_attr=0o100644<<16;archive.writestr(info, data)
result = dict(path=str(path.relative_to(ROOT)), files=len(payload), bytes=path.stat().st_size,
              sha256=hashlib.sha256(path.read_bytes()).hexdigest(), source_files=sum(name.startswith('source/') for name in payload),
              pe_executions=0, physical_scan_executed=False, driver_complete=False)
(HERE/'package-result.json').write_text(json.dumps(result, indent=2)+'\n')
print(json.dumps(result))
