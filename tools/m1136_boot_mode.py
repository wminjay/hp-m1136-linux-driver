# SPDX-License-Identifier: GPL-2.0-or-later
"""Persistent systemd links for the opt-in printpi driver mode."""
import hashlib
import os
from pathlib import Path
import stat


LEGACY = ('cups.socket', 'cups.path', 'cups.service', 'airsaned.service')
OVERRIDE = 'airsaned.service'
TARGET = 'm1136-independent-boot.target'
SYSTEMD = Path('/etc/systemd/system')
BOOT = 'boot.json'
RESTORING = 'boot-restoring.json'
OWNER = 0
PUBLIC_CHECK = object()


def exists(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def boot_links():
    wants = SYSTEMD / 'multi-user.target.wants'
    return [(SYSTEMD / unit, '/dev/null') for unit in LEGACY] + [
        (wants / TARGET, '/lib/systemd/system/' + TARGET),
    ]


def override_backup():
    return SYSTEMD / '.m1136-cutover-airsaned-unit'


def acceptable_override(info):
    return (stat.S_ISREG(info.st_mode) and info.st_uid == OWNER and not info.st_mode & 0o022
            and info.st_nlink == 1 and 0 < info.st_size <= 65536)


def override_identity(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not acceptable_override(info):
            raise ValueError(f'Unexpected legacy AirSane unit: {path}')
        body = stream.read(65537)
        after = path.lstat()
        if (len(body) != info.st_size or not os.path.samestat(info, after)
                or (info.st_mode, info.st_mtime_ns, info.st_ctime_ns) !=
                (after.st_mode, after.st_mtime_ns, after.st_ctime_ns)):
            raise ValueError(f'Legacy AirSane unit changed while reading: {path}')
        return {
            'device': info.st_dev, 'inode': info.st_ino, 'mode': info.st_mode, 'uid': info.st_uid,
            'gid': info.st_gid, 'sha256': hashlib.sha256(body).hexdigest(),
        }


def existing_override():
    path = SYSTEMD / OVERRIDE
    if exists(path) and stat.S_ISREG(path.lstat().st_mode):
        return override_identity(path)
    return None


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def require_root_directory(path):
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
        raise ValueError(f'Expected an administrator-controlled directory: {path}')


def link_matches(path, target):
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) and info.st_uid == 0 and os.readlink(path) == target


def check_links(*, fresh=False, complete=False, override=PUBLIC_CHECK):
    require_root_directory(SYSTEMD)
    require_root_directory(boot_links()[-1][0].parent)
    backup = override_backup()
    displaced = exists(backup)
    public = override is PUBLIC_CHECK
    if public:
        override = None
    if displaced:
        matches = (complete and acceptable_override(backup.lstat())) if public else (
            override is not None and override_identity(backup) == override)
        if fresh or not matches:
            raise ValueError(f'Unexpected legacy AirSane backup: {backup}')
    if override is not None and not displaced:
        path = SYSTEMD / OVERRIDE
        if complete or not exists(path) or override_identity(path) != override:
            raise ValueError(f'Original AirSane unit does not match the boot receipt: {path}')
    for path, target in boot_links():
        if path.name == OVERRIDE and override is not None and not displaced:
            continue
        if exists(path):
            if fresh or not link_matches(path, target):
                raise ValueError(f'Unexpected systemd boot link: {path}')
        elif complete:
            raise ValueError(f'Incomplete independent startup configuration: {path}')


def enable_links(override=None):
    check_links(override=override)
    backup = override_backup()
    # Write all legacy masks before publishing the independent startup link.
    for path, target in boot_links():
        if path.name == OVERRIDE and override is not None and not exists(backup):
            path.rename(backup)
            sync_directory(path.parent)
        if not exists(path):
            path.symlink_to(target)
        sync_directory(path.parent)


def disable_links(override=None):
    check_links(override=override)
    backup = override_backup()
    # Withdraw the independent startup link before removing legacy masks.
    for path, _ in reversed(boot_links()):
        if path.name == OVERRIDE and override is not None:
            if exists(backup):
                # rename() replaces the owned mask atomically, preserving the original inode.
                backup.rename(path)
            sync_directory(path.parent)
            continue
        if exists(path):
            path.unlink()
        sync_directory(path.parent)
