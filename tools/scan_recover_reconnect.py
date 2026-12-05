#!/usr/bin/python3 -I
# SPDX-License-Identifier: GPL-2.0-or-later
"""Recover an interrupted Pi USB operation after a verified device reconnect."""
import argparse
import fcntl
import grp
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess
import sys
import tempfile


PORT = Path('/sys/bus/usb/devices/1-1.3')
LEASE = Path('/var/lib/m1136-independent/usb.lease')
SCAN_PROBE = Path('/usr/lib/m1136-independent/scan-reconnect-probe')
UNITS = ('airsaned.service', 'cups.service', 'cups.path', 'cups.socket')
INDEPENDENT_UNITS = ('m1136-cupsd.service', 'm1136-airsaned.service')
INDEPENDENT_CONFIG = Path('/etc/m1136-independent')
INDEPENDENT_SPOOL = Path('/var/lib/m1136-independent-cups/spool')
USB_SERIAL = '000000000QHDAGR6PR1a'
USB_EVENT = re.compile(r'usb 1-1\.3: (?:USB disconnect, device number ([0-9]+)$|'
                       r'new high-speed USB device number ([0-9]+) using )')
USB_IDENTIFIERS = 'usb 1-1.3: New USB device found, idVendor=03f0, idProduct=042a,'
USB_SERIAL_EVENT = f'usb 1-1.3: SerialNumber: {USB_SERIAL}'
KERNEL_RING_LINE = re.compile(r'\[\s*([0-9]+)\.([0-9]{6})\] (usb 1-1\.3: .*)')
BOOT_ID = re.compile(r'[0-9a-f]{32}')
NO_DEVICE = re.compile(r'native:-?[0-9]+;libusb:-4;release:-?[0-9]+')


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def command(*args):
    return subprocess.run(args, capture_output=True, text=True, timeout=30, check=True).stdout


def root_receipt(control, name, permissions=0o600):
    with os.fdopen(os.open(control / name, os.O_RDONLY | os.O_NOFOLLOW), 'rb') as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and
                stat.S_IMODE(info.st_mode) == permissions and info.st_size <= 65536, 'Unexpected root receipt')
        return stream.read(65537), info.st_mtime_ns


def inspect_window(control, digest):
    require(control.name == 'root-control', 'Expected the original root-control directory')
    info = control.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and
            stat.S_IMODE(info.st_mode) == 0o700, 'Expected a private root-control directory')
    raw, _ = root_receipt(control, 'child.stdout')
    require(hashlib.sha256(raw).hexdigest() == digest, 'Scan process receipt digest mismatch')
    result = json.loads(raw)
    require(result['result'] == 'scan-not-completed' and result['native_pending'] is False and
            result['scan_may_have_started'] is True and
            result['protocol_ownership'] == 'lock-acknowledged-release-unconfirmed',
            'The scan receipt does not describe this recovery case')
    log, modified_ns = root_receipt(control, 'events.jsonl')
    events = [json.loads(line) for line in log.splitlines()]
    require(events and [event['sequence'] for event in events] == list(range(len(events))) and
            events[0]['event'] == 'window-begin' and events[-1]['event'] == 'window-stopped' and
            events[-1]['child_spawned'] is True, 'Expected a terminal scan window')
    spawn, = (event for event in events if event['event'] == 'child-spawn-intent')
    wait, = (event for event in events if event['event'] == 'child-wait-return')
    units = events[0]['units']
    require(wait['returncode'] == 2 and wait['stdout_bytes'] == len(raw) and wait['stderr_bytes'] == 0 and
            units.keys() == set(UNITS) and type(spawn['address']) is int and 1 <= spawn['address'] <= 127,
            'Unexpected scan process or service receipt')
    boot = spawn.get('boot_id')
    require(boot is None or isinstance(boot, str) and BOOT_ID.fullmatch(boot), 'Invalid scan boot identity')
    detach_window = None
    started, settled = spawn.get('monotonic_usec'), wait.get('monotonic_usec')
    backend_error = result.get('transport_backend_error')
    if (boot is not None and type(started) is int and type(settled) is int and 0 < started < settled
            and isinstance(backend_error, str) and NO_DEVICE.fullmatch(backend_error)):
        detach_window = (started, settled)
    return spawn['address'], modified_ns // 1000, units, boot, detach_window


