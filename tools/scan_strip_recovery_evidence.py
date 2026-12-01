# SPDX-License-Identifier: GPL-2.0-or-later
"""Summarize a stopped strip window from pinned, root-owned receipts only."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat

from tools.scan_capture_package import encoded, need, read, sha256_pin
from tools.scan_strip_package import PROFILES, TEMPLATE_PIN


LIMIT = 65536
ROOT_EVENTS = ('window-begin', 'paused-census', 'child-spawn-intent', 'child-wait-return', 'window-stopped')
IDENTITY_FIELDS = ('boot_id', 'address', 'node_identity', 'port_identity', 'interface_identity')
ACKNOWLEDGED = 'known-settings-acknowledged-released-without-start'
MISMATCH = 'known-settings-changed-before-lock'
UNITS = {'airsaned.service', 'cups.service', 'cups.path', 'cups.socket'}


def canonical(raw):
    row = json.loads(raw)
    need(type(row) is dict and encoded(row) == raw, 'canonical receipt record')
    return row


def events(rows, limit, *, select=None):
    need(type(rows) is list and 0 < len(rows) <= limit and
         all(type(row) is dict and type(row.get('sequence')) is int and row['sequence'] == index and
             type(row.get('event')) is str for index, row in enumerate(rows)), 'receipt event sequence')
    if select is not None:
        rows = [row for row in rows if row['event'] in select]
    names = [row['event'] for row in rows]
    need(len(set(names)) == len(names), 'duplicate receipt event')
    return dict(zip(names, rows))


def numbers(value, sizes):
    return type(value) is list and len(value) in sizes and all(type(item) is int and item >= 0 for item in value)


def phase_result(child, stage, profile):
    value = child[stage]
    need(type(value) is dict and type(value.get('plan')) is dict and value['plan'].get('profile') == profile and
         value['plan'].get('settings_sha256') == PROFILES[child['profile']].set_sha256 and
         value['plan'].get('template_sha256') == child['template_sha256'] and
         sha256_pin(value.get('manifest_sha256')), 'strip phase result pin')
    need(type(value.get('result')) is str and type(value.get('protocol_ownership')) is str and
         all(type(value.get(key)) is bool for key in ('scan_may_have_started', 'native_pending', 'local_closed',
                                                     'query_local_closed')), 'bounded phase state')
    facts = {key: value[key] for key in ('result', 'protocol_ownership', 'scan_may_have_started', 'native_pending',
                                         'local_closed', 'query_local_closed', 'manifest_sha256')}
    backend_error = value.get('transport_backend_error')
    if backend_error is not None:
        need(type(backend_error) is str and len(backend_error) <= 256, 'bounded transport error')
        facts['transport_backend_error'] = backend_error
    return facts


def inspect_receipts(log, stdout, stderr, *, package_sha256, child_sha256):
    """Describe the last child-reported intent without interpreting live USB state."""
    need(sha256_pin(package_sha256) and sha256_pin(child_sha256) and
         type(log) is bytes and 0 < len(log) <= LIMIT and type(stdout) is bytes and 0 < len(stdout) <= LIMIT and
         stderr == b'' and hashlib.sha256(stdout).hexdigest() == child_sha256, 'bounded pinned root receipts')
    rows = [canonical(line) for line in log.splitlines(keepends=True)]
    root = events(rows, 96, select=ROOT_EVENTS)
    need(list(root) == list(ROOT_EVENTS) and rows[0]['event'] == 'window-begin' and
         rows[-1]['event'] == 'window-stopped' and
         not any(row['event'] in ('window-finished', 'known-child-cleanup') for row in rows),
         'stopped strip window order')
    begin, paused, spawn, wait, stopped = (root[name] for name in ROOT_EVENTS)
    boot, address, node, port, interfaces = (begin[key] for key in IDENTITY_FIELDS)
    need(begin.get('package_sha256') == package_sha256 and type(boot) is str and re.fullmatch('[0-9a-f]{32}', boot) and
         type(address) is int and 1 <= address <= 127 and numbers(node, (3, 4)) and numbers(port, (2,)) and
         type(interfaces) is list and bool(interfaces), 'root strip package and device identity')
    need(numbers(paused.get('node_identity'), (3, 4)) and paused['node_identity'][:3] == node[:3] and
         all(encoded(paused[key]) == encoded(begin[key]) for key in ('boot_id', 'port_identity', 'interface_identity')) and
         paused.get('address', address) == address and
         spawn.get('boot_id', boot) == boot and spawn.get('address', address) == address and
         stopped.get('child_spawned', True) is True, 'same strip window and child identity')
    units = begin.get('units')
    need(type(units) is dict and set(units) == UNITS and
         all(type(unit) is dict and unit.get('ActiveState') in ('active', 'inactive') and not unit.get('Job')
             for unit in units.values()), 'original legacy service coverage')
    need(all(type(wait.get(key)) is int for key in ('returncode', 'stdout_bytes', 'stderr_bytes')) and
         (wait['returncode'], wait['stdout_bytes'], wait['stderr_bytes']) == (4, len(stdout), 0) and
         wait.get('child_stdout_sha256', child_sha256) == child_sha256, 'owned unresolved strip child wait')

    child = canonical(stdout)
    need(set(child) == {'schema', 'profile', 'address', 'template_sha256', 'library_sha256', 'output',
                        'classification', 'events', 'qualification', 'capture', 'error'} and
         child['schema'] == 'm1136-strip-child-v1' and child['classification'] == 'unknown-ownership' and
         type(child['profile']) is str and child['profile'] in PROFILES and type(child['address']) is int and
         child['address'] == address and type(child['output']) is str and Path(child['output']).is_absolute() and
         begin.get('output', child['output']) == child['output'] and
         child['template_sha256'] == TEMPLATE_PIN and sha256_pin(child['library_sha256']),
         'unresolved strip child envelope')
    reported = events(child['events'], 10)
    need(list(reported)[:2] == ['connection', 'qualification-intent'] and
         reported['connection'] == dict(sequence=0, event='connection', boot_id=boot,
                                        node_identity=node[:3], port_identity=port), 'strip child connection and intent')
    strip = PROFILES[child['profile']]
    order = ['connection', 'qualification-intent']
    latest = 'scan-settings'
    qualification = capture = accepted = accepted_stage = None
    if 'qualification-return' in reported:
        order.append('qualification-return')
        qualification = phase_result(child, 'qualification', strip.configuration)
        need(child['qualification'].get('configuration_only') is True and
             qualification['scan_may_have_started'] is False, 'configuration-only result')
    else:
        need(child['qualification'] is None, 'qualification result lacks phase event')
    if 'qualification-verified' in reported:
        order.append('qualification-verified')
        accepted = reported['qualification-verified'].get('classification')
        need(qualification is not None and accepted in (ACKNOWLEDGED, MISMATCH) and
             qualification['protocol_ownership'] == 'none' and not qualification['native_pending'] and
             qualification['local_closed'] and qualification['query_local_closed'] and
             child['qualification'].get('configuration_complete') is (accepted == ACKNOWLEDGED) and
             qualification['result'] == ('scan-cancelled-and-closed' if accepted == ACKNOWLEDGED else
                                         'settings-changed-before-lock'),
             'reported accepted qualification')
        accepted_stage = 'qualification'
    if 'cancelled-before-capture' in reported:
        need(accepted == ACKNOWLEDGED and 'capture-intent' not in reported, 'qualification cancellation order')
        order.append('cancelled-before-capture')
    if 'capture-intent' in reported:
        need(accepted == ACKNOWLEDGED, 'capture lacks accepted qualification')
        order.append('capture-intent')
        latest = 'scan-query'
        if 'capture-lock-intent' in reported:
            order.append('capture-lock-intent')
            latest = 'scan'
        if 'capture-return' in reported:
            order.append('capture-return')
            capture = phase_result(child, 'capture', strip.capture)
            need(not capture['scan_may_have_started'] or latest == 'scan', 'START lacks capture lock intent')
        if 'capture-verified' in reported:
            order.append('capture-verified')
            accepted = reported['capture-verified'].get('classification')
            need(capture is not None and accepted in (MISMATCH, 'known-scan-normal', 'known-scan-rejected',
                                                     'known-scan-cancelled') and
                 capture['protocol_ownership'] == 'none' and not capture['native_pending'] and
                 capture['local_closed'] and capture['query_local_closed'], 'reported accepted capture')
            accepted_stage = 'capture'
    need(list(reported) == order and (capture is not None or child['capture'] is None), 'unresolved strip phase order')
    pending = stopped.get('pending_lease')
    need(pending in (None, 'empty', 'scan-settings', 'scan-query', 'scan', 'other', 'unknown'),
         'root-reported lease state')
    lease_identity = begin.get('lease_identity')
    need((lease_identity is None or numbers(lease_identity, (2,))) and stopped.get('lease_identity') == lease_identity,
         'stable recorded lease identity')
    if lease_identity is not None:
        need(stopped.get('child_spawned') is True and stopped.get('spawn_attempted') is True,
             'root terminal event must confirm owned child launch')
    timing = [row.get('monotonic_usec') for row in (spawn, wait, stopped)]
    known_times = [value for value in timing if value is not None]
    need(all(type(value) is int and value > 0 for value in known_times) and
         known_times == sorted(set(known_times)), 'ordered owned process and terminal journal times')
    return dict(schema='m1136-strip-recovery-evidence-v1', package_sha256=package_sha256, child_sha256=child_sha256,
                profile=child['profile'], library_sha256=child['library_sha256'], boot_id=boot, address=address,
                node_identity=node, port_identity=port,
                interface_identity=interfaces, original_units=units, first_reported_intent='scan-settings',
                last_reported_intent=latest, last_child_accepted_phase=accepted_stage,
                last_child_accepted_classification=accepted, root_reported_pending_lease=pending, qualification=qualification,
                capture=capture, lease_identity=lease_identity, monotonic_usec=timing, restoration_authorized=False)


def inspect(control, *, package_sha256, child_sha256):
    control = Path(control)
    need(sha256_pin(package_sha256) and control.name in (package_sha256, 'root-control'),
         'expected digest-named strip evidence or original root-control directory')
    fd = os.open(control, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        before = os.fstat(fd)
        need((before.st_uid, before.st_gid, stat.S_IMODE(before.st_mode)) == (0, 0, 0o700),
             'private root-owned strip control directory')
        journal = os.stat('events.jsonl', dir_fd=fd, follow_symlinks=False)
        result = inspect_receipts(read(fd, 'events.jsonl', LIMIT, 0o600, owner=0),
                                  read(fd, 'child.stdout', LIMIT, 0o600, owner=0),
                                  read(fd, 'child.stderr', 0, 0o600, owner=0),
                                  package_sha256=package_sha256, child_sha256=child_sha256)
        after = os.lstat(control)
        need(os.path.samestat(before, after) and before.st_mtime_ns == after.st_mtime_ns and
             before.st_ctime_ns == after.st_ctime_ns, 'strip control directory changed during inspection')
        latest = os.stat('events.jsonl', dir_fd=fd, follow_symlinks=False)
        need(os.path.samestat(journal, latest) and (journal.st_mtime_ns, journal.st_ctime_ns) ==
             (latest.st_mtime_ns, latest.st_ctime_ns), 'terminal journal changed during inspection')
        result['terminal_journal_realtime_usec'] = max(latest.st_mtime_ns, latest.st_ctime_ns) // 1000
        return result
    finally:
        os.close(fd)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('control', type=Path)
    parser.add_argument('--package-sha256', required=True)
    parser.add_argument('--child-sha256', required=True)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(inspect(args.control, package_sha256=args.package_sha256, child_sha256=args.child_sha256),
                         sort_keys=True))
    except (KeyError, OSError, ValueError) as error:
        parser.exit(2, f'{error}\n')


if __name__ == '__main__':
    main()
