"""Exercise the private Gray8 strip preset through scanimage and modeled acquisition."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[3]
NATIVE = ROOT / 'driver_reimplementation/native'
PROFILE = 'gray-1200-right-strip-capture-v1'
PRESET = '--gray-1200-right-strip'
WORKER_ARGS = ['Gray8', '1200', '0', '750', '1169', '850', '--profile', PROFILE]
PGM_SHA256 = 'be216e4aa5a426cd6f85b06fa97613d70787bdab5378fff6e3446586bfbd0f82'
WIDTH, ROWS = 1200, 14028


def modeled_worker(stage):
    sys.path.insert(0, str(ROOT))
    from driver_reimplementation import scanner_linux
    from driver_reimplementation.scanner_capture_run import plan
    from driver_reimplementation.scanner_transport_simulation import ManualClock
    from test_scan_capture_gray1200_strip import RECT, TEMPLATE, model_capture
    from tools import scan_capture_verify, scan_sane_worker

    assert sys.argv[1:] == WORKER_ARGS, sys.argv[1:]
    with (stage / 'worker.log').open('a') as log:
        print(json.dumps(sys.argv[1:]), file=log)
    authorization = Mock()
    with TemporaryDirectory(dir=stage) as directory, patch.object(
            scanner_linux, 'Library', side_effect=AssertionError('native library forbidden')), patch.object(
            scanner_linux, 'LinuxBackend', side_effect=AssertionError('native scanner forbidden')):
        output = Path(directory) / 'capture'
        prepared = plan(TEMPLATE, RECT, mode='Gray8', dpi=1200, profile=PROFILE)
        receipt, expected, capture = model_capture(output, ManualClock(), authorization)
        authorization.assert_called_once_with()
        proof = scan_capture_verify.verify_evidence(
            output, receipt, prepared, expected_ids=(os.geteuid(), os.getegid()))
        assert not capture.spill and proof['classification'] == 'known-scan-normal'
        assert proof['pgm_sha256'] == expected == PGM_SHA256
        assert (proof['width'], proof['height']) == (WIDTH, ROWS)
        scan_sane_worker.send_pixels(output, receipt, 'Gray8', sys.stdout.buffer, profile=PROFILE)
        (stage / 'verified.json').write_text(json.dumps(proof, sort_keys=True) + '\n')


def pgm_digest(path):
    digest = hashlib.sha256(f'P5\n{WIDTH} {ROWS}\n255\n'.encode('ascii'))
    with path.open('rb') as pgm:
        assert pgm.readline(256) == b'P5\n'
        dimensions = pgm.readline(256)
        while dimensions.startswith(b'#'):
            dimensions = pgm.readline(256)
        assert dimensions == f'{WIDTH} {ROWS}\n'.encode('ascii')
        assert pgm.readline(256) == b'255\n'
        size = 0
        for block in iter(lambda: pgm.read(64 * 1024), b''):
            size += len(block)
            assert size <= WIDTH * ROWS
            digest.update(block)
        assert size == WIDTH * ROWS
    return digest.hexdigest()


def replay(stage, args):
    worker = stage / 'model-worker'
    worker.write_text(f"""#!/usr/bin/python3 -B
import runpy
from pathlib import Path
runpy.run_path({str(Path(__file__).resolve())!r})['modeled_worker'](Path({str(stage)!r}))
""")
    worker.chmod(0o500)
    (stage / 'dll.conf').write_text('m1136\n')
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', '-fPIC', '-shared',
                    '-Wl,-z,defs', '-I', args.sane_include, '-DM1136_SANE_1200_GRAY_STRIP=1',
                    '-DM1136_SANE_1200_GRAY_ROI=1', f'-DM1136_SANE_WORKER="{worker}"',
                    NATIVE / 'sane_m1136.c', NATIVE / 'scan_contrast.c',
                    '-o', stage / 'libsane-m1136.so.1'], check=True, timeout=120)
    env = dict(os.environ, SANE_CONFIG_DIR=str(stage), LD_LIBRARY_PATH=str(stage), LC_ALL='C')
    command = [args.scanimage, '--device-name=m1136:flatbed', '--format=pnm']

    def run(*options, stdout=subprocess.PIPE):
        return subprocess.run([*command, *options], env=env, stdout=stdout,
                              stderr=subprocess.PIPE, timeout=300)

    for options, shows_1200 in (((), False), ((PRESET,), True), (('--gray-1200-roi',), True)):
        request = run(*options, '--help')
        assert request.returncode == 0, request.stderr
        rate = re.search(rb'^ +--resolution (.*)$', request.stdout, re.MULTILINE)
        assert rate and (b'1200' in rate[1]) == shows_1200, request.stdout
        assert b'invalid option caps' not in request.stderr, request.stderr

    negatives = (
        ('resolution-before-preset', '--resolution=1200', PRESET),
        ('color', '--mode=Color', PRESET, '--resolution=1200'),
        ('preview', PRESET, '--resolution=1200', '--preview=yes'),
        ('changed-width', PRESET, '--resolution=1200', '-x26'),
        ('changed-preset', '--gray-1200-roi', '--resolution=1200', PRESET),
    )
    for name, *options in negatives:
        request = run(*options)
        assert request.returncode and not request.stdout and not (stage / 'worker.log').exists(), (
            name, request.returncode, request.stderr)
    print(f'{len(negatives)} invalid requests stopped before worker')

    output = stage / 'scanimage.pgm'
    with output.open('wb') as pgm:
        request = run('--mode=Gray', PRESET, '--resolution=1200', stdout=pgm)
    assert request.returncode == 0, request.stderr
    assert (stage / 'worker.log').read_text().splitlines() == [json.dumps(WORKER_ARGS)]
    proof = json.loads((stage / 'verified.json').read_text())
    assert pgm_digest(output) == proof['pgm_sha256'] == PGM_SHA256
    print(f'scanimage Gray8 {WIDTH} x {ROWS}: {WIDTH * ROWS} exact pixels, {proof["file_count"]} verified files')
    print(f'Canonical PGM SHA-256 {PGM_SHA256}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scanimage', default='scanimage')
    parser.add_argument('--sane-include', type=Path, default=Path('/usr/include'))
    assert not Path('/dev/bus/usb').exists(), 'Run the replay without access to USB devices'
    with TemporaryDirectory(prefix='m1136-sane-gray-strip-') as directory:
        replay(Path(directory), parser.parse_args())
