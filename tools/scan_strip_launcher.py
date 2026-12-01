# SPDX-License-Identifier: GPL-2.0-or-later
"""Launch the reviewed strip child as the ordinary printpi account."""
from contextlib import contextmanager
import os
from pathlib import Path
import pwd
import stat
import subprocess
import tempfile

from tools import print_first_page_window as window
from tools import scan_strip_package as package

RUNTIME = Path('/run')
CHILD = '''
import sys
sys.path.insert(0, sys.argv[1])
from tools import print_first_page_issue, scan_sane_1200, scan_strip_once

def admit(address):
    units = print_first_page_issue.unit_states()
    if any(row['ActiveState'] != 'inactive' for row in units.values()):
        raise ValueError('Maintenance services are not paused')
    if scan_sane_1200.connection(address) != EXPECTED_CONNECTION:
        raise ValueError('Scanner connection differs from the root maintenance window')

raise SystemExit(scan_strip_once.main(sys.argv[2:], admit=admit))
'''


def _write(path, data, mode):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        with os.fdopen(fd, 'wb', closefd=False) as target:
            target.write(data)
        os.fchmod(fd, mode)
    finally:
        os.close(fd)


@contextmanager
def stage(files, args):
    """Stage the already verified byte strings in a root-only writable tree."""
    meta = os.stat(RUNTIME, follow_symlinks=False)
    package.need(os.getuid() == os.geteuid() == 0 and stat.S_ISDIR(meta.st_mode) and
                 (meta.st_uid, meta.st_gid) == (0, 0) and not meta.st_mode & 0o022,
                 'Root-controlled strip runtime directory')
    account = pwd.getpwnam('jamie')
    package.need((account.pw_uid, account.pw_gid) == package.PACKAGE_IDS, 'Fixed ordinary strip account')
    package.need(set(files) == set(package.FILES) and all(type(item) is str for item in args),
                 'Verified strip child inputs')
    uid, gid = package.PACKAGE_IDS
    groups = os.getgrouplist(account.pw_name, gid)
    child = None
    with tempfile.TemporaryDirectory(prefix='m1136-strip-child-', dir=RUNTIME) as temporary:
        root = Path(temporary)
        for name in ('tools', 'driver_reimplementation'):
            (root / name).mkdir(mode=0o755)
            (root / name).chmod(0o755)
        for name, data in files.items():
            _write(root / name, data, 0o555 if name == package.LIBRARY else 0o444)
        # A regular tools package keeps imports confined to this tree.
        _write(root / 'tools/__init__.py', b'', 0o444)
        root.chmod(0o755)
        command = list(args)
        command[command.index('--template') + 1] = str(root / 'template.bin')
        command[command.index('--library') + 1] = str(root / package.LIBRARY)

        def launch(connection, stdout, stderr):
            nonlocal child
            package.need(child is None, 'Single strip child launch')
            program = 'EXPECTED_CONNECTION = ' + repr(connection) + '\n' + CHILD
            child = subprocess.Popen(('/usr/bin/python3.11', '-I', '-S', '-B', '-c', program, str(root), *command),
                                     stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr, cwd='/',
                                     env=window.ENV, close_fds=True, user=uid, group=gid, extra_groups=groups)
            return child

        try:
            yield launch
        finally:
            if child is not None and child.returncode is None:
                window.wait_owned(child)
