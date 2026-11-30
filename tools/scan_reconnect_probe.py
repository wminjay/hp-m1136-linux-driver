# SPDX-License-Identifier: GPL-2.0-or-later
"""Require one settled SCAN settings exchange while recovery holds the USB lease."""
import argparse
import fcntl
import os
from pathlib import Path
import resource

from driver_reimplementation.scanner_capture_run import monotonic_ms
from driver_reimplementation.scanner_linux import Library, LinuxBackend
from driver_reimplementation.scanner_transport import BoundedChannel, Lease, Policy
from driver_reimplementation.scanner_wire import MAGIC, WireHeader
from tools.scan_capture_once import require_legacy_idle, require_scanner_identity


class ProbeError(ValueError):
    """Fixed failure stage safe to report to the recovery parent."""


def verify_settings(backend, clock=monotonic_ms):
    channel = BoundedChannel(backend, clock, policy=Policy(max_payload=100))
    deadline = clock() + 30000
    stage = 'claim'
    try:
        channel.claim(deadline)
        stage = 'write'
        request = WireHeader((MAGIC, 6, 0, 0, 0, 0, 0, 0)).to_wire()
        channel.write_segments((request,), deadline)
        stage = 'read'
        reply = channel.read_frame(deadline)
        if (reply.header.operation != 6 or reply.header.status != 0 or len(reply.payload) != 100
                or backend.retained_spill):
            raise ProbeError('reply')
    except ProbeError:
        raise
    except (OSError, ValueError, RuntimeError) as error:
        raise ProbeError(stage) from error
    finally:
        if channel.lease == Lease.HELD and not channel.possibly_inflight and not backend.possibly_inflight:
            try:
                channel.close(clock() + 5000)
            except (OSError, ValueError, RuntimeError) as error:
                raise ProbeError('close') from error
    if channel.lease != Lease.NONE or channel.possibly_inflight or backend.possibly_inflight:
        raise ProbeError('close')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--address', type=int, required=True)
    parser.add_argument('--library', type=Path, required=True)
    parser.add_argument('--library-sha256', required=True)
    parser.add_argument('--lease-fd', type=int, required=True)
    args = parser.parse_args(argv)
    try:
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        lease = Path('/var/lib/m1136-independent/usb.lease')
        if not os.path.samestat(lease.lstat(), os.fstat(args.lease_fd)):
            raise ValueError('Unexpected recovery lease')
        fcntl.flock(args.lease_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if os.pread(args.lease_fd, 12, 0) not in (b'scan\n', b'scan-query\n'):
            raise ValueError('Expected pending scan')
        require_legacy_idle()
        require_scanner_identity(args.address)
        backend = LinuxBackend(Library(args.library, args.library_sha256), args.address)
    except (OSError, ValueError, RuntimeError):
        print('setup')
        return 2
    try:
        verify_settings(backend)
    except ProbeError as error:
        print(error)
        return 2
    try:
        require_scanner_identity(args.address)
    except (OSError, ValueError, RuntimeError):
        print('identity')
        return 2
    return 0
