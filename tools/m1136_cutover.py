# SPDX-License-Identifier: GPL-2.0-or-later
"""Switch the fixed printpi between legacy and independent services."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import time
from uuid import uuid4

from driver_reimplementation.print_maintenance_scanner import reduce_scanner_status
from driver_reimplementation.usb_lease import usb_lease
from tools import m1136_boot_mode as mode
from tools import m1136_network, print_first_page_live_status as legacy_status
from tools import scan_recover_reconnect as recovery


CONTROL = recovery.LEASE.parent / 'cutover'
ORIGINAL = 'current.json'
LEGACY = mode.LEGACY
INDEPENDENT = recovery.INDEPENDENT_UNITS
UNITS = LEGACY + INDEPENDENT
CUPS_SOCKET = '/run/m1136-independent-cups/cups.sock'
SCAN_SOCKET = '/run/m1136-independent-airsane/eSCL.sock'
LEGACY_AVAHI = m1136_network.AVAHI_DIR / 'hp-m1136-airprint.service'
LEGACY_AVAHI_BACKUP = m1136_network.AVAHI_DIR / '.m1136-cutover-legacy-airprint'
ENV = {'PATH': '/usr/bin:/bin', 'LC_ALL': 'C', 'SYSTEMD_COLORS': '0'}
require = recovery.require


def command(*args, timeout=15):
    return subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                          cwd='/', env=ENV, timeout=timeout, check=True).stdout


def change(verb, units):
    if units:
        command('/usr/bin/systemctl', '--job-mode=fail', verb, *units, timeout=270)


def snapshot(*, allow_masked=False):
    rows = recovery.service_states(UNITS)
    displaced = allow_masked and mode.exists(mode.override_backup())
    require(rows.keys() == set(UNITS) and all(
        (row['LoadState'] == 'loaded' or allow_masked and unit in LEGACY and row['LoadState'] == 'masked'
         or displaced and unit == mode.OVERRIDE and row['LoadState'] == 'not-found')
        and row['ActiveState'] in ('active', 'inactive', 'failed') and not row.get('Job')
        for unit, row in rows.items()), 'Service state changing or incomplete')
    return rows


def active(rows):
    return tuple(unit for unit in UNITS if rows[unit]['ActiveState'] == 'active')


def configuration(rows):
    return {
        unit: [row[key] for key in ('UnitFileState', 'FragmentPath', 'DropInPaths')]
        + [sorted(row.get(key, '').split()) for key in ('Triggers', 'TriggeredBy')]
        for unit, row in rows.items()
    }


def require_active(rows, expected):
    require(active(rows) == tuple(expected) and all(
        row['ActiveState'] != 'failed' for row in rows.values()), 'Unexpected active or failed service set')


def check_independent_setup(rows):
    recovery.validate_independent_setup(rows)
    program = Path(m1136_network.airsane_program())
    require(program.is_file() and os.access(program, os.X_OK), 'Independent AirSane executable is unavailable')
    return recovery.address(), m1136_network.read_profile(m1136_network.CONFIG)


def require_unclaimed(address):
    node = Path(f'/dev/bus/usb/001/{address:03d}')
    require(recovery.address() == address and stat.S_ISCHR(node.stat().st_mode),
            'Printer USB connection changed during cutover')
    users = subprocess.run(('/usr/bin/fuser', str(node)), stdin=subprocess.DEVNULL, capture_output=True,
                           cwd='/', env=ENV, timeout=15)
    require(users.returncode == 1 and not users.stdout and not users.stderr, 'Printer USB device is still held')


def require_empty_spool():
    spool = recovery.INDEPENDENT_SPOOL
    try:
        info = spool.lstat()
    except FileNotFoundError:
        return
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0, 'Unexpected independent CUPS spool')
    require(not any(re.fullmatch(r'd[0-9]+-[0-9]+', item.name) for item in spool.iterdir()),
            'Independent CUPS spool contains document data')


def independent_idle(rows, profile, *, require_queue=False):
    if rows[INDEPENDENT[0]]['ActiveState'] == 'active':
        require(not command('/usr/bin/lpstat', '-h', CUPS_SOCKET, '-W', 'not-completed', '-o').strip(),
                'Independent CUPS has unfinished jobs')
        if require_queue:
            require(command('/usr/bin/lpstat', '-h', CUPS_SOCKET, '-v', 'M1136Independent').strip()
                    == b'device for M1136Independent: m1136usb:/printer', 'Independent print queue is unavailable')
    if rows[INDEPENDENT[1]]['ActiveState'] == 'active':
        source = f'http://{profile.address}:{profile.escl_port}' if profile else 'http://localhost'
        socket_args = () if profile else ('--unix-socket', SCAN_SOCKET)
        raw = command('/usr/bin/curl', '-q', '--noproxy', '*', '-fsS', '--max-time', '5',
                      '--max-filesize', '65536', *socket_args, source + '/eSCL/ScannerStatus')
        scan = reduce_scanner_status(raw)
        require(scan['classification'] == 'reported-idle-no-nonterminal-jobs',
                'Independent scanner reports work or unknown status')


def wait_for_independent(profile, expected_configuration):
    deadline = time.monotonic() + 20
    while True:
        rows = snapshot()
        require_active(rows, INDEPENDENT)
        require(configuration(rows) == expected_configuration, 'Service configuration changed during activation')
        try:
            independent_idle(rows, profile, require_queue=True)
        except subprocess.CalledProcessError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.5)
        else:
            return


def receipt(name=ORIGINAL, *, this_boot=True):
    raw, _ = recovery.root_receipt(CONTROL, name)
    record = json.loads(raw)
    if this_boot:
        require(record['boot_id'] == recovery.current_boot_id(),
                'Cutover was recorded on another boot; inspect the current service state')
    original = tuple(record['legacy_active'])
    require(original == tuple(unit for unit in LEGACY if unit in original) and 'cups.service' in original,
            'Invalid legacy activation receipt')
    return record, original


def stop_independent(before, original, *, allow_masked=False):
    running = active(before)
    require(not (set(running) & set(LEGACY) and set(running) & set(INDEPENDENT)),
            'Legacy and independent services are both active')
    change('stop', tuple(unit for unit in INDEPENDENT if unit in running))
    after = snapshot(allow_masked=allow_masked)
    change('reset-failed', tuple(unit for unit in INDEPENDENT if after[unit]['ActiveState'] == 'failed'))
    require(all(unit in original for unit in active(snapshot(allow_masked=allow_masked))),
            'Independent service did not stop')


def archive_receipt(name, prefix='restored-'):
    archive = CONTROL / (prefix + uuid4().hex + '.json')
    (CONTROL / name).rename(archive)
    mode.sync_directory(CONTROL)
    return archive


def reload_manager():
    command('/usr/bin/systemctl', 'daemon-reload')


def displace_legacy_avahi():
    if not mode.exists(LEGACY_AVAHI) or mode.exists(LEGACY_AVAHI_BACKUP):
        return
    info = LEGACY_AVAHI.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == mode.OWNER and not info.st_mode & 0o022,
            f'Unexpected legacy AirPrint Avahi file: {LEGACY_AVAHI}')
    LEGACY_AVAHI.rename(LEGACY_AVAHI_BACKUP)
    mode.sync_directory(LEGACY_AVAHI.parent)


def restore_legacy_avahi():
    if not mode.exists(LEGACY_AVAHI_BACKUP) or mode.exists(LEGACY_AVAHI):
        return
    info = LEGACY_AVAHI_BACKUP.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == mode.OWNER and not info.st_mode & 0o022,
            f'Unexpected legacy AirPrint Avahi backup: {LEGACY_AVAHI_BACKUP}')
    LEGACY_AVAHI_BACKUP.rename(LEGACY_AVAHI)
    mode.sync_directory(LEGACY_AVAHI.parent)


def require_visible_configuration(rows, saved, override):
    observed = configuration(rows)
    displaced = override is not None and mode.exists(mode.override_backup())
    visible = (unit for unit in UNITS if rows[unit]['LoadState'] == 'loaded'
               and not (displaced and unit == mode.OVERRIDE))
    require(all(observed[unit] == saved[unit] for unit in visible), 'Service configuration changed during cutover')


def enable_on_boot():
    record, _ = receipt()
    require(not mode.exists(CONTROL / mode.RESTORING), 'Finish restoring legacy boot mode first')
    pending = mode.exists(CONTROL / mode.BOOT)
    with usb_lease(recovery.LEASE):
        if pending:
            recorded, _ = receipt(mode.BOOT)
            override = recorded.pop('airsane_override', None)
            require(recorded == record, 'The boot and runtime cutover receipts differ')
        else:
            override = mode.existing_override()
        mode.check_links(fresh=not pending, override=override)
        before = snapshot(allow_masked=pending)
        require_active(before, INDEPENDENT)
        require_visible_configuration(before, record['configuration'], override)
        if not pending and override is not None:
            require(before[mode.OVERRIDE]['FragmentPath'] == str(mode.SYSTEMD / mode.OVERRIDE),
                    'Systemd is not using the local AirSane unit')
        profile = m1136_network.read_profile(m1136_network.CONFIG)
        independent_idle(before, profile, require_queue=True)
        if not pending:
            recovery.save(CONTROL, mode.BOOT, dict(record, airsane_override=override))
        mode.enable_links(override)
        reload_manager()
        mode.check_links(complete=True, override=override)
        after = snapshot(allow_masked=True)
        require_active(after, INDEPENDENT)
        require(all(after[unit]['LoadState'] == after[unit]['UnitFileState'] == 'masked' for unit in LEGACY),
                'Systemd did not load the legacy service masks')
    return {'result': 'independent-enabled-on-boot', 'active': list(INDEPENDENT),
            'receipt': str(CONTROL / mode.BOOT)}


def disable_on_boot():
    enabled = mode.exists(CONTROL / mode.BOOT)
    restoring = mode.exists(CONTROL / mode.RESTORING)
    require(enabled != restoring, 'Expected exactly one active boot cutover receipt')
    name = mode.BOOT if enabled else mode.RESTORING
    record, original = receipt(name, this_boot=False)
    override = record.get('airsane_override')
    with usb_lease(recovery.LEASE):
        mode.check_links(fresh=not enabled, override=override)
        before = snapshot(allow_masked=enabled)
        saved = record['configuration']
        require_visible_configuration(before, saved, override)
        if enabled:
            profile = (m1136_network.read_profile(m1136_network.CONFIG)
                       if INDEPENDENT[1] in active(before) else None)
            independent_idle(before, profile)
            require_empty_spool()
            stop_independent(before, original, allow_masked=True)
            require_empty_spool()
            mode.disable_links(override)
            reload_manager()
            require(configuration(snapshot()) == saved, 'Original systemd configuration was not restored')
            (CONTROL / mode.BOOT).rename(CONTROL / mode.RESTORING)
            mode.sync_directory(CONTROL)
        else:
            require(not set(active(before)) & set(INDEPENDENT), 'Independent service restarted during rollback')
    # Legacy CUPS and AirSane validate this same lease on startup.
    restore_legacy_avahi()
    current = active(snapshot())
    change('start', tuple(unit for unit in original if unit not in current))
    final = snapshot()
    # A reboot during the final restoring phase can already have activated
    # other legacy units through their original boot links. Leave those alone.
    expected = tuple(unit for unit in LEGACY if unit in set(original) | set(current))
    require_active(final, expected)
    require(configuration(final) == saved, 'Service configuration changed during rollback')
    if mode.exists(CONTROL / ORIGINAL):
        archive_receipt(ORIGINAL)
    archive = archive_receipt(mode.RESTORING, 'boot-restored-')
    return {'result': 'legacy-boot-restored', 'active': list(active(final)), 'receipt': str(archive)}


def rollback(*, automatic=False):
    record, original = receipt()
    profile = m1136_network.read_profile(m1136_network.CONFIG)
    with usb_lease(recovery.LEASE):
        before = snapshot()
        require(configuration(before) == record['configuration'], 'Service configuration changed during cutover')
        independent_idle(before, profile)
        # The independent spool persists across a stop or partial startup.
        require_empty_spool()
        stop_independent(before, original)
        require_empty_spool()
    # The legacy activation guard acquires this same lease on start.
    restore_legacy_avahi()
    running = active(snapshot())
    change('start', tuple(unit for unit in original if unit not in running))
    final = snapshot()
    require_active(final, original)
    require(configuration(final) == record['configuration'], 'Service configuration changed during rollback')
    archive = archive_receipt(ORIGINAL)
    return {'result': 'legacy-restored', 'active': list(original), 'receipt': str(archive), 'automatic': automatic}


def activate():
    before = snapshot()
    original = active(before)
    require_active(before, original)
    require('cups.service' in original and all(unit in LEGACY for unit in original),
            'Expected the legacy scheduler and no independent services active')
    address, profile = check_independent_setup(before)
    # Reject existing unresolved attempts before querying or changing services.
    with usb_lease(recovery.LEASE):
        legacy_status.survey(scanner_inactive='airsaned.service' not in original)
        require(snapshot() == before, 'Service state changed during the legacy status checks')
        recovery.save(CONTROL, ORIGINAL, {'boot_id': recovery.current_boot_id(),
                                         'legacy_active': list(original), 'configuration': configuration(before)})
        try:
            change('stop', tuple(unit for unit in reversed(LEGACY) if unit in original))
            require_active(snapshot(), ())
            require_unclaimed(address)
            displace_legacy_avahi()
            change('start', INDEPENDENT)
            wait_for_independent(profile, configuration(before))
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            startup_error = exc
            # Type=exec can report success before the local application sockets
            # exist. Stop a partially started stack before releasing the lease.
            try:
                current = snapshot()
                require(configuration(current) == configuration(before), 'Service configuration changed')
                stop_independent(current, original)
            except (OSError, ValueError, subprocess.SubprocessError) as cleanup_error:
                raise ValueError(f'Cutover failed ({exc}); rollback pending ({cleanup_error}); '
                                 'original receipt retained') from cleanup_error
        else:
            return {'result': 'independent-active', 'active': list(INDEPENDENT), 'receipt': str(CONTROL / ORIGINAL)}
    try:
        rollback(automatic=True)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise ValueError(f'Cutover failed ({startup_error}); rollback pending ({exc}); original receipt retained') from exc
    raise ValueError(f'Cutover failed ({startup_error}); legacy services restored') from startup_error


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = {'activate': activate, 'rollback': rollback, 'enable-on-boot': enable_on_boot,
               'disable-on-boot': disable_on_boot}
    parser.add_argument('action', choices=actions)
    args = parser.parse_args(argv)
    try:
        host = os.uname()
        require((host.sysname, host.nodename, host.machine, os.geteuid()) == ('Linux', 'printpi', 'armv6l', 0),
                'Requires root on the fixed ARMv6 printpi')
        os.chdir('/')
        CONTROL.mkdir(mode=0o700, exist_ok=True)
        mode.sync_directory(CONTROL.parent)
        fd = os.open(CONTROL, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            info = os.fstat(fd)
            require(info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o700,
                    'Cutover receipt directory must be private to root')
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if args.action in ('activate', 'rollback'):
                require(not any(mode.exists(CONTROL / item) for item in (mode.BOOT, mode.RESTORING)),
                        'Use disable-on-boot to restore the permanent mode')
            result = actions[args.action]()
        finally:
            os.close(fd)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    raise SystemExit(main())
