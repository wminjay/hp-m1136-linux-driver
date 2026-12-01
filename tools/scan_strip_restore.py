# SPDX-License-Identifier: GPL-2.0-or-later
"""Recover one stopped strip on one verified new USB attachment."""
from contextlib import ExitStack
import fcntl
import os
import re

from tools import scan_strip_package as package
from tools import scan_strip_reconnect as reconnect
from tools import scan_strip_recovery as recovery
from tools import scan_strip_root as root

need = package.need


def attempt_name(verdict):
    connection = verdict['connection']
    boot = connection['boot_id']
    attached = connection['attached_monotonic_usec']
    need(type(boot) is str and re.fullmatch('[0-9a-f]{32}', boot) and
         type(attached) is int and 0 < attached < 2**64, 'Fixed kernel attachment identity')
    return f'reconnect-{boot}-{attached}'


def _clear(held, marker, prior, journal):
    name = recovery.LEASE.name
    held.check_paths()
    fd = os.open(name, os.O_RDWR | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=held.state)
    try:
        def metadata():
            data = recovery.lease_metadata(os.fstat(held.lease), held.group)
            need(data == recovery.lease_metadata(os.fstat(fd), held.group) ==
                 recovery.lease_metadata(os.stat(name, dir_fd=held.state, follow_symlinks=False), held.group),
                 'Read-only lock, writer and named USB lease differ')
            return data

        before = metadata()
        need(before == prior and os.pread(held.lease, 33, 0) == os.pread(fd, 33, 0) == marker,
             'Same original retained lease required before clearing')
        journal.log('clear-intent', lease_metadata=before, retained_phase=marker.decode('ascii').strip())
        held.check_paths()
        need(metadata() == before and os.pread(fd, 33, 0) == marker, 'USB lease changed after clear intent')
        os.ftruncate(fd, 0)
        os.fsync(fd)
        final = metadata()
        need(final[:3] == (*before[:2], 0) and os.pread(held.lease, 1, 0) == b'',
             'Same USB lease must be empty after sync')
        journal.log('clear-confirmed', lease_metadata=final)
    finally:
        os.close(fd)


def _restore_locked(held, plan, files, probe):
    from tools.scan_sane_1200 import connection as scanner_connection

    evidence = held.receipts
    library_pin = plan['library_sha256']
    need((plan['address'], plan['capture']['profile'], library_pin) ==
         (evidence['address'], evidence['profile'], evidence['library_sha256']),
         'Original prepared strip profile, address and library must match the stopped child')
    verdict = reconnect.verify_reconnect(evidence, observe=held.observe)
    name = attempt_name(verdict)
    address = verdict['new_address']
    connection = (verdict['connection']['boot_id'], tuple(verdict['node_identity']), tuple(verdict['port_identity']))
    marker = (verdict['retained_phase'] + '\n').encode('ascii')
    current = held.observe()
    prior = recovery.lease_metadata(os.fstat(held.lease), held.group)
    need(current['lease_marker'] == marker and list(prior[:2]) == verdict['lease_identity'] and
         current['lease_changed_usec'] == max(prior[3:]) // 1000 and
         root.identity(current['boot_id'], current['census']) == connection and current['address'] == address,
         'Verified current scanner and retained lease changed before recovery')
    independent = {unit: current['units'][unit] for unit in recovery.legacy.INDEPENDENT_UNITS}
    reconnect.paused(current['units'], evidence['original_units'])
    result = dict(result='strip-reconnect-stopped', package_sha256=verdict['package_sha256'],
                  child_sha256=verdict['child_sha256'], connection=verdict['connection'], attempt=name,
                  new_address=address, previous_lease=verdict['retained_phase'],
                  lease_cleared=False, services_restored=False)
    with ExitStack() as stack:
        held.check_paths()
        os.mkdir(name, 0o700, dir_fd=held.control)
        os.fsync(held.control)
        attempt = recovery.open_directory(stack, name, 0o700, held.control)
        journal = root.Journal(attempt, stack)
        services = root.Services(evidence['original_units'], journal.log)
        try:
            services.paused()
            journal.log('probe-intent', qualification=verdict, library_sha256=library_pin, lease_metadata=prior)
            reply = probe(files, verdict, held.lease, expected_library_sha256=library_pin)
            journal.log('probe-return', **reply)
            need(reply.get('ok') is True and reply.get('returncode') == 0 and
                 reply.get('stdout_bytes') == reply.get('stderr_bytes') == 0 and
                 reply.get('library_sha256') == library_pin, 'GET6 or local scanner closure did not verify')
            need(reconnect.verify_reconnect(evidence, observe=held.observe) == verdict and
                 recovery.legacy.independent_states() == independent and
                 scanner_connection(address) == connection, 'Device or services changed after the probe')
            services.paused()
            result['lease_cleared'] = None
            _clear(held, marker, prior, journal)
            result['lease_cleared'] = True
            # The same attachment attempt is durable before services can observe
            # the empty lease. Keep the evidence lock through every unit start.
            fcntl.flock(held.lease, fcntl.LOCK_UN)
            units = services.restore()
            need(recovery.legacy.independent_states() == independent and scanner_connection(address) == connection,
                 'Device or independent services changed during restoration')
            journal.log('restore-finished', units=units)
            result.update(result='strip-reconnect-restored', services_restored=True, units=units)
        except (OSError, ValueError, RuntimeError) as exc:
            result.update(error=type(exc).__name__, reason=str(exc)[:256])
            if journal.usable:
                journal.log('restore-stopped', **result)
    return result


def run(directory, package_pin, child_pin):
    """Run the qualified recovery from a sealed isolated root invocation."""
    from tools import scan_reconnect_probe, scan_strip_reconnect_probe, scan_strip_recovery_launcher

    root.require_root_runtime()
    reviewed, files = package.read_verified(directory, package_pin)
    sources = {f'tools/{module.__name__.rsplit(".", 1)[-1]}.py': module.__sealed_source__
               for module in (scan_reconnect_probe, scan_strip_reconnect_probe)}

    def probe(files, verdict, lease_fd, *, expected_library_sha256):
        return scan_strip_recovery_launcher.probe(files, verdict, lease_fd,
                                                   expected_library_sha256=expected_library_sha256,
                                                   probe_sources=sources)

    with recovery._locked_evidence(package_pin, child_pin) as held:
        return _restore_locked(held, reviewed['plan'], files, probe)
