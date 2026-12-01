# SPDX-License-Identifier: GPL-2.0-or-later
"""Persist single-use strip package consumption outside ordinary staging."""
from contextlib import ExitStack, contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import stat


REGISTRY_DIRECTORY = Path('/var/lib/m1136-independent/strip-consumed')
SCHEMA = 'm1136-strip-consumption-v1'


class PackageConsumed(FileExistsError):
    """An existing record blocks the package, including an incomplete record."""


def _directory_ok(info, *, registry):
    if not stat.S_ISDIR(info.st_mode) or info.st_nlink <= 0 or info.st_uid != 0 or info.st_mode & 0o022:
        return False
    return not registry or (info.st_gid, stat.S_IMODE(info.st_mode)) == (0, 0o700)


@contextmanager
def _borrow_registry():
    """Open and bind the provisioned directory and every trusted ancestor."""
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY | os.O_CLOEXEC
    path = REGISTRY_DIRECTORY.parts
    with ExitStack() as stack:
        entries = []
        parent = None
        for index, name in enumerate(path):
            fd = os.open(name, flags, dir_fd=parent)
            stack.callback(os.close, fd)
            initial = os.fstat(fd)
            registry = index == len(path) - 1
            if not _directory_ok(initial, registry=registry):
                raise PermissionError('Untrusted strip registry directory metadata')
            entries.append((name, parent, fd, initial, registry))
            parent = fd

        def recheck():
            for name, parent, fd, initial, registry in entries:
                for facts in (os.fstat(fd), os.stat(name, dir_fd=parent, follow_symlinks=False)):
                    if not _directory_ok(facts, registry=registry) or not os.path.samestat(initial, facts):
                        raise PermissionError('Strip registry directory changed')

        recheck()
        yield fd, recheck


def consume(package_sha256, package_name):
    """Burn this seal before any service or device operation is allowed."""
    if type(package_sha256) is not str or not re.fullmatch('[0-9a-f]{64}', package_sha256):
        raise ValueError('Canonical strip package SHA-256 required')
    if type(package_name) is not str or not re.fullmatch(
            r'scan-strip-package-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}', package_name):
        raise ValueError('Fixed strip package basename required')
    if (os.getuid(), os.geteuid(), os.getgid(), os.getegid()) != (0, 0, 0, 0):
        raise PermissionError('Strip registry consumption requires root')

    leaf = 'consumed-' + package_sha256 + '.json'
    record = dict(schema=SCHEMA, package_sha256=package_sha256, package_name=package_name)
    raw = (json.dumps(record, sort_keys=True, separators=(',', ':'), ensure_ascii=True) + '\n').encode('ascii')
    with _borrow_registry() as (directory, recheck):
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
        try:
            fd = os.open(leaf, flags, 0o400, dir_fd=directory)
        except FileExistsError as error:
            raise PackageConsumed('Strip package SHA-256 is already consumed') from error
        try:
            os.fchmod(fd, 0o400)
            if os.write(fd, raw) != len(raw):
                raise OSError('Incomplete strip consumption write')
            os.fsync(fd)
            opened = os.fstat(fd)
            named = os.stat(leaf, dir_fd=directory, follow_symlinks=False)
            if ((opened.st_uid, opened.st_gid, stat.S_IMODE(opened.st_mode), opened.st_nlink, opened.st_size)
                    != (0, 0, 0o400, 1, len(raw)) or not stat.S_ISREG(opened.st_mode)
                    or not os.path.samestat(opened, named)):
                raise PermissionError('Strip consumption record changed')
        finally:
            # A failed write never frees the seal. Even an empty record
            # blocks a later attempt; a successful return requires both syncs.
            try:
                os.fsync(directory)
            finally:
                os.close(fd)
        recheck()
    return dict(record, record_file=leaf, record_sha256=hashlib.sha256(raw).hexdigest())
