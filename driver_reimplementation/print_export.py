# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline PGM-to-job CLI. Local regular files only; no device submission.

Use trusted local parent directories, not device paths, network mounts or
concurrently modified trees. Leaf symlinks/special files are rejected. These
checks are not a sandbox against hostile same-UID pathname/mount changes.
Output is a NEW private directory; any failure leaves evidence in place and
returns an error, never overwrites/retries a bundle or submits a partial job.
"""
import argparse
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import platform
import stat
import sys

from .print_input import MAX_COLLATED_INPUT_TOTAL, MAX_FILE, MAX_INPUT_TOTAL, PreparedJob, prepare_job
from .print_job import CODECS, MAX_PAGES
from .print_render import RenderPlan
from .print_zjs import MAX_STREAM, MonoPage, WireFault, integer

BLOCK = 1024 * 1024
RUNTIME = ('__init__.py', 'print_input.py', 'print_export.py', 'print_render.py',
           'print_job.py', 'print_copies.py', 'print_zjs.py', 'print_jbig.py', 'print_jbig_tpb.py',
           'print_jbig_at.py', 'print_jbig_tables.py', 'licenses/JBIG-GPL-2.0.txt')


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns)


def read_regular(path, *, maximum=MAX_FILE):
    """Finite reads from a regular file; detect observed metadata/size changes.

    fstat and checksums are not an atomic snapshot of concurrent writers.
    O_NONBLOCK prevents an accidentally replaced FIFO from blocking open.
    """
    integer(maximum, 1, MAX_INPUT_TOTAL)
    before = os.lstat(path)
    if not stat.S_ISREG(before.st_mode) or before.st_size > maximum:
        raise WireFault('Input must be a bounded regular file, not a symlink/device/FIFO')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        opened = os.fstat(fd)
        if not stat.S_ISREG(opened.st_mode) or _identity(before) != _identity(opened):
            raise WireFault('Input changed between inspection and open')
        chunks = []
        total = 0
        # One extra byte detects append; never read an unbounded stream.
        while total <= opened.st_size:
            chunk = os.read(fd, min(BLOCK, opened.st_size + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
        if total != opened.st_size or _identity(opened) != _identity(os.fstat(fd)):
            raise WireFault('Input size/metadata changed during read; no repair')
        return b''.join(chunks)
    finally:
        os.close(fd)  # No blind close retry if interrupted or otherwise unknown.


def _write_file(directory_fd, name, data):
    fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                 0o600, dir_fd=directory_fd)
    try:
        view = memoryview(data)
        offset = 0
        while offset < len(data):
            count = os.write(fd, view[offset:offset + BLOCK])
            if type(count) is not int or not 0 < count <= min(BLOCK, len(data) - offset):
                raise OSError('Invalid ordinary-file write progress')
            offset += count
        os.fsync(fd)
    finally:
        os.close(fd)
    # Verify actual file contents, not merely hash the caller's buffer.
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory_fd)
    try:
        if os.fstat(fd).st_size != len(data):
            raise OSError('Export size mismatch')
        h = hashlib.sha256()
        remaining = len(data)
        while remaining:
            chunk = os.read(fd, min(BLOCK, remaining))
            if not chunk:
                raise OSError('Truncated export readback')
            h.update(chunk)
            remaining -= len(chunk)
        if os.read(fd, 1) or h.hexdigest() != sha256(data):
            raise OSError('Export readback mismatch')
    finally:
        os.close(fd)


def export_bundle(prepared, directory):
    """Save original PGM(s), rendered PBM(s), job and descriptive JSON last.

    Success confirms ordinary-file writes/readback/fsync returned. It is not
    device acceptance, a power-loss durability guarantee, or authorization to
    submit. If final synchronization fails a manifest may already exist: the
    error still wins, and mere existence never establishes bundle validity.
    """
    if type(prepared) is not PreparedJob:
        raise WireFault('PreparedJob required')
    runtime = {name: sha256((Path(__file__).parent / name).read_bytes()) for name in RUNTIME}
    manifest = {
        'format': 'm1136-offline-pgm-job-v1',
        'profile': 'HPLIP mono/simplex framing with independently generated raster/JBIG',
        'transport_attempted': False,
        'device_acceptance_verified': False,
        'gray_to_binary_is_lossy': True,
        'sample_mapping': 'P5/255 samples unchanged as Gray8; no gamma conversion',
        'physical_paper_margins_and_polarity_verified': False,
        'max_job_bytes': prepared.max_job_bytes,
        'device_copies_per_page': 1 if prepared.collate else prepared.copies,
        'requested_copy_order': 'collated-document' if prepared.collate else 'uncollated-per-page',
        'runtime_sha256': runtime,
        'environment': {'python': platform.python_version(), 'system': platform.system(),
                        'machine': platform.machine()},
        'files': {}, 'pages': [],
    }
    if prepared.collate:
        manifest['collated_sets'] = prepared.copies
        manifest['zjs_page_count'] = len(prepared.rendered) * prepared.copies
    os.mkdir(directory, 0o700)  # Existing files, directories and symlinks all fail.
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        def save(name, data):
            _write_file(fd, name, data)
            manifest['files'][name] = {'bytes': len(data), 'sha256': sha256(data)}

        for index, (image, result) in enumerate(zip(prepared.inputs, prepared.rendered), 1):
            source_name = f'page-{index:03d}.input.pgm'
            bitmap_name = f'page-{index:03d}.rendered.pbm'
            page = result.raster
            save(source_name, image.original)
            save(bitmap_name, f'P4\n{page.settings.raster_width} {page.settings.height}\n'.encode('ascii') + page.bitmap)
            manifest['pages'].append({
                'input': source_name, 'rendered': bitmap_name,
                'input_width': image.raster.width, 'input_height': image.raster.height,
                'input_raster_offset': image.raster_offset,
                'input_pixel_sha256': sha256(image.raster.data),
                'rendered_bitmap_sha256': sha256(page.bitmap),
                'raster_width': page.settings.raster_width,
                'settings': asdict(page.settings), 'render_plan': asdict(result.plan),
                'stripe_height': page.stripe_height, 'codec': page.codec,
            })
        save('offline-only.job', prepared.job)
        _write_file(fd, 'manifest.json', (json.dumps(manifest, indent=2, sort_keys=True) + '\n').encode('utf-8'))
        os.fsync(fd)
    finally:
        os.close(fd)
    return manifest


def parser():
    p = argparse.ArgumentParser(description='OFFLINE ONLY: P5/255 files -> private PJL/ZJS job bundle; never prints.')
    p.add_argument('inputs', nargs='+', help='1..32 regular PGM files, in page order (no stdin/devices)')
    p.add_argument('--output-dir', required=True, help='new private directory in a trusted local parent; never overwritten')
    for name in ('width', 'height', 'resolution-x', 'resolution-y', 'paper', 'source', 'media'):
        p.add_argument('--' + name, type=int, required=True,
                       help='explicit canvas pixels' if name in ('width', 'height') else 'explicit reference-profile numeric field; not device-validated')
    p.add_argument('--toner-save', type=int, choices=(0, 1), required=True)
    p.add_argument('--copies',type=int,default=1,help='copy count, a positive integer')
    p.add_argument('--collate',action='store_true',help='repeat the whole document in page order; default applies copies to each page')
    p.add_argument('--codec', choices=CODECS, required=True)
    p.add_argument('--stripe-height', type=int, required=True)
    p.add_argument('--method', choices=('threshold', 'bayer4'), required=True)
    p.add_argument('--threshold', type=int, help='required only for threshold mode, 1..255')
    p.add_argument('--rotation', type=int, choices=(0, 90, 180, 270), default=0)
    p.add_argument('--mirror-x', action='store_true')
    for name in ('left', 'top', 'phase-x', 'phase-y'):
        p.add_argument('--' + name, type=int, default=0)
    p.add_argument('--max-job-bytes', type=int, default=MAX_STREAM)
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if len(args.inputs) > MAX_PAGES:
            raise WireFault('At most 32 PGM inputs')
        settings = MonoPage(args.width, args.height, args.resolution_x, args.resolution_y,
                            args.paper, args.source, args.media, args.toner_save)
        plan = RenderPlan(args.rotation, args.mirror_x, args.left, args.top,
                          args.method, args.threshold, args.phase_x, args.phase_y)
        integer(args.stripe_height, 1, 65535)
        integer(args.max_job_bytes, 1, MAX_STREAM)
        if os.path.lexists(args.output_dir):
            raise WireFault('Output path already exists; never overwrite an existing bundle')
        inputs = []
        total = 0
        input_limit=MAX_COLLATED_INPUT_TOTAL if args.collate else MAX_INPUT_TOTAL
        for path in args.inputs:
            data = read_regular(path, maximum=min(MAX_FILE, input_limit - total))
            inputs.append(data)
            total += len(data)
        prepared = prepare_job(tuple(inputs), settings, plan, stripe_height=args.stripe_height,
                               codec=args.codec, max_job_bytes=args.max_job_bytes,copies=args.copies,collate=args.collate)
        result = export_bundle(prepared, args.output_dir)
    except (OSError, WireFault) as exc:
        print(f'Offline export failed: {exc}. Any partial output is retained; no printing attempted.', file=sys.stderr)
        return 1
    summary = {'output_directory': args.output_dir, 'pages': len(result['pages']),
               'device_copies_per_page':result['device_copies_per_page'],'job': result['files']['offline-only.job'], 'transport_attempted': False}
    if args.collate:
        summary.update(collated_sets=result['collated_sets'],zjs_page_count=result['zjs_page_count'])
    print(json.dumps(summary))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
