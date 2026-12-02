#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Rebuild a reviewed M1136 candidate archive from separately pinned inputs."""
import argparse
import gzip
from io import BytesIO
import json
import os
from pathlib import Path
import stat
import subprocess
import tarfile
from tempfile import NamedTemporaryFile

if __package__:
    from . import audit_m1136_release as release
else:
    import audit_m1136_release as release

VERSIONS = ('driver', 'airsane', 'rollback_driver', 'rollback_airsane')
MAX_MANIFEST = 64 * 1024


def unique_object(pairs):
    result = dict(pairs)
    release.need(len(result) == len(pairs), 'Duplicate manifest key')
    return result


def read_regular(path, limit):
    # O_NONBLOCK lets us reject a FIFO without waiting for a producer.
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        info = os.fstat(stream.fileno())
        release.need(stat.S_ISREG(info.st_mode), f'Expected a regular file: {path}')
        release.need(info.st_size <= limit, f'Input exceeds assembly byte budget: {path}')
        data = stream.read(limit + 1)
        release.need(len(data) <= limit, f'Input exceeds assembly byte budget: {path}')
        return data


def is_pin(value):
    return isinstance(value, str) and release.HEX256.fullmatch(value) is not None


def render(files, epoch):
    sums = ''.join(f'{release.sha(data)}  {name}\n' for name, data in sorted(files.items())).encode('ascii')
    stream = BytesIO()
    with gzip.GzipFile(filename='', mode='wb', fileobj=stream, mtime=epoch, compresslevel=9) as zipped:
        with tarfile.open(fileobj=zipped, mode='w', format=tarfile.USTAR_FORMAT) as archive:
            for name, data in sorted((files | {'SHA256SUMS': sums}).items()):
                member = tarfile.TarInfo(f'{release.ROOT}/{name}')
                member.mode = 0o644
                member.mtime = epoch
                member.size = len(data)
                archive.addfile(member, BytesIO(data))
    return stream.getvalue()


def assemble(manifest, inputs, output):
    recipe = json.loads(read_regular(manifest, MAX_MANIFEST), object_pairs_hook=unique_object)
    release.need(isinstance(recipe, dict) and recipe.keys() == {*VERSIONS, 'epoch', 'archive_sha256', 'inputs'},
                 'Unexpected manifest fields')
    versions = tuple(recipe[key] for key in VERSIONS)
    expected = release.candidate_inventory(*versions)
    epoch, pin, items = (recipe[key] for key in ('epoch', 'archive_sha256', 'inputs'))
    release.need(type(epoch) is int and 0 <= epoch < (1 << 32) and is_pin(pin), 'Invalid archive timestamp or pin')
    release.need(isinstance(items, dict) and items.keys() == expected, 'Unexpected assembly input inventory')
    root = inputs.resolve(strict=True)
    release.need(root.is_dir(), 'Expected an input directory')
    files, remaining = {}, release.MAX_BYTES
    for name, item in sorted(items.items()):
        release.need(isinstance(item, dict) and item.keys() == {'path', 'sha256'} and is_pin(item['sha256']),
                     f'Invalid input specification: {name}')
        relative = item['path']
        release.need(isinstance(relative, str) and all(part not in ('', '.', '..') for part in relative.split('/'))
                     and not any(ord(c) < 32 or c == '\\' for c in relative), f'Invalid input path: {name}')
        path = root / relative
        release.need(path.parent.resolve(strict=True).is_relative_to(root), f'Input path escapes root: {name}')
        data = read_regular(path, remaining)
        remaining -= len(data)
        release.need(release.sha(data) == item['sha256'], f'Assembly input SHA-256 mismatch: {name}')
        files[name] = data
    data = render(files, epoch)
    release.need(len(data) <= release.MAX_BYTES, 'Output exceeds assembly byte budget')
    # The independently recorded outer pin and full package/source readback
    # must pass before any archive appears at the final path.
    release.audit(data, pin, *versions)
    with NamedTemporaryFile(dir=output.parent, prefix='.m1136-assembly-') as temporary:
        temporary.write(data)
        temporary.flush()
        os.fsync(temporary.fileno())
        os.link(temporary.name, output)
    return pin


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path, help='reviewed assembly manifest, separate from the release archive')
    parser.add_argument('--inputs', type=Path, required=True, help='root directory for the manifest input paths')
    parser.add_argument('--output', type=Path, required=True, help='new archive path (must not exist)')
    args = parser.parse_args()
    try:
        pin = assemble(args.manifest, args.inputs, args.output)
    except (KeyError, OSError, ValueError, tarfile.TarError, subprocess.SubprocessError) as exc:
        parser.exit(2, f'Assembly failed: {exc}\n')
    print(f'{pin}  {args.output.name}')


if __name__ == '__main__':
    main()
