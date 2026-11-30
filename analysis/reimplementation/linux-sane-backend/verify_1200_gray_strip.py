"""Exercise the private 1200 dpi strip presets through scanimage and modeled acquisition."""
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
RGB_PROFILE = 'rgb-1200-bottom-strip-capture-v1'
RGB_PRESET = '--rgb-1200-bottom-strip'
RGB_WORKER_ARGS = ['RGB8', '1200', '1069', '0', '1169', '850', '--profile', RGB_PROFILE]
PPM_SHA256 = '0b7a1dba32d5af844513b49f0a7c285215e968fcc0629bca471831411da42622'
RGB_WIDTH, RGB_ROWS = 10200, 1200


def modeled_worker(stage, *, rgb=False):
    sys.path.insert(0, str(ROOT))
    from driver_reimplementation import scanner_linux
    from driver_reimplementation.scanner_capture_run import plan
    from driver_reimplementation.scanner_transport_simulation import ManualClock
    from tools import scan_capture_verify, scan_sane_worker

    if rgb:
        from test_scan_capture_rgb1200_strip import RECT, TEMPLATE, model_capture
        arguments, expected_digest, key, dimensions = RGB_WORKER_ARGS, PPM_SHA256, 'ppm_sha256', (RGB_WIDTH, RGB_ROWS)
    else:
        from test_scan_capture_gray1200_strip import RECT, TEMPLATE, model_capture
        arguments, expected_digest, key, dimensions = WORKER_ARGS, PGM_SHA256, 'pgm_sha256', (WIDTH, ROWS)
    mode, profile = arguments[0], arguments[-1]
    assert sys.argv[1:] == arguments, sys.argv[1:]
    with (stage / 'worker.log').open('a') as log:
        print(json.dumps(sys.argv[1:]), file=log)
    authorization = Mock()
    with TemporaryDirectory(dir=stage) as directory, patch.object(
            scanner_linux, 'Library', side_effect=AssertionError('native library forbidden')), patch.object(
            scanner_linux, 'LinuxBackend', side_effect=AssertionError('native scanner forbidden')):
        output = Path(directory) / 'capture'
        prepared = plan(TEMPLATE, RECT, mode=mode, dpi=1200, profile=profile)
        receipt, expected, capture = model_capture(output, ManualClock(), authorization)
        authorization.assert_called_once_with()
        proof = scan_capture_verify.verify_evidence(
            output, receipt, prepared, expected_ids=(os.geteuid(), os.getegid()))
        assert not capture.spill and proof['classification'] == 'known-scan-normal'
        assert proof[key] == expected == expected_digest
        assert (proof['width'], proof['height']) == dimensions
        scan_sane_worker.send_pixels(output, receipt, mode, sys.stdout.buffer, profile=profile)
        (stage / 'verified.json').write_text(json.dumps(proof, sort_keys=True) + '\n')


def pnm_digest(path, width, rows, *, rgb=False):
    magic = b'P6\n' if rgb else b'P5\n'
    extent = f'{width} {rows}\n'.encode('ascii')
    pixel_bytes = width * rows * (3 if rgb else 1)
    digest = hashlib.sha256(magic + extent + b'255\n')
    with path.open('rb') as pnm:
        assert pnm.readline(256) == magic
        dimensions = pnm.readline(256)
        while dimensions.startswith(b'#'):
            dimensions = pnm.readline(256)
        assert dimensions == extent and pnm.readline(256) == b'255\n'
        size = 0
        for block in iter(lambda: pnm.read(64 * 1024), b''):
            size += len(block)
            assert size <= pixel_bytes
            digest.update(block)
        assert size == pixel_bytes
    return digest.hexdigest()


