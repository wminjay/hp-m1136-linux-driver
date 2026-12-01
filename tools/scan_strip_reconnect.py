# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only qualification evidence for a retained strip lease after reconnect."""

from tools import scan_recover_reconnect as legacy
from tools.print_first_page_issue import same_scan_connection
from tools.scan_capture_package import need


UNSETTLED_PROTOCOL = {'possible', 'lock-acknowledged-release-unconfirmed'}


def retained_phase(window):
    """Require a returned and locally closed phase, even when USB protocol ownership is unresolved."""
    phase = window['root_reported_pending_lease']
    need(phase in ('scan-settings', 'scan-query', 'scan') and phase == window['last_reported_intent'],
         'Retained strip lease does not match the last reported intent')
    stage = 'qualification' if phase == 'scan-settings' else 'capture'
    record = window[stage]
    need(record is not None and record['result'] == 'scan-not-completed' and record['native_pending'] is False and
         record['local_closed'] is True and record['query_local_closed'] is True,
         'Strip phase did not report a settled local host context')
    if phase == 'scan-settings':
        need(window['last_child_accepted_phase'] is None and record['scan_may_have_started'] is False and
             record['protocol_ownership'] in UNSETTLED_PROTOCOL, 'Unresolved configuration-only release required')
    else:
        need(window['last_child_accepted_phase'] == 'qualification', 'Accepted configuration before acquisition required')
        if phase == 'scan-query':
            need(record['scan_may_have_started'] is False and record['protocol_ownership'] == 'none',
                 'Unresolved read-only settings phase required')
        else:
            need(record['protocol_ownership'] in UNSETTLED_PROTOCOL, 'Unresolved acquisition release required')
    return phase, record


def paused(current, original):
    need(set(current) == set(legacy.UNITS) | set(legacy.INDEPENDENT_UNITS) and
         all(row['ActiveState'] == 'inactive' and not row.get('Job') for row in current.values()),
         'All legacy and independent services must be idle without pending jobs')
    need(all(legacy.service_configuration(current[unit]) == legacy.service_configuration(original[unit])
             for unit in legacy.UNITS), 'Legacy service configuration changed since the strip window')


def verify_reconnect(window, *, observe):
    """Check pinned inspection output and two trusted host snapshots around kernel proof.

    The future root caller must maintain its exclusive evidence and lease locks
    throughout. Its observer must validate the provisioned lease FD/path and
    run the scanner holder census for the fixed sysfs device address. This
    function neither probes SCAN nor changes state.
    """
    need(window.get('schema') == 'm1136-strip-recovery-evidence-v1' and window.get('restoration_authorized') is False,
         'Pinned stopped strip evidence required')
    phase, record = retained_phase(window)
    since = window.get('terminal_journal_realtime_usec')
    spawn, wait, terminal = window['monotonic_usec']
    need(type(since) is int and since > 0 and all(type(stamp) is int for stamp in (spawn, wait, terminal)) and
         0 < spawn < wait <= terminal and window['lease_identity'] is not None,
         'Terminal strip journal time and pinned lease identity required')

    def bookend():
        observed = observe()
        need(list(observed['lease_identity']) == window['lease_identity'] and
             observed['lease_marker'] == (phase + '\n').encode('ascii') and
             type(observed['lease_changed_usec']) is int and 0 < observed['lease_changed_usec'] <= since,
             'Original retained strip lease changed')
        paused(observed['units'], window['original_units'])
        need(type(observed['address']) is int and 1 <= observed['address'] <= 127,
             'Invalid reconnected printer address')
        return observed

    before = bookend()
    old, new = window['address'], before['address']
    boot = before['boot_id']
    if boot == window['boot_id']:
        need(old != new and list(before['census']['node_identity'][:3]) != window['node_identity'][:3],
             'Printer still on the original USB connection')
    error = record.get('transport_backend_error', '')
    detach_window = (spawn, wait) if phase == 'scan' and legacy.NO_DEVICE.fullmatch(error) else None
    connection = legacy.reconnect(old, new, since, window['boot_id'], detach_window)
    need(connection['boot_id'] == boot and (boot != window['boot_id'] or
         connection['attached_monotonic_usec'] > terminal), 'Kernel attachment does not postdate the stopped window')

    after = bookend()
    need(all(before[key] == after[key] for key in ('address', 'boot_id', 'units', 'lease_changed_usec')) and
         same_scan_connection(before['census'], after['census']), 'Host state changed during reconnect verification')
    return dict(package_sha256=window['package_sha256'], child_sha256=window['child_sha256'],
                retained_phase=phase, lease_identity=window['lease_identity'], old_address=old, new_address=new,
                connection=connection, node_identity=list(after['census']['node_identity'][:3]),
                port_identity=list(after['census']['scan_port_identity']), restoration_authorized=False)