def address():
    values = {'busnum': '1', 'devpath': '1.3', 'idVendor': '03f0', 'idProduct': '042a',
              'serial': USB_SERIAL}
    require(all((PORT / name).read_text().strip() == value for name, value in values.items()) and
            hashlib.sha256((PORT / 'descriptors').read_bytes()).hexdigest() ==
            'e4969af455a2367264e76ae2a3ca9d45928224fadd4c54938ffeb212585b1f20',
            'Printer identity or descriptors differ')
    value = int((PORT / 'devnum').read_text())
    require(1 <= value <= 127, 'Invalid USB device address')
    return value


def current_boot_id():
    boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip().replace('-', '')
    require(BOOT_ID.fullmatch(boot), 'Invalid current boot identity')
    return boot


def boot_started_usec():
    fields = Path('/proc/stat').read_text().splitlines()
    value, = (line.split()[1] for line in fields if line.startswith('btime '))
    return int(value) * 10**6


def same_boot_reconnect(rows, old, new, since, detach_window=None):
    detached_old = False
    last_connection = None
    for row in rows:
        after_failure = int(row['__REALTIME_TIMESTAMP']) > since
        if not after_failure and detach_window is None:
            continue
        message = row.get('MESSAGE')
        match = USB_EVENT.match(message) if isinstance(message, str) else None
        if match is None:
            continue
        detached, attached = match.groups()
        stamp = row.get('__MONOTONIC_TIMESTAMP', '')
        monotonic = int(stamp) if isinstance(stamp, str) and stamp.isdecimal() else 0
        if detached is not None:
            if int(detached) == old:
                during_scan = detach_window is not None and detach_window[0] < monotonic <= detach_window[1]
                detached_old = after_failure or during_scan
            last_connection = None
        elif not after_failure or (detach_window is not None and monotonic <= detach_window[1]):
            # An early enumeration does not qualify the interrupted connection for recovery.
            detached_old = False
            last_connection = None
        else:
            last_connection = row if detached_old and int(attached) == new else None
    return last_connection


def reboot_reconnect(rows, new, since):
    """The initial enumeration after a Pi reboot cannot release the scan lease."""
    detached_printer = False
    attached = None
    attached_row = None
    identifiers_match = serial_matches = False
    for row in rows:
        message = row.get('MESSAGE')
        if not isinstance(message, str):
            continue
        match = USB_EVENT.match(message)
        if match:
            down, up = match.groups()
            if down is not None and attached == int(down) and identifiers_match and serial_matches:
                if attached != new and int(row['__REALTIME_TIMESTAMP']) > since:
                    detached_printer = True
            attached = int(up) if up is not None else None
            attached_row = row if up is not None else None
            identifiers_match = serial_matches = False
        elif attached is not None and message.startswith('usb 1-1.3: New USB device found,'):
            identifiers_match = message.startswith(USB_IDENTIFIERS)
        elif attached is not None and message.startswith('usb 1-1.3: SerialNumber: '):
            serial_matches = message == USB_SERIAL_EVENT
    if (detached_printer and attached == new and identifiers_match and serial_matches
            and int(attached_row['__REALTIME_TIMESTAMP']) > since):
        return attached_row
    return None


def kernel_connections(boot, limit):
    try:
        log = command('/usr/bin/journalctl', '-k', '-b', *limit, '--grep', r'^usb 1-1\.3: ',
                      '-o', 'json', '--no-pager')
    except subprocess.CalledProcessError as error:
        if error.returncode != 1 or error.stdout or error.stderr:
            raise
        log = ''
    return (row for row in map(json.loads, log.splitlines()) if row.get('_BOOT_ID') == boot)


def rotated_usb_history(journal):
    if not journal:
        return []
    try:
        log = command('/usr/bin/dmesg', '--color=never')
    except (OSError, subprocess.SubprocessError):
        return []
    ring = []
    for line in log.splitlines():
        match = KERNEL_RING_LINE.fullmatch(line)
        if match:
            seconds, micros, message = match.groups()
            ring.append((str(int(seconds) * 10**6 + int(micros)), message))
    observed = [(row.get('_SOURCE_MONOTONIC_TIMESTAMP'), row['MESSAGE']) for row in journal]
    if len(ring) <= len(observed) or ring[-len(observed):] != observed:
        return []
    # Only the journal may establish that a detach or attach happened after failure.
    return [dict(MESSAGE=message, __REALTIME_TIMESTAMP='0')
            for _, message in ring[:-len(observed)]]


