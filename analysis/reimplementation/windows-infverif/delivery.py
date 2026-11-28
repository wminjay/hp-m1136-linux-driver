"""Package the INF repair and verify source-only assembly without recompiling C."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def pin(data):
    return dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def main():
    sys.path.insert(0, str(ROOT))
    from tools.build_wia_com_win32 import SOURCES
    work = HERE/'delivery-01'
    work.mkdir(mode=0o700, exist_ok=False)
    names = {'driver_reimplementation/native/'+n for n in SOURCES}
    names.update(('driver_reimplementation/native/m1136wia.inf',
        'driver_reimplementation/WINDOWS-SCANNER.md', 'tools/build_wia_com_win32.py',
        'tools/package_wia_scanner.py', 'test_wia_com_windows.c', 'test_wia_com.py',
        'test_wia_installation.py', 'test_wia_com.c',
        'analysis/reimplementation/windows-infverif/REPORT.md'))
    pending = ['test_wia_com.c']
    while pending:
        name = pending.pop()
        for child in re.findall(r'^#include "(test_[^"]+\.c)"', (ROOT/name).read_text(), re.M):
            if child not in names:
                names.add(child)
                pending.append(child)
    files = {n: (ROOT/n).read_bytes() for n in sorted(names)}
    license_name = 'driver_reimplementation/licenses/JBIG-GPL-2.0.txt'
    files[license_name] = files['COPYING'] = (ROOT/license_name).read_bytes()
    files['README.md'] = b'Independent partial WIA2 desktop scanner candidate. INF checked with native InfVerif /h /v, with one empty Events warning. No CAT, signature or Windows installation qualification. See driver_reimplementation/WINDOWS-SCANNER.md. C modules are unchanged; this delivery validates installation metadata and assembly. Build DLLs with tools/build_wia_com_win32.py and package with tools/package_wia_scanner.py (requires pefile).\n'
    files['SOURCE-PINS.json'] = (json.dumps({n: pin(b) for n,b in files.items()},indent=2)+'\n').encode()
    archive = work/'m1136-wia-inf-repair-source.zip'
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for name,data in sorted(files.items()):
            info=zipfile.ZipInfo(name,(2026,11,28,0,0,0))
            info.compress_type=zipfile.ZIP_DEFLATED
            info.external_attr=0o100644 << 16
            z.writestr(info,data)
    source=work/'source-only'
    source.mkdir(mode=0o700)
    with zipfile.ZipFile(archive) as z:
        assert len(z.namelist()) == len(files)
        for name in z.namelist():
            assert not name.endswith(('.exe','.dll','.sys','.obj','.lib','.cat'))
            dest=source/name
            assert dest.resolve().is_relative_to(source.resolve())
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(z.read(name))

    def run(label, argv, cwd, expected=0):
        r=subprocess.run(list(map(str,argv)),cwd=cwd,stdin=subprocess.DEVNULL,
                         capture_output=True,timeout=60)
        (work/(label+'.stdout')).write_bytes(r.stdout)
        (work/(label+'.stderr')).write_bytes(r.stderr)
        assert r.returncode == expected,(label,r.stderr.decode())
        return r

    # Metadata-only change: reuse verified DLL receipts instead of recompiling C.
    builds=HERE.parent/'wia-installation'
    args=['--x86-build',builds/'build-x86','--x64-build',builds/'build-x64']
    first=work/'candidate-current'
    second=work/'candidate-isolated'
    for label,tree,out in (('package-current',ROOT,first),('package-isolated',source,second)):
        r=run(label,[sys.executable,tree/'tools/package_wia_scanner.py',*args,'--output',out],tree)
        assert not r.stderr
    a=first/'m1136-wia-scanner-unsigned.zip'
    b=second/'m1136-wia-scanner-unsigned.zip'
    assert a.read_bytes() == b.read_bytes()
    r=run('isolated-installation-tests',[sys.executable,'-s','-E','-B','-m',
          'unittest','-v','test_wia_installation'],source)
    assert not r.stdout and b'Ran 6 tests' in r.stderr and r.stderr.endswith(b'\nOK\n')
    final=json.loads((HERE/'media-r2.json').read_text())
    candidate=json.loads((first/'result.json').read_text())
    assert candidate['files']['m1136wia.inf'] == final['payload']['cases/wia/m1136wia.inf']
    for arch in ('x86','x64'):
        name=arch+'/m1136_wia2_com_partial.dll'
        assert candidate['files'][name] == final['payload']['cases/wia/'+name]
    for name in names:
        assert (ROOT/name).read_bytes() == files[name] == (source/name).read_bytes(),name
    result=dict(result='PASS-source-only-metadata-and-assembly',
        source_archive=str(archive.relative_to(ROOT)),source_pin=pin(archive.read_bytes()),
        source_files=len(files),candidate_archive=str(a.relative_to(ROOT)),
        candidate_pin=pin(a.read_bytes()),isolated_candidate_byte_identical=True,
        native_checked_INF_byte_identical=True,DLLs_reused_from='analysis/reimplementation/wia-installation',
        C_rebuilds=0,isolated_installation_tests=6,PE_executions_by_delivery=0,
        catalogs_generated=0,Windows_installs=0,driver_complete=False)
    (HERE/'delivery-result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__ == '__main__':
    main()
