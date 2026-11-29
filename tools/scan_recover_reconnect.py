"""Restore one interrupted Pi scan window after a verified device reconnect."""
import argparse
import fcntl
import grp
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile


PORT = Path('/sys/bus/usb/devices/1-1.3')
LEASE = Path('/var/lib/m1136-independent/usb.lease')
UNITS = ('airsaned.service', 'cups.service', 'cups.path', 'cups.socket')
USB_EVENT = re.compile(r'usb 1-1\.3: (?:USB disconnect, device number ([0-9]+)$|'
                       r'new high-speed USB device number ([0-9]+) using )')


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def command(*args):
    return subprocess.run(args, capture_output=True, text=True, timeout=30, check=True).stdout


def root_receipt(control, name):
    with os.fdopen(os.open(control / name, os.O_RDONLY | os.O_NOFOLLOW), 'rb') as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and
                stat.S_IMODE(info.st_mode) == 0o600 and info.st_size <= 65536, 'Unexpected root receipt')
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
    return spawn['address'], modified_ns // 1000, units


def address():
    values = {'busnum': '1', 'devpath': '1.3', 'idVendor': '03f0', 'idProduct': '042a',
              'serial': '000000000QHDAGR6PR1a'}
    require(all((PORT / name).read_text().strip() == value for name, value in values.items()) and
            hashlib.sha256((PORT / 'descriptors').read_bytes()).hexdigest() ==
            'e4969af455a2367264e76ae2a3ca9d45928224fadd4c54938ffeb212585b1f20',
            'Printer identity or descriptors differ')
    value = int((PORT / 'devnum').read_text())
    require(1 <= value <= 127, 'Invalid USB device address')
    return value


def reconnect(old, new, since):
    require(new != old, 'Printer still has the pre-failure USB address')
    detached_old = False
    last_connection = None
    rows = command('/usr/bin/journalctl', '-k', '-b', '--since', f'@{since // 10**6}',
                   '-o', 'json', '--no-pager').splitlines()
    for line in rows:
        row = json.loads(line)
        if int(row['__REALTIME_TIMESTAMP']) <= since:
            continue
        message = row.get('MESSAGE')
        match = USB_EVENT.match(message) if isinstance(message, str) else None
        if match is None:
            continue
        detached, attached = match.groups()
        if detached is not None:
            detached_old |= int(detached) == old
            last_connection = None
        else:
            last_connection = row if detached_old and int(attached) == new else None
    require(last_connection is not None,
            'No current detach and reconnect after the failed scan in the kernel journal')
    boot = last_connection.get('_BOOT_ID', '')
    stamp = last_connection.get('__MONOTONIC_TIMESTAMP', '')
    require(re.fullmatch('[0-9a-f]{32}', boot) and re.fullmatch('[0-9]+', stamp) and int(stamp) > 0,
            'Invalid USB journal connection identity')
    return dict(boot_id=boot, attached_monotonic_usec=int(stamp))


def states():
    text = command('/usr/bin/systemctl', 'show',
                   '-p', 'Id,ActiveState,LoadState,UnitFileState,Triggers,TriggeredBy', *UNITS)
    units = [dict(line.split('=', 1) for line in group.splitlines()) for group in text.strip().split('\n\n')]
    return {unit.pop('Id'): unit for unit in units}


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


def run(control, digest, restore):
    require(os.uname().nodename == 'printpi' and os.geteuid() == 0, 'Requires root on printpi')
    fd = os.open(control, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        # The device lease must be released before starting services. Serialize recovery separately.
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return recover(control, digest, restore)
    finally:
        os.close(fd)


def recover(control, digest, restore):
    old, since, original = inspect_window(control, digest)
    new = address()
    connection = reconnect(old, new, since)
    active = [unit for unit in UNITS if original[unit]['ActiveState'] == 'active']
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
        keys = ('LoadState', 'UnitFileState', 'Triggers', 'TriggeredBy')
        require(all(all(current[unit][key] == original[unit][key] for key in keys) for unit in UNITS),
                'Service configuration differs from the paused scan window')
        base = dict(old_address=old, new_address=new, child_sha256=digest, previous_lease='scan',
                    lease_inode=info.st_ino, lease_device=info.st_dev, units=active)
        evidence = dict(base, connection=connection)
        try:
            intent, _ = root_receipt(control, 'reconnect-intent.json')
        except FileNotFoundError:
            intent = None
        if intent is not None:
            existing = json.loads(intent)
            require(existing == evidence or existing == base, 'Existing recovery receipt does not match')
            evidence = existing
        pending = stream.read(6)
        try:
            completed, _ = root_receipt(control, 'reconnect-restored.json')
        except FileNotFoundError:
            completed = None
        if completed is not None:
            result = dict(evidence, restored=True)
            require(intent is not None and json.loads(completed) == result and not pending and
                    all(current[unit]['ActiveState'] == original[unit]['ActiveState'] for unit in UNITS),
                    'Completed recovery no longer matches the current lease or service state')
            return result
        if pending:
            require(pending == b'scan\n' and info.st_mtime_ns // 1000 <= since and
                    all(current[unit]['ActiveState'] == 'inactive' for unit in UNITS),
                    'Unexpected pending scan lease or service state')
            users = subprocess.run(('/usr/bin/fuser', str(node)), capture_output=True, timeout=15)
            require(users.returncode == 1 and not users.stdout and not users.stderr, 'USB hold check failed')
        else:
            require(intent is not None and all(current[unit]['ActiveState'] in
                    ({'active', 'inactive'} if unit in active else {'inactive'}) for unit in UNITS),
                    'The scan lease is empty without matching recovery evidence')
        if not restore:
            return dict(evidence, restored=False)
        require(address() == new and reconnect(old, new, since) == connection,
                'The USB connection changed during recovery')
        if pending:
            if intent is None:
                save(control, 'reconnect-intent.json', evidence)
            stream.truncate(0)
            stream.flush()
            os.fsync(stream.fileno())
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
    parser.add_argument('control', type=Path)
    parser.add_argument('child_sha256')
    parser.add_argument('--restore', action='store_true')
    args = parser.parse_args()
    try:
        require(re.fullmatch('[0-9a-f]{64}', args.child_sha256), 'Expected the recorded child SHA-256')
        print(json.dumps(run(args.control, args.child_sha256, args.restore), sort_keys=True))
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