def reboot_connection(boot, new, since):
    journal = list(kernel_connections(boot, ()))
    connection = reboot_reconnect(journal, new, since)
    if connection is None:
        history = rotated_usb_history(journal)
        if history:
            connection = reboot_reconnect(history + journal, new, since)
    return connection


def connection_identity(boot, last_connection):
    require(last_connection is not None, 'No current detach and reconnect after the failed operation in the kernel journal')
    stamp = last_connection.get('__MONOTONIC_TIMESTAMP', '')
    require(re.fullmatch('[0-9]+', stamp) and int(stamp) > 0, 'Invalid USB journal connection identity')
    return dict(boot_id=boot, attached_monotonic_usec=int(stamp))


def reconnect(old, new, since, scan_boot=None, detach_window=None):
    boot = current_boot_id()
    # Historical root receipts predate the explicit boot-ID field.
    rebooted = scan_boot != boot if scan_boot is not None else boot_started_usec() > since
    if not rebooted:
        require(new != old, 'Printer still has the pre-failure USB address')
    if rebooted:
        last_connection = reboot_connection(boot, new, since)
    else:
        limit = () if detach_window is not None else ('--since', f'@{since // 10**6}')
        rows = list(kernel_connections(boot, limit))
        last_connection = same_boot_reconnect(rows, old, new, since, detach_window)
        if last_connection is None:
            # During a long same-boot uptime, volatile journald may rotate out the original
            # disconnect of `old` (e.g. an earlier port cycle before a later power-cycle).
            # Fall back to the verified kernel ring prefix + current journal: `reboot_connection`
            # still requires a journal-verified detach and reattach of this exact printer strictly
            # after `since`, and `new != old` was already enforced above.
            last_connection = reboot_connection(boot, new, since)
    return connection_identity(boot, last_connection)


def pending_connection(new, since):
    boot = current_boot_id()
    # This lease has no saved address. Require both USB identities.
    return connection_identity(boot, reboot_connection(boot, new, since))


def service_states(units):
    text = command('/usr/bin/systemctl', 'show',
                   '-p', 'Id,ActiveState,LoadState,UnitFileState,Triggers,TriggeredBy,Job,FragmentPath,DropInPaths', *units)
    rows = [dict(line.split('=', 1) for line in group.splitlines()) for group in text.strip().split('\n\n')]
    return {row.pop('Id'): row for row in rows}


def states():
    return service_states(UNITS)


def independent_states():
    return service_states(INDEPENDENT_UNITS)


def service_configuration(row):
    return (row['LoadState'], row['UnitFileState'],
            frozenset(row['Triggers'].split()), frozenset(row['TriggeredBy'].split()))


def validate_independent_setup(current):
    for unit in INDEPENDENT_UNITS:
        row = current[unit]
        require(row['LoadState'] == 'loaded' and row['UnitFileState'] == 'static' and
                row['FragmentPath'] in (f'/lib/systemd/system/{unit}', f'/usr/lib/systemd/system/{unit}') and
                not row['DropInPaths'], f'Expected the installed independent unit {unit}')
    template, _ = root_receipt(INDEPENDENT_CONFIG, 'sane-template.bin', 0o644)
    pin, _ = root_receipt(INDEPENDENT_CONFIG, 'sane-template.sha256', 0o644)
    require(len(template) == 100 and pin.strip() == hashlib.sha256(template).hexdigest().encode('ascii'),
            'Independent SANE template and digest differ')
    try:
        spool = INDEPENDENT_SPOOL.lstat()
    except FileNotFoundError:
        return
    require(stat.S_ISDIR(spool.st_mode) and spool.st_uid == 0, 'Unexpected independent CUPS spool directory')
    require(not any(re.fullmatch(r'd[0-9]+-[0-9]+', entry.name) for entry in INDEPENDENT_SPOOL.iterdir()),
            'Independent CUPS already has queued document files')


def start_independent(current, desired):
    missing = [unit for unit in INDEPENDENT_UNITS if current[unit]['ActiveState'] != 'active']
    try:
        if missing:
            command('/usr/bin/systemctl', '--job-mode=fail', 'start', *missing)
        final = states() | independent_states()
        require(all(final[unit]['ActiveState'] == value and not final[unit].get('Job')
                    for unit, value in desired.items()), 'Independent services did not reach the requested state')
    except Exception:
        after = independent_states()
        started = [unit for unit in missing if after[unit]['ActiveState'] != 'inactive' or after[unit].get('Job')]
        if started:
            command('/usr/bin/systemctl', 'stop', *started)
        raise


