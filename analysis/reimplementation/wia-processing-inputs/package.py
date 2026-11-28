"""Package current WIA source/PE artifacts and this increment's evidence."""
from pathlib import Path
import hashlib
import json
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    prior = ROOT/'analysis/reimplementation/wia-item-actions/m1136-wia-item-actions-partial.zip'
    with zipfile.ZipFile(prior) as z:
        names = sorted(n[7:] for n in z.namelist() if n.startswith('source/') and n not in ('source/BUILD.md', 'source/GPL-2.0.txt'))
    payload = {'source/'+n: (ROOT/n).read_bytes() for n in names}
    payload['source/BUILD.md'] = (HERE/'BUILD.md').read_bytes()
    payload['source/GPL-2.0.txt'] = (ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt').read_bytes()
    for arch in ('x86', 'x64'):
        build = json.loads((HERE/('windows-'+arch)/'build-result.json').read_text())
        for name in build['artifacts']:
            payload['windows/'+arch+'/'+name] = (HERE/('windows-'+arch)/name).read_bytes()
        payload['evidence/'+arch+'-build.json'] = (HERE/('windows-'+arch)/'build-result.json').read_bytes()
    for name in ('host-result.json', 'pi-summary.json', 'windows-audit.json', 'original-copy-evidence.json',
                 'filter-registration.json', 'original-unsupported-methods.json'):
        payload['evidence/'+name] = (HERE/name).read_bytes()
    pins = {n: sha((ROOT/n).read_bytes()) for n in names}
    payload['evidence/source-pins.json'] = (json.dumps(pins, indent=2)+'\n').encode()
    manifest = dict(profile='partial-WIA-acquisition-processing-input-compatibility',
                    files={n: dict(bytes=len(b), sha256=sha(b)) for n, b in sorted(payload.items())},
                    image_adjustment_filter_implemented=False, pe_executions=0, physical_scan_executed=False,
                    driver_complete=False)
    payload['manifest.json'] = (json.dumps(manifest, indent=2)+'\n').encode()
    archive = HERE/'m1136-wia-processing-inputs-partial.zip'
    with archive.open('xb') as stream, zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, data in sorted(payload.items()):
            info = zipfile.ZipInfo(name, (2026, 11, 26, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100600 << 16
            z.writestr(info, data, compresslevel=9)
    result = dict(path=str(archive.relative_to(ROOT)), bytes=archive.stat().st_size, sha256=sha(archive.read_bytes()),
                  files=len(payload), source_files=len(names)+2, pe_files=4,
                  image_adjustment_filter_implemented=False, pe_executions=0, driver_complete=False)
    (HERE/'source-pins.json').write_text(json.dumps(pins, indent=2)+'\n')
    (HERE/'package-result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
