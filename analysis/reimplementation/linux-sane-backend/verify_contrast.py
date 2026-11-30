"""Compare real scanimage output with frozen contrast vectors over a synthetic worker."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[3]
NATIVE = ROOT / 'driver_reimplementation/native'
WIDTH, HEIGHT = 257, 65


def lookup_tables():
    reference = (ROOT / 'test_capture_contrast_vectors.h').read_text()
    source = re.search(r'contrast_levels\[2\]\[256\]=\{(.*?)\};', reference, re.DOTALL)[1]
    high, low = (bytes(map(int, row.split(','))) for row in re.findall(r'\{([\d,]+)\}', source))
    assert hashlib.sha256(high).hexdigest() == '5e6a89f0268dc05c5648378b327d72a68dbf7d392ee3c08c2007f00eb8da792f'
    assert hashlib.sha256(low).hexdigest() == 'dbc2120ca26f70f361c2fbebf552f0e3b5fe55c8a5fd51ee45cdd4a65b8ae2c1'
    return {0: bytes(range(256)), -683: low, 1000: high}


def run(stage, args):
    tables = lookup_tables()
    log = stage / 'worker.log'
    worker = stage / 'worker'
    worker.write_text(f"""#!/usr/bin/python3
import hashlib, json, struct, sys
mode = sys.argv[1]
components = {{'Gray8': 1, 'RGB8': 3}}[mode]
size = {WIDTH} * {HEIGHT} * components
pixels = (bytes(range(256)) * (size // 256 + 1))[:size]
with open({str(log)!r}, 'a') as stream:
    stream.write(json.dumps([sys.argv[1:], hashlib.sha256(pixels).hexdigest()]) + '\\n')
sys.stdout.buffer.write(struct.pack('>4sIII', b'M113', {WIDTH}, {HEIGHT}, components) + pixels)
""")
    worker.chmod(0o500)
    (stage / 'dll.conf').write_text('m1136\n')
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', '-fPIC', '-shared',
                    '-Wl,-z,defs', '-I', args.sane_include, f'-DM1136_SANE_WORKER="{worker}"',
                    NATIVE/'sane_m1136.c', NATIVE/'scan_contrast.c', '-o', stage/'libsane-m1136.so.1'],
                   check=True, timeout=120)
    library_path = str(stage)
    if os.environ.get('LD_LIBRARY_PATH'):
        library_path += ':' + os.environ['LD_LIBRARY_PATH']
    env = dict(os.environ, SANE_CONFIG_DIR=str(stage), LD_LIBRARY_PATH=library_path, LC_ALL='C')
    command = [args.scanimage, '--device-name=m1136:flatbed', '--format=pnm']
    states = []
    for mode, options, offset, contrast in (
        ('Gray', (), 0, 0),
        ('Gray', ('--contrast=-0.04',), 0, 0),
        ('Gray', ('--brightness=50', '--contrast=-68.34'), 64, -683),
        ('Color', ('--contrast=100',), 0, 1000),
        ('Color', ('--brightness=-100', '--contrast=-68.3'), -254, -683),
        ('Color', ('--preview=yes', '--resolution=600', '--contrast=100'), 0, 1000),
    ):
        child = subprocess.run([*command, '--mode', mode, *options], env=env, capture_output=True,
                               check=True, timeout=30)
        header = re.match(rb'P([56])\n(?:#[^\n]*\n)*(\d+) (\d+)\n255\n', child.stdout)
        components = 1 if mode == 'Gray' else 3
        magic = b'5' if components == 1 else b'6'
        assert header and header.groups() == (magic, str(WIDTH).encode(), str(HEIGHT).encode()), child.stdout[:80]
        size = WIDTH * HEIGHT * components
        original = (bytes(range(256)) * (size // 256 + 1))[:size]
        expected = bytes(tables[contrast][min(255, max(0, value + offset))] for value in original)
        assert child.stdout[header.end():] == expected, (mode, options)
        settings = ['Gray8' if components == 1 else 'RGB8', '150', '0', '0', '1169', '826']
        states.append([settings, hashlib.sha256(original).hexdigest()])
        assert [json.loads(line) for line in log.read_text().splitlines()] == states
        print(mode, options, f'{size} exact delivered bytes and unchanged worker input')

    lineart = subprocess.run([*command, '--mode', 'Lineart', '--contrast=100'],
                             env=env, capture_output=True, timeout=30)
    assert lineart.returncode and not lineart.stdout and b'contrast' in lineart.stderr
    assert [json.loads(line) for line in log.read_text().splitlines()] == states
    print('Lineart rejects contrast before worker launch')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scanimage', default='scanimage')
    parser.add_argument('--sane-include', type=Path, default=Path('/usr/include'))
    with TemporaryDirectory(prefix='m1136-contrast-') as directory:
        run(Path(directory), parser.parse_args())