def recover_pending(channel, restore):
    require(os.uname().nodename == 'printpi' and os.geteuid() == 0, 'Requires root on printpi')
    require(channel in ('management', 'scan-query'), 'Unknown pending recovery channel')
    marker = (channel + '\n').encode('ascii')
    fd = os.open(LEASE, (os.O_RDWR if restore else os.O_RDONLY) | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_gid == grp.getgrnam('lp').gr_gid and
                stat.S_IMODE(info.st_mode) == 0o660 and info.st_nlink == 1, 'Unexpected USB lease file')
        require(os.pread(fd, len(marker) + 1, 0) == marker, f'Expected exactly one pending {channel} lease')
        since = max(info.st_mtime_ns, info.st_ctime_ns) // 1000
        new = address()
        connection = pending_connection(new, since)
        legacy = states()
        require(legacy.keys() == set(UNITS) and all(row['ActiveState'] == 'inactive' and not row.get('Job')
                                                   for row in legacy.values()), 'Expected all legacy services idle')
        node = Path(f'/dev/bus/usb/001/{new:03d}')
        require(stat.S_ISCHR(node.stat().st_mode), 'Missing reconnected USB device node')
        users = subprocess.run(('/usr/bin/fuser', str(node)), capture_output=True, timeout=15)
        require(users.returncode == 1 and not users.stdout and not users.stderr, 'USB hold check failed')
        if channel == 'scan-query':
            expect_independent_idle()
            if restore:
                require_scan_probe_runtime()
                require_scan_settings(new, fd)
                expect_independent_idle()
                require(states() == legacy, 'Legacy services changed during recovery')
        require(os.path.samestat(info, LEASE.lstat()) and address() == new and
                pending_connection(new, since) == connection, 'The lease or USB connection changed during recovery')
        final = os.fstat(fd)
        require((info.st_mtime_ns, info.st_ctime_ns) == (final.st_mtime_ns, final.st_ctime_ns) and
                os.pread(fd, len(marker) + 1, 0) == marker, 'The USB marker changed during recovery')
        if restore:
            os.ftruncate(fd, 0)
            os.fsync(fd)
        return dict(previous_lease=channel, lease_inode=info.st_ino, lease_device=info.st_dev,
                    lease_modified_usec=since, new_address=new, connection=connection, restored=restore)
    finally:
        os.close(fd)


def expect_independent_idle():
    current = independent_states()
    require(current.keys() == set(INDEPENDENT_UNITS) and
            all(row['ActiveState'] == 'inactive' and not row.get('Job') for row in current.values()),
            'Expected all independent services idle')


