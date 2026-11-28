"""Prepare private WinPE InfVerif media; never install or load a driver.

The Microsoft verifier stays in the private toolchain cache and is not part
of any source or public driver archive produced by this project.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def pin(data):
    return dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verifier', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--revision', choices=('r1', 'r2', 'r3'), required=True)
    parser.add_argument('--kernel-builds', type=Path, default=HERE.parent/'ews-kernel-legacy/builds-final')
    args = parser.parse_args()
    work = args.output.absolute()
    work.mkdir(mode=0o700, parents=False, exist_ok=False)
    media = work/'media'
    media.mkdir(mode=0o700)
    files = {}

    def add(name, data):
        path = media/name
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.write_bytes(data)
        files[name] = pin(data)

    verifier = args.verifier.read_bytes()
    origin = json.loads(args.verifier.with_name('extraction.json').read_text())
    assert pin(verifier) == {k: origin[k] for k in ('bytes', 'sha256')}
    add('tools/infverif.exe', verifier)
    wia = (ROOT/'driver_reimplementation/native/m1136wia.inf').read_bytes()
    add('cases/wia/m1136wia.inf', wia)
    for arch in ('x86', 'x64'):
        build = HERE.parent/'wia-installation'/('build-'+arch)
        result = json.loads((build/'build-result.json').read_text())
        name = 'm1136_wia2_com_partial.dll'
        data = (build/name).read_bytes()
        assert pin(data) == result['artifacts'][name]
        add('cases/wia/'+arch+'/'+name, data)
    negative = wia.replace(b'ClassGUID={6BDD1FC6-810F-11D0-BEC7-08002BE2092F}', b'ClassGUID=not-a-guid')
    assert negative != wia
    add('cases/negative/bad.inf', negative)
    labels = []
    for target in ('win7-x86-19041', 'win7-x64-19041', 'win10-x86-19041',
                   'win10-x64-19041', 'win10-x64-26100'):
        build = args.kernel_builds/target
        receipt = json.loads((build/'build-result.json').read_text())
        for name, key in (('m1136ews.inf', 'inf'), ('m1136_ews_candidate.sys', 'binary')):
            data = (build/name).read_bytes()
            assert pin(data) == {k: receipt[key][k] for k in ('bytes', 'sha256')}
            add('cases/'+target+'/'+name, data)
        labels.append(target)
    guest = 'X:\\m1136-inf-'+args.revision
    lines = ['@echo off', 'if exist '+guest+'\\nul exit /b 90', 'md '+guest,
        'if errorlevel 1 exit /b 91', 'set "LABDIR='+guest+'"',
        'xcopy "%~dp0cases" "%LABDIR%\\cases" /E /I /Y > "%LABDIR%\\copy.txt"',
        'if errorlevel 1 exit /b 92', 'ver > "%LABDIR%\\summary.txt"',
        'date /t >> "%LABDIR%\\summary.txt"', 'time /t >> "%LABDIR%\\summary.txt"',
        'echo InfVerif=10.0.26100.6584 >> "%LABDIR%\\summary.txt"']
    commands = [('wia-info', '/info', r'wia\m1136wia.inf'),
                ('wia-h', '/h /v', r'wia\m1136wia.inf'),
                ('negative', '/h /v', r'negative\bad.inf')]
    commands += [(target, '/h /v', target+'\\m1136ews.inf') for target in labels]
    for label, flags, name in commands:
        lines += ['echo BEGIN_'+label,
            '"%~dp0tools\\infverif.exe" '+flags+' "%LABDIR%\\cases\\'+name+'" > "%LABDIR%\\'+label+'.txt" 2>&1',
            'echo '+label+'_EXIT=%errorlevel% >> "%LABDIR%\\summary.txt"']
    lines += ['echo END_INFVERIF >> "%LABDIR%\\summary.txt"',
              'type "%LABDIR%\\summary.txt"', 'echo WIA_DETAILS',
              'type "%LABDIR%\\wia-h.txt"', 'echo NEGATIVE_DETAILS',
              'type "%LABDIR%\\negative.txt"']
    add('go.cmd', ('\r\n'.join(lines)+'\r\n').encode('ascii'))
    add('MANIFEST.json', (json.dumps(dict(verifier_origin=origin, files=files,
        scope='Native InfVerif parsing only; no OS install, registration, signing or kernel load'), indent=2)+'\n').encode())
    iso = work/'infcheck.iso'
    command = ['/usr/bin/hdiutil', 'makehybrid', '-iso', '-joliet', '-iso-volume-name',
               'M1136INF'+args.revision[1:], '-joliet-volume-name', 'M1136INF'+args.revision[1:],
               '-o', str(iso), str(media)]
    r = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    (work/'make.stdout').write_bytes(r.stdout)
    (work/'make.stderr').write_bytes(r.stderr)
    assert not r.returncode, r.stderr.decode()
    result = dict(ISO=str(iso), ISO_pin=pin(iso.read_bytes()), payload=files,
                  commands=commands, guest_directory=guest, verifier_origin=origin,
                  install_operations=0, kernel_loads=0, Microsoft_tools_private=True)
    (work/'media-result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(dict(ISO=str(iso), files=len(files), ISO_pin=result['ISO_pin'])))


if __name__ == '__main__':
    main()
