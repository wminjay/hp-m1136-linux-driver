#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reopen the independent CUPS PRINT channel after a verified USB reconnect."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess
import sys

from tools import scan_recover_reconnect as usb


PRINT_STATE = usb.LEASE.parent / 'print'
PENDING = 'device.pending'
ATTEMPT_NAME = re.compile(r'[A-Za-z0-9_-]{1,127}\.[0-9]{1,10}\.attempt')
PENDING_CONTENT = re.compile(rb'([1-9][0-9]{0,11}) ([0-9a-f]{64})\n')
PRINT_LEASE = b'print\n'


def private_info(info, account, mode):
    return (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (account.pw_uid, account.pw_gid, mode)


def pending_record(directory, account, digest):
    try:
        fd = os.open(PENDING, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(fd)
        usb.require(stat.S_ISREG(info.st_mode) and private_info(info, account, 0o600),
                    'Unexpected CUPS pending record')
        raw = stream.read(80)
        match = PENDING_CONTENT.fullmatch(raw)
        usb.require(len(raw) == info.st_size and match is not None and match[2].decode('ascii') == digest,
                    'CUPS pending record does not match the supplied job digest')
        attempts = []
        for name in os.listdir(directory):
            if name != PENDING and os.path.samestat(info, os.stat(name, dir_fd=directory, follow_symlinks=False)):
                usb.require(ATTEMPT_NAME.fullmatch(name) is not None, 'Unexpected link to the CUPS pending record')
                attempts.append(name)
        usb.require(len(attempts) <= 1 and info.st_nlink == len(attempts) + 1,
                    'Unexpected CUPS pending record link count')
        usb.require(os.path.samestat(info, os.stat(PENDING, dir_fd=directory, follow_symlinks=False)),
                    'CUPS pending record changed')
        return dict(job_sha256=digest, job_bytes=int(match[1]), pending_device=info.st_dev,
                    pending_inode=info.st_ino, pending_modified_ns=info.st_mtime_ns,
                    attempt=attempts[0] if attempts else None)


def confirm_retained_attempt(directory, account, record):
    name = record['attempt']
    if name is None:
        return
    usb.require(ATTEMPT_NAME.fullmatch(name) is not None, 'Invalid saved CUPS attempt name')
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(fd)
        expected = f"{record['job_bytes']} {record['job_sha256']}\n".encode('ascii')
        usb.require(stat.S_ISREG(info.st_mode) and private_info(info, account, 0o600) and
                    (info.st_dev, info.st_ino, info.st_mtime_ns) ==
                    (record['pending_device'], record['pending_inode'], record['pending_modified_ns']) and
                    stream.read(len(expected) + 1) == expected, 'The saved CUPS replay guard changed')


def idle_services():
    services = usb.states() | usb.independent_states()
    usb.require(services.keys() == set((*usb.UNITS, *usb.INDEPENDENT_UNITS)) and
                all(row['ActiveState'] == 'inactive' and not row.get('Job') for row in services.values()),
                'Stop the legacy and independent print and scan services before recovering PRINT')
    return services


def verify_reconnect(since):
    address = usb.address()
    connection = usb.pending_connection(address, since)
    node = Path(f'/dev/bus/usb/001/{address:03d}')
    usb.require(stat.S_ISCHR(node.stat().st_mode), 'Missing reconnected USB device node')
    users = subprocess.run(('/usr/bin/fuser', str(node)), capture_output=True, timeout=15)
    usb.require(users.returncode == 1 and not users.stdout and not users.stderr, 'USB hold check failed')
    return dict(new_address=address, connection=connection)


def recover_locked(directory, lease, lease_info, account, digest, restore):
    marker = os.pread(lease, len(PRINT_LEASE) + 1, 0)
    usb.require(marker in (PRINT_LEASE, b''), 'Expected a PRINT lease or an empty shared lease')
    pending = pending_record(directory, account, digest)
    usb.require(marker or pending is not None, 'No pending CUPS print record')
    lease_changed = max(lease_info.st_mtime_ns, lease_info.st_ctime_ns)
    since = lease_changed if marker else max(lease_changed, pending['pending_modified_ns'])
    receipt_name = f'print-recovery-{lease_info.st_ino}-{since}.json'
    control = usb.LEASE.parent
    try:
        raw, _ = usb.root_receipt(control, receipt_name)
    except FileNotFoundError:
        saved = None
    else:
        saved = json.loads(raw)

    snapshot = idle_services()
    connection = verify_reconnect(since // 1000)
    generation = dict(lease_device=lease_info.st_dev, lease_inode=lease_info.st_ino,
                      lease_changed_ns=lease_changed, lease_marker=marker.decode('ascii').strip(), **connection)
    # A previous recovery may have durably saved its evidence and removed
    # device.pending before clearing the shared lease. Resume from that receipt.
    if pending is None:
        usb.require(saved is not None and saved['job_sha256'] == digest,
                    'No CUPS pending record or matching recovery receipt')
        confirm_retained_attempt(directory, account, saved)
        record = saved
    else:
        record = dict(pending, **generation)
        usb.require(saved is None or saved == record, 'Existing PRINT recovery receipt does not match')
    usb.require(all(record[key] == value for key, value in generation.items()),
                'Saved PRINT recovery receipt belongs to a different lease or USB connection')
    if restore:
        usb.require(idle_services() == snapshot and verify_reconnect(since // 1000) == connection,
                    'Services or USB connection changed during PRINT recovery')
        updated = os.fstat(lease)
        usb.require(os.path.samestat(lease_info, usb.LEASE.lstat()) and
                    (updated.st_mtime_ns, updated.st_ctime_ns) == (lease_info.st_mtime_ns, lease_info.st_ctime_ns) and
                    os.pread(lease, len(PRINT_LEASE) + 1, 0) == marker, 'The PRINT lease changed during recovery')
        usb.require(os.path.samestat(os.fstat(directory), PRINT_STATE.lstat()), 'CUPS state directory changed')
        if saved is None:
            usb.save(control, receipt_name, record)
        if not marker:
            os.fsync(lease)
        if pending is not None:
            usb.require(pending_record(directory, account, digest) == pending, 'CUPS pending record changed')
            os.unlink(PENDING, dir_fd=directory)
        else:
            confirm_retained_attempt(directory, account, record)
        os.fsync(directory)
        if marker:
            os.ftruncate(lease, 0)
            os.fsync(lease)
    return dict(record, restored=restore, receipt=receipt_name if saved is not None or restore else None)


def recover(digest, restore):
    usb.require(os.uname().nodename == 'printpi' and os.geteuid() == 0, 'Requires root on printpi')
    usb.require(re.fullmatch(r'[0-9a-f]{64}', digest) is not None, 'Expected lowercase CUPS job SHA-256')
    account = pwd.getpwnam('lp')
    lease = os.open(usb.LEASE, (os.O_RDWR if restore else os.O_RDONLY) | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
        info = os.fstat(lease)
        usb.require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_gid == account.pw_gid and
                    stat.S_IMODE(info.st_mode) == 0o660 and info.st_nlink == 1, 'Unexpected shared USB lease')
        directory = os.open(PRINT_STATE, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            usb.require(private_info(os.fstat(directory), account, 0o700), 'Unexpected CUPS state directory')
            lock = os.open('device.lock', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
            try:
                lock_info = os.fstat(lock)
                usb.require(stat.S_ISREG(lock_info.st_mode) and private_info(lock_info, account, 0o600) and
                            lock_info.st_nlink == 1, 'Unexpected CUPS device lock')
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return recover_locked(directory, lease, info, account, digest, restore)
            finally:
                os.close(lock)
        finally:
            os.close(directory)
    finally:
        os.close(lease)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('job_sha256', help='recorded job digest from device.pending')
    parser.add_argument('--restore', action='store_true', help='clear the device latch and retain the replay guard')
    args = parser.parse_args()
    try:
        result = recover(args.job_sha256, args.restore)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        parser.exit(1, f'{exc}\n')
    print(json.dumps(result, sort_keys=True))
    return 0