def save(control, name, record):
    with tempfile.NamedTemporaryFile(mode='w', dir=control, prefix=f'.{name}-') as stream:
        json.dump(record, stream, sort_keys=True)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())
        os.link(stream.name, control / name, follow_symlinks=False)
    fd = os.open(control, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def run(control, digest, restore, *, independent=False):
    require(os.uname().nodename == 'printpi' and os.geteuid() == 0, 'Requires root on printpi')
    fd = os.open(control, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        # Recovery remains exclusive even when releasing the device lease for legacy startup.
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return recover(control, digest, restore, independent=independent)
    finally:
        os.close(fd)


def require_scan_probe_runtime():
    for path, required_mode in ((SCAN_PROBE, 0o005),
                                (SCAN_PROBE.with_name('libscan_usb_linux.so'), 0o004)):
        try:
            info = path.lstat()
        except OSError as error:
            raise ValueError(f'SCAN recovery runtime unavailable: {path}; scan lease retained') from error
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022 and
                info.st_mode & required_mode == required_mode,
                f'Invalid SCAN recovery runtime file: {path}; scan lease retained')


def require_scan_settings(address, lease_fd):
    scanner = pwd.getpwnam('saned')
    try:
        reply = subprocess.run((str(SCAN_PROBE), '--address', str(address), '--lease-fd', str(lease_fd)),
                               stdin=subprocess.DEVNULL, capture_output=True, cwd='/', timeout=45,
                               user=scanner.pw_uid, group=scanner.pw_gid,
                               extra_groups=(grp.getgrnam('lp').gr_gid, grp.getgrnam('scanner').gr_gid),
                               pass_fds=(lease_fd,), env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'})
    except subprocess.TimeoutExpired:
        raise ValueError('SCAN settings probe timed out after USB reconnect; scan lease retained') from None
    if reply.returncode == 0 and not reply.stdout and not reply.stderr:
        return
    detail = {
        b'setup\n': 'probe setup or initial USB identity check failed',
        b'claim\n': 'USB interface claim failed',
        b'write\n': 'settings request write failed',
        b'read\n': 'settings reply read failed',
        b'reply\n': 'unexpected settings reply',
        b'close\n': 'USB interface release unconfirmed',
        b'identity\n': 'final USB identity check failed',
    }.get(reply.stdout) if reply.returncode == 2 and not reply.stderr else None
    message = f' ({detail})' if detail else ''
    raise ValueError(f'SCAN settings exchange failed after USB reconnect{message}; scan lease retained')


def scan_lease_generation(info):
    return [info.st_mtime_ns, info.st_ctime_ns]


def require_same_scan_lease(fd, original):
    try:
        current = os.fstat(fd)
        named = LEASE.lstat()
    except OSError as error:
        raise ValueError('The pending scan lease changed during recovery') from error
    require(os.path.samestat(original, current) and os.path.samestat(current, named) and
            current.st_nlink == 1 and scan_lease_generation(current) == scan_lease_generation(original) and
            os.pread(fd, 6, 0) == b'scan\n', 'The pending scan lease changed during recovery')


def settle_scan_probe(control, evidence, connection, lease_fd, lease_info, require_admission):
    # A reassigned USB address alone does not identify one connection.
    prefix = f"reconnect-probe-{connection['boot_id']}-{connection['attached_monotonic_usec']}"
    record = {key: evidence[key] for key in ('child_sha256', 'new_address', 'lease_inode', 'lease_device')}
    record['connection'] = connection
    record['lease_generation'] = scan_lease_generation(lease_info)
    require_same_scan_lease(lease_fd, lease_info)
    settled = prefix + '-settled.json'
    try:
        raw, _ = root_receipt(control, settled)
    except FileNotFoundError:
        attempt = prefix + '-attempt.json'
        retry_error = ('SCAN settings probe already attempted on this USB connection; '
                       'reconnect the printer before retrying; scan lease retained')
        # Report an existing attempt regardless of whether the runtime is still
        # present. The exclusive save below also protects the publication itself.
        require(not os.path.lexists(control / attempt), retry_error)
        require_scan_probe_runtime()
        try:
            save(control, attempt, record)
        except FileExistsError:
            raise ValueError(retry_error) from None
        # Publishing an attempt can block. Do not send to a different
        # connection or a changed lease just because the intent is durable.
        require_admission()
        require_scan_settings(evidence['new_address'], lease_fd)
        require_admission()
        save(control, settled, record)
    else:
        require(json.loads(raw) == record, 'Settled SCAN settings probe does not match this recovery')


def recover(control, digest, restore, *, independent=False):
    old, since, original, scan_boot, detach_window = inspect_window(control, digest)
    new = address()
    reconnect_args = (old, new, since, scan_boot, detach_window)
    connection = reconnect(*reconnect_args)
    desired = {unit: original[unit]['ActiveState'] for unit in UNITS}
    if independent:
        desired = dict.fromkeys(UNITS, 'inactive') | dict.fromkeys(INDEPENDENT_UNITS, 'active')
    active = [unit for unit, value in desired.items() if value == 'active']
    node = Path(f'/dev/bus/usb/001/{new:03d}')
    require(stat.S_ISCHR(node.stat().st_mode), 'Missing reconnected USB device node')
    mode = 'r+b' if restore else 'rb'
    with os.fdopen(os.open(LEASE, (os.O_RDWR if restore else os.O_RDONLY) | os.O_NOFOLLOW), mode) as stream:
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_gid == grp.getgrnam('lp').gr_gid and
                stat.S_IMODE(info.st_mode) == 0o660 and info.st_nlink == 1, 'Unexpected scan lease')
        require(os.path.samestat(info, LEASE.lstat()) and address() == new, 'Lease or device changed')
        current = states()
        require(all(service_configuration(current[unit]) == service_configuration(original[unit]) for unit in UNITS),
                'Service configuration differs from the paused scan window')
        if independent:
            current.update(independent_states())
            require(not any(row.get('Job') for row in current.values()), 'A printer or scanner service has a pending job')
        base = dict(old_address=old, new_address=new, child_sha256=digest, previous_lease='scan',
                    lease_inode=info.st_ino, lease_device=info.st_dev, units=active)
        evidence = dict(base, connection=connection)
        if independent:
            evidence['target'] = 'independent'
        try:
            intent, _ = root_receipt(control, 'reconnect-intent.json')
        except FileNotFoundError:
            intent = None
        if intent is not None:
            existing = json.loads(intent)
            require(existing == evidence or (not independent and existing == base), 'Existing recovery receipt does not match')
            evidence = existing
        pending = stream.read(6)
        try:
            completed, _ = root_receipt(control, 'reconnect-restored.json')
        except FileNotFoundError:
            completed = None
        if completed is not None:
            result = dict(evidence, restored=True)
            require(intent is not None and json.loads(completed) == result and not pending and
                    all(current[unit]['ActiveState'] == value for unit, value in desired.items()),
                    'Completed recovery no longer matches the current lease or service state')
            return result
        def require_connection():
            require(address() == new and reconnect(*reconnect_args) == connection and address() == new,
                    'The USB connection changed during recovery')

        if pending:
            require(pending == b'scan\n' and info.st_mtime_ns // 1000 <= since, 'Unexpected pending scan lease')
            scan_services = current if independent else current | independent_states()
            require(scan_services.keys() == set(UNITS + INDEPENDENT_UNITS) and
                    all(row['ActiveState'] == 'inactive' and not row.get('Job') for row in scan_services.values()),
                    'Pause printer and scanner services before probing SCAN')

            def require_admission():
                require((states() | independent_states()) == scan_services,
                        'Printer or scanner services changed during recovery')
                require_connection()
                require_same_scan_lease(stream.fileno(), info)

            users = subprocess.run(('/usr/bin/fuser', str(node)), capture_output=True, timeout=15)
            require(users.returncode == 1 and not users.stdout and not users.stderr, 'USB hold check failed')
        else:
            require(intent is not None and all(current[unit]['ActiveState'] in
                    ({'active', 'inactive'} if unit in active else {'inactive'}) for unit in desired),
                    'The scan lease is empty without matching recovery evidence')
        if independent:
            validate_independent_setup(current)
        # Preflight is evidence for the state *after* fuser and any
        # independent setup checks, not just the state before they started.
        if pending:
            require_admission()
        else:
            require_connection()
        if not restore:
            return dict(evidence, restored=False)
        if pending:
            settle_scan_probe(control, base, connection, stream.fileno(), info, require_admission)
            require_admission()
            if intent is None:
                save(control, 'reconnect-intent.json', evidence)
                require_admission()
            stream.truncate(0)
            stream.flush()
            os.fsync(stream.fileno())
        if independent:
            # Hold the now-empty lease through startup so a job cannot reach USB mid-transition.
            start_independent(current, desired)
            evidence['restored'] = True
            save(control, 'reconnect-restored.json', evidence)
            return evidence
    missing = [unit for unit in active if current[unit]['ActiveState'] != 'active']
    if missing:
        command('/usr/bin/systemctl', 'start', *missing)
    final = states()
    require(all(final[unit]['ActiveState'] == original[unit]['ActiveState'] for unit in UNITS),
            'One or more original services failed to restore')
    evidence['restored'] = True
    save(control, 'reconnect-restored.json', evidence)
    return evidence


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('control', type=Path, nargs='?')
    parser.add_argument('child_sha256', nargs='?')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--restore', action='store_true')
    mode.add_argument('--restore-independent', action='store_true', help='restore using the installed independent services')
    mode.add_argument('--check-independent', action='store_true', help='verify independent recovery without changing state')
    mode.add_argument('--check-management', action='store_true', help='verify a pending management lease and USB reconnect')
    mode.add_argument('--restore-management', action='store_true', help='clear a verified pending management lease')
    mode.add_argument('--check-scan-query', action='store_true', help='check reconnect for a pending read-only scan settings query')
    mode.add_argument('--restore-scan-query', action='store_true', help='clear a pending scan-query lease after settings respond')
    args = parser.parse_args()
    try:
        if args.check_management or args.restore_management or args.check_scan_query or args.restore_scan_query:
            require(args.control is None and args.child_sha256 is None, 'Pending channel recovery takes no scan receipt')
            channel = 'scan-query' if args.check_scan_query or args.restore_scan_query else 'management'
            result = recover_pending(channel, args.restore_management or args.restore_scan_query)
        else:
            require(args.control is not None and re.fullmatch('[0-9a-f]{64}', args.child_sha256 or ''),
                    'Expected the scan control directory and recorded child SHA-256')
            result = run(args.control, args.child_sha256, args.restore or args.restore_independent,
                         independent=args.restore_independent or args.check_independent)
        print(json.dumps(result, sort_keys=True))
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