def replay(stage, args):
    if args.rgb_bottom_strip:
        mode, other_mode, option = '--mode=Color', '--mode=Gray', RGB_PRESET
        arguments, expected_digest, key = RGB_WORKER_ARGS, PPM_SHA256, 'ppm_sha256'
        width, rows, label = RGB_WIDTH, RGB_ROWS, 'RGB8'
    else:
        mode, other_mode, option = '--mode=Gray', '--mode=Color', PRESET
        arguments, expected_digest, key = WORKER_ARGS, PGM_SHA256, 'pgm_sha256'
        width, rows, label = WIDTH, ROWS, 'Gray8'
    worker = stage / 'model-worker'
    worker.write_text(f"""#!/usr/bin/python3 -B
import runpy
from pathlib import Path
runpy.run_path({str(Path(__file__).resolve())!r})['modeled_worker'](Path({str(stage)!r}), rgb={args.rgb_bottom_strip!r})
""")
    worker.chmod(0o500)
    (stage / 'dll.conf').write_text('m1136\n')
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', '-fPIC', '-shared',
                    '-Wl,-z,defs', '-I', args.sane_include, '-DM1136_SANE_1200_GRAY_STRIP=1',
                    *(['-DM1136_SANE_1200_RGB_STRIP=1'] if args.rgb_bottom_strip else []),
                    '-DM1136_SANE_1200_GRAY_ROI=1', f'-DM1136_SANE_WORKER="{worker}"',
                    NATIVE / 'sane_m1136.c', NATIVE / 'scan_contrast.c',
                    '-o', stage / 'libsane-m1136.so.1'], check=True, timeout=120)
    env = dict(os.environ, SANE_CONFIG_DIR=str(stage), LD_LIBRARY_PATH=str(stage), LC_ALL='C')
    command = [args.scanimage, '--device-name=m1136:flatbed', '--format=pnm']

    def run(*options, stdout=subprocess.PIPE):
        return subprocess.run([*command, *options], env=env, stdout=stdout,
                              stderr=subprocess.PIPE, timeout=300)

    for options, shows_1200 in (((mode,), False), ((mode, option), True), (('--gray-1200-roi',), True)):
        request = run(*options, '--help')
        assert request.returncode == 0, request.stderr
        rate = re.search(rb'^ +--resolution (.*)$', request.stdout, re.MULTILINE)
        assert rate and (b'1200' in rate[1]) == shows_1200, request.stdout
        assert b'invalid option caps' not in request.stderr, request.stderr

    negatives = (
        ('resolution-before-preset', mode, '--resolution=1200', option),
        ('wrong-mode', other_mode, option, '--resolution=1200'),
        ('preview', mode, option, '--resolution=1200', '--preview=yes'),
        ('changed-width', mode, option, '--resolution=1200', '-x26'),
        ('changed-preset', '--gray-1200-roi', '--resolution=1200', option),
    )
    for name, *options in negatives:
        request = run(*options)
        assert request.returncode and not request.stdout and not (stage / 'worker.log').exists(), (
            name, request.returncode, request.stderr)
    print(f'{len(negatives)} invalid requests stopped before worker')

    output = stage / 'scanimage.pnm'
    with output.open('wb') as pnm:
        request = run(mode, option, '--resolution=1200', stdout=pnm)
    assert request.returncode == 0, request.stderr
    assert (stage / 'worker.log').read_text().splitlines() == [json.dumps(arguments)]
    proof = json.loads((stage / 'verified.json').read_text())
    assert pnm_digest(output, width, rows, rgb=args.rgb_bottom_strip) == proof[key] == expected_digest
    print(f'scanimage {label} {width} x {rows}: {width * rows} exact pixels, {proof["file_count"]} verified files')
    print(f'Canonical PNM SHA-256 {expected_digest}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scanimage', default='scanimage')
    parser.add_argument('--sane-include', type=Path, default=Path('/usr/include'))
    parser.add_argument('--rgb-bottom-strip', action='store_true')
    assert not Path('/dev/bus/usb').exists(), 'Run the replay without access to USB devices'
    with TemporaryDirectory(prefix='m1136-sane-gray-strip-') as directory:
        replay(Path(directory), parser.parse_args())
