# SPDX-License-Identifier: GPL-2.0-or-later
"""Persistent systemd links for the opt-in printpi driver mode."""
import os
from pathlib import Path
import stat


LEGACY = ('cups.socket', 'cups.path', 'cups.service', 'airsaned.service')
TARGET = 'm1136-independent-boot.target'
SYSTEMD = Path('/etc/systemd/system')
BOOT = 'boot.json'
RESTORING = 'boot-restoring.json'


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


def check_links(*, fresh=False, complete=False):
    require_root_directory(SYSTEMD)
    require_root_directory(boot_links()[-1][0].parent)
    for path, target in boot_links():
        if exists(path):
            if fresh or not link_matches(path, target):
                raise ValueError(f'Unexpected systemd boot link: {path}')
        elif complete:
            raise ValueError(f'Incomplete independent startup configuration: {path}')


def enable_links():
    check_links()
    # Write all legacy masks before publishing the independent startup link.
    for path, target in boot_links():
        if not exists(path):
            path.symlink_to(target)
        sync_directory(path.parent)


def disable_links():
    check_links()
    # Withdraw the independent startup link before removing legacy masks.
    for path, _ in reversed(boot_links()):
        if exists(path):
            path.unlink()
        sync_directory(path.parent)
