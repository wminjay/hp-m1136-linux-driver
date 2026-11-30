# SPDX-License-Identifier: GPL-2.0-or-later
"""A shared, provisioned Linux lock for the M1136 USB device."""
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import stat


class UsbUnavailable(OSError):
    """The device is already in use or its preceding operation is unresolved."""


class UsbBusy(UsbUnavailable):
    """Another process held a host USB lock at acquisition."""


class UsbLease:
    def __init__(self, fd):
        self._fd = fd

    def begin(self, channel):
        """Persist the intended protocol action before allowing its first OUT."""
        if channel not in ('print', 'scan', 'scan-query', 'scan-settings', 'management'):
            raise ValueError('Unknown USB operation')
        data = (channel + '\n').encode('ascii')
        if self._fd is not None:
            if os.pwrite(self._fd, data, 0) != len(data):
                raise OSError('Cannot record USB lease intent')
            os.ftruncate(self._fd, len(data))
            os.fsync(self._fd)

    def settle(self):
        """Clear the intent after verified local and protocol cleanup."""
        if self._fd is not None:
            os.ftruncate(self._fd, 0)
            os.fsync(self._fd)


@contextmanager
def usb_lease(path):
    """Borrow one host-local inode. An unresolved intent survives process exit."""
    if path is None:
        yield UsbLease(None)
        return
    path = Path(path)
    if not path.is_absolute() or path.name in ('', '.', '..'):
        raise ValueError('Absolute USB lease file required')
    parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        directory = os.fstat(parent)
        if directory.st_uid != 0 or directory.st_mode & 0o022:
            raise OSError('USB lease parent must be controlled by root')
        fd = os.open(path.name, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=parent)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o660:
                raise OSError('USB lease must be a root-owned regular file with mode 0660')
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise UsbBusy('M1136 USB is busy in another process') from exc
            if os.fstat(fd).st_size:
                raise UsbUnavailable('Previous M1136 USB operation needs reconciliation')
            yield UsbLease(fd)
        finally:
            os.close(fd)
    finally:
        os.close(parent)
