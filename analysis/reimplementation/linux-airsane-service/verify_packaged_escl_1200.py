# SPDX-License-Identifier: GPL-2.0-or-later
"""Replay fixed 1200 dpi through prebuilt AirSane and the packaged SANE backend."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
from tempfile import TemporaryDirectory

from verify_escl_1200 import WORKER_ARGS, check, configure_backend, run_cases, worker_source


FIXED_WORKER = Path('/usr/bin/m1136-sane-capture-worker')
USB = Path('/dev/bus/usb')


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def pinned(path, pin):
    check(re.fullmatch('[0-9a-f]{64}', pin), 'Expected a lowercase SHA-256 pin')
    path = path.resolve(strict=True)
    check(path.is_file() and sha256(path) == pin, ('Unexpected file digest', str(path)))
    return path


def prepare(stage):
    check(stage.is_absolute() and stage.resolve() == stage, 'Pass a canonical absolute stage directory')
    stage.mkdir(mode=0o700, exist_ok=True)
    worker, log = stage / 'worker', stage / 'worker.log'
    check(not os.path.lexists(worker) and not os.path.lexists(log), 'Fresh worker and log paths required')
    with log.open('xb') as empty:
        os.fchmod(empty.fileno(), 0o600)
    with worker.open('xb') as script:
        script.write(worker_source(log).encode())
        os.fchmod(script.fileno(), 0o500)
    return dict(worker=str(worker), worker_log=str(log), worker_sha256=sha256(worker))


def check_isolation(stage, worker_pin):
    check(not USB.is_symlink() and (not os.path.lexists(USB) or
          (USB.is_mount() and USB.is_dir() and not any(USB.iterdir()))),
          'No USB device tree allowed; mask it with a private empty mount if present')
    check(not FIXED_WORKER.is_symlink() and FIXED_WORKER.is_file() and os.access(FIXED_WORKER, os.X_OK) and
          os.statvfs(FIXED_WORKER).f_flag & os.ST_RDONLY, 'Bind the synthetic worker over the fixed path read-only')
    log = stage / 'worker.log'
    expected = worker_source(log).encode()
    check(hashlib.sha256(expected).hexdigest() == worker_pin and
          FIXED_WORKER.read_bytes() == expected, 'Fixed worker does not match the pinned synthetic fixture')
    meta = log.lstat()
    check(stat.S_ISREG(meta.st_mode) and meta.st_uid == os.geteuid() and meta.st_nlink == 1 and
          stat.S_IMODE(meta.st_mode) == 0o600 and meta.st_size == 0,
          'Fresh private worker log required')
    return log


def stage_backend(directory, source, pin):
    configure_backend(directory)
    library = directory / 'libsane-m1136.so.1'
    shutil.copyfile(source, library)
    return pinned(library, pin)


def scanimage_cases(library, worker_log):
    before = worker_log.read_bytes()
    env = {'PATH': '/usr/bin:/bin', 'LANG': 'C', 'LC_ALL': 'C',
           'SANE_CONFIG_DIR': str(library.parent), 'LD_LIBRARY_PATH': str(library.parent)}
    command = ('/usr/bin/scanimage', '--device-name=m1136:flatbed', '--format=pnm')

    def scan(*options):
        return subprocess.run((*command, *options), stdin=subprocess.DEVNULL, env=env,
                              capture_output=True, check=False, timeout=60)

    preset, resolution = '--gray-1200-roi', '--resolution=1200'
    invalid = ((resolution, preset), ('--mode=Color', preset, resolution),
               ('--mode=Lineart', preset, resolution), ('--preview=yes', preset, resolution),
               (preset, resolution, '-x25.401'))
    for options in invalid:
        result = scan(*options)
        check(result.returncode != 0 and not result.stdout and worker_log.read_bytes() == before,
              ('Invalid scanimage request reached the worker', options))
    result = scan('--mode=Gray', preset, resolution)
    header = re.match(rb'P5\n(?:#[^\n]*\n)*1200 1200\n255\n', result.stdout)
    row = bytes(range(250)) * 4 + bytes(range(200))
    check(result.returncode == 0 and header and result.stdout[header.end():] == row * 1200,
          ('Packaged scanimage failed exact 1200 dpi Gray8', result.returncode, result.stderr))
    added = worker_log.read_bytes()
    check(added.startswith(before) and [json.loads(line) for line in added[len(before):].splitlines()] == [WORKER_ARGS],
          'Expected exactly one packaged scanimage worker request')
    return dict(width=1200, height=1200, pgm_sha256=hashlib.sha256(result.stdout).hexdigest(),
                rejected_before_worker=len(invalid))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare-worker', type=Path)
    parser.add_argument('--stage', type=Path)
    parser.add_argument('--airsane', type=Path)
    parser.add_argument('--airsane-sha256')
    parser.add_argument('--sane-library', type=Path)
    parser.add_argument('--sane-library-sha256')
    parser.add_argument('--worker-sha256')
    parser.add_argument('--legacy-sane-library', type=Path)
    parser.add_argument('--legacy-sane-library-sha256')
    parser.add_argument('--legacy-dpi', type=int, nargs='+', choices=(75, 150, 300, 600))
    args = parser.parse_args(argv)
    if args.prepare_worker is not None:
        print(json.dumps(prepare(args.prepare_worker), sort_keys=True))
        return
    if not all((args.stage, args.airsane, args.airsane_sha256, args.sane_library, args.sane_library_sha256,
                args.worker_sha256)) or bool(args.legacy_sane_library) != bool(args.legacy_sane_library_sha256):
        parser.error('Test mode requires stage, AirSane, SANE library, and expected hashes')
    if args.legacy_dpi is not None and args.legacy_sane_library is None:
        parser.error('An explicit legacy DPI set requires a legacy SANE library')
    stage = args.stage.resolve(strict=True)
    check(stage == args.stage and stage.is_dir(), 'Pass the same absolute stage used to create the worker')
    log = check_isolation(stage, args.worker_sha256)
    binary = pinned(args.airsane, args.airsane_sha256)
    candidate = pinned(args.sane_library, args.sane_library_sha256)
    legacy = pinned(args.legacy_sane_library, args.legacy_sane_library_sha256) if args.legacy_sane_library else None
    worker_path = os.fsencode(FIXED_WORKER) + b'\0'
    check(all(worker_path in library.read_bytes() for library in (candidate, legacy) if library is not None),
          'Every supplied SANE library must target the isolated fixed worker')
    with TemporaryDirectory(prefix='m1136-escl-installed-') as temporary:
        work = Path(temporary)
        try:
            def setup_backend(root, has_preset):
                return stage_backend(root, candidate if has_preset else legacy,
                                     args.sane_library_sha256 if has_preset else args.legacy_sane_library_sha256)

            run_cases(work, binary, log, setup_backend, test_missing=legacy is not None, compare_missing=False,
                      missing_resolutions=set(map(str, args.legacy_dpi)) if args.legacy_dpi is not None else None)
            direct = scanimage_cases(work / 'enabled' / 'libsane-m1136.so.1', log)
        except (RuntimeError, subprocess.SubprocessError):
            for trace in sorted(work.glob('*/daemon.log')):
                print(f'\n{trace.parent.name}\n{trace.read_text(errors="replace")[-7000:]}', flush=True)
            raise
    print(json.dumps(dict(result='packaged-1200-gray-escl-and-scanimage-passed',
                          airsane_sha256=args.airsane_sha256, sane_library_sha256=args.sane_library_sha256,
                          worker_sha256=args.worker_sha256, legacy_sane_library_sha256=args.legacy_sane_library_sha256,
                          scanimage=direct), sort_keys=True))


if __name__ == '__main__':
    main()
