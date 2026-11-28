"""Create this stage's fixed source/PE inventory without executing a PE."""
from pathlib import Path
import hashlib
import json
import sys
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
from tools.build_capture_win32 import SOURCES as BOUND
from tools.build_twain_win32 import SOURCES as UNBOUND

EXTRA = ('tools/build_twain_win32.py', 'tools/build_capture_win32.py', 'test_twain_windows.c',
         'test_capture_win32.c', 'test_capture_win32.py', 'test_twain_core.c', 'test_twain_core.py',
         'test_twain_scan_settings.c', 'test_twain_scan_settings.py', 'test_twain_native.c',
         'test_twain_native.py', 'test_twain_file.c', 'test_twain_file.py', 'test_twain_bmp_reference.py',
         'test_twain_dib_reference.py', 'test_twain_settings_reference.py', 'test_twain_settings_bridge.c')
SOURCES = tuple(sorted(set(EXTRA) | {'driver_reimplementation/native/'+n for n in BOUND+UNBOUND}))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    files = {'source/'+n: (ROOT/n).read_bytes() for n in SOURCES}
    files['source/BUILD.md'] = (HERE/'BUILD.md').read_bytes()
    files['source/GPL-2.0.txt'] = (ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt').read_bytes()
    for arch in ('x86', 'x64'):
        suffix = '-final' if arch == 'x64' else ''
        for role, names in [('unbound', ('m1136_twain_partial.ds', 'test-twain-'+arch+'.exe')),
                            ('bound', ('m1136_twain_capture_partial.ds',))]:
            for name in names:
                files['windows/'+arch+'/'+name] = (HERE/(role+'-'+arch+suffix)/name).read_bytes()
    for name, path in [('header-oracle.json', 'header-oracle/result.json'), ('pe-audit.json', 'pe-audit-final.json'),
                       ('unwind-check.json', 'unwind-check.json'), ('host-tests.json', 'host-tests.json'),
                       ('coordinate-tests.json', 'coordinate-tests.json'), ('pi-summary.json', 'pi-summary.json')]:
        files['evidence/'+name] = (HERE/path).read_bytes()
    for arch in ('x86', 'x64'):
        suffix = '-final' if arch == 'x64' else ''
        for role in ('unbound', 'bound'):
            files['evidence/'+role+'-'+arch+'-build.json'] = (HERE/(role+'-'+arch+suffix)/'build-result.json').read_bytes()
    manifest = dict(profile='partial-twain-x86-x64', pe_executions=0, physical_scan_executed=False,
                    driver_complete=False, files={n: dict(bytes=len(b), sha256=sha(b)) for n, b in sorted(files.items())})
    files['manifest.json'] = (json.dumps(manifest, indent=2)+'\n').encode()
    archive = HERE/'m1136-twain-x86-x64-partial.zip'
    with archive.open('xb') as stream, zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, data in sorted(files.items()):
            entry = zipfile.ZipInfo(name, (2026, 11, 26, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o100600 << 16
            z.writestr(entry, data, compresslevel=9)
    data = archive.read_bytes()
    result = dict(path=str(archive.relative_to(ROOT)), bytes=len(data), sha256=sha(data),
                  files=len(files), source_files=len(SOURCES)+2,
                  pe_files=sum(n.startswith('windows/') for n in files),
                  pe_executions=0, driver_complete=False)
    (HERE/'source-pins.json').write_text(json.dumps({n: sha((ROOT/n).read_bytes()) for n in SOURCES}, indent=2)+'\n')
    (HERE/'package-result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
