# SPDX-License-Identifier: GPL-2.0-or-later
"""Supervise one sealed strip scan in a fixed root maintenance window."""
from contextlib import ExitStack, contextmanager
import fcntl
import hashlib
import os
from pathlib import Path
import stat
import struct
import sys
import time

from driver_reimplementation import scanner_capture_profile as profiles
from tools import print_first_page_issue as issue
from tools import print_first_page_live_status as live
from tools import print_first_page_window as window
from tools import scan_capture_package
from tools import scan_recover_reconnect
from tools import scan_strip_package as package
from tools import scan_strip_verify

EVIDENCE = Path('/var/lib/m1136-independent/strip-windows')
USB_PORT = '/sys/bus/usb/devices/1-1.3'
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
NEW_FILE = os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
UNIT_PROPERTIES = ('LoadState', 'UnitFileState', 'Triggers', 'TriggeredBy')
OK = dict(returncode=0, stdout_bytes=0, stderr_bytes=0)
RECEIPT_LIMIT = 65536
need = package.need


def root_directory(path, mode):
    fd = os.open(path, DIR_FLAGS)
    try:
        info = os.fstat(fd)
        need((info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (0, 0, mode),
             'Fixed private root evidence directory')
        return fd
    except BaseException:
        os.close(fd)
        raise


class LeasePin:
    """Hold an identity FD throughout the window, borrowing the actual lock at each bookend."""
    def __init__(self, stack, path):
        self.path = path
        self.name = path.name
        self.parent = os.open(path.parent, DIR_FLAGS)
        stack.callback(os.close, self.parent)
        meta = os.fstat(self.parent)
        need(meta.st_uid == 0 and not meta.st_mode & 0o022, 'Root-controlled shared lease parent')
        self.fd = os.open(self.name, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=self.parent)
        stack.callback(os.close, self.fd)
        self.identity = self.check()

    def check(self):
        meta = os.fstat(self.fd)
        current = os.stat(self.name, dir_fd=self.parent, follow_symlinks=False)
        parent = os.fstat(self.parent)
        named_parent = os.stat(self.path.parent, follow_symlinks=False)
        need(stat.S_ISREG(meta.st_mode) and meta.st_uid == 0 and meta.st_nlink == 1 and
             stat.S_IMODE(meta.st_mode) == 0o660 and
             (parent.st_dev, parent.st_ino) == (named_parent.st_dev, named_parent.st_ino) and
             (current.st_dev, current.st_ino) == (meta.st_dev, meta.st_ino),
             'Stable root-owned shared USB lease inode')
        return meta.st_dev, meta.st_ino

    @contextmanager
    def clear(self):
        fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            need(self.check() == self.identity and os.fstat(self.fd).st_size == 0,
                 'Previous M1136 USB operation needs reconciliation')
            yield
            need(self.check() == self.identity and os.fstat(self.fd).st_size == 0,
                 'USB lease changed during maintenance check')
        finally:
            fcntl.flock(self.fd, fcntl.LOCK_UN)

    def pending(self):
        need(self.check() == self.identity, 'Shared USB lease inode changed')
        return {
            b'': 'empty', b'scan-settings\n': 'scan-settings', b'scan-query\n': 'scan-query', b'scan\n': 'scan',
        }.get(os.pread(self.fd, 32, 0), 'other')


class Journal:
    def __init__(self, root, stack):
        self.root = root
        self.stack = stack
        self.fd = self.create('events.jsonl')
        self.sequence = 0
        self.usable = True

    def create(self, name):
        fd = os.open(name, NEW_FILE, 0o600, dir_fd=self.root)
        self.stack.callback(os.close, fd)
        os.fsync(self.root)
        return fd

    def log(self, event, **details):
        need(self.usable and self.sequence < 64, 'Writable bounded strip event journal')
        self.usable = False
        raw = package.encoded(dict(sequence=self.sequence, event=event, **details))
        need(len(raw) <= 32768 and os.write(self.fd, raw) == len(raw), 'Complete strip event write')
        os.fsync(self.fd)
        self.sequence += 1
        self.usable = True


class Services:
    def __init__(self, original, log):
        self.original = original
        self.log = log
        self.stopped = set()
        self.restoring = set()
        self.pause_attempted = False

    def states(self, *, restoring=False):
        rows = window.snapshot()
        for name, row in rows.items():
            before = self.original[name]
            need(all(row[key] == before[key] for key in UNIT_PROPERTIES), 'Service configuration changed')
            if row['ActiveState'] == 'active':
                still_original = (name not in self.stopped and before['ActiveState'] == 'active' and
                                  row['InvocationID'] == before['InvocationID'])
                need(still_original or restoring and name in self.restoring, 'Unexpected service invocation')
            else:
                need(row['ActiveState'] == 'inactive', 'Unsettled service transition')
                if not restoring:
                    self.stopped.add(name)
        return rows

    def pause(self):
        for name in window.UNITS:
            if self.states()[name]['ActiveState'] == 'inactive':
                continue
            self.log('stop-intent', unit=name)
            self.pause_attempted = True
            reply = window.control('stop', name)
            self.log('stop-return', unit=name, **reply)
            need(reply == OK and self.states()[name]['ActiveState'] == 'inactive', 'Service stop failed')
        self.paused()

    def paused(self):
        need(all(row['ActiveState'] == 'inactive' for row in self.states().values()), 'All services must remain paused')

    def restore(self):
        for name in window.START_ORDER:
            if self.original[name]['ActiveState'] != 'active' or self.states(restoring=True)[name]['ActiveState'] == 'active':
                continue
            self.log('start-intent', unit=name)
            self.restoring.add(name)
            if name == 'cups.service' and self.original['cups.socket']['ActiveState'] == 'active':
                self.restoring.add('cups.socket')
            reply = window.control('start', name)
            self.log('start-return', unit=name, **reply)
            need(reply == OK and self.states(restoring=True)[name]['ActiveState'] == 'active', 'Service restore failed')
        final = self.states(restoring=True)
        need(all(final[name]['ActiveState'] == old['ActiveState'] for name, old in self.original.items()),
             'Original service active set was not restored')
        return final


def identity(boot, census):
    return (boot, tuple(census['node_identity'][:3]), tuple(census['scan_port_identity']))


def identity_fields(boot, census):
    return dict(boot_id=boot, node_identity=census['node_identity'], port_identity=census['scan_port_identity'],
                interface_identity=census['scan_interface_identity'])


def exit_status(result):
    if result['result'] != 'strip-window-finished' or result['services_restored'] is not True:
        return 2
    classification = result['verification']['classification']
    if classification == 'known-normal' and result['child_wait'] == 0:
        return 0
    if classification in ('known-cancelled', 'cancelled-before-start', 'cancelled-before-open') and result['child_wait'] == 130:
        return 130
    return 2


def independent_idle():
    states = scan_recover_reconnect.independent_states()
    need(set(states) == set(scan_recover_reconnect.INDEPENDENT_UNITS) and
         all(row['ActiveState'] == 'inactive' and not row['Job'] for row in states.values()),
         'Independent printer and scanner services must remain inactive')
    return states


def consume_package(directory, package_pin, previous):
    from tools import scan_strip_registry

    if previous is None:
        return scan_strip_registry.consume(package_pin, Path(directory).name)
    prior_directory, prior_pin = previous
    # All aliases of the same original preparation share one reservation.
    lineage = scan_strip_registry.consume(prior_pin, Path(prior_directory).name)
    record = scan_strip_registry.consume(package_pin, Path(directory).name)
    return dict(record, previous=lineage)


def _maintain(plan, pin, output, source_kind, lease, journal, consume, spawn, *, prepared_connection=None):
    log = journal.log
    address = plan['address']
    scope = {'device': {'address': address}}
    boot = scan_capture_package.kernel_boot_id()
    original = window.snapshot()
    services = Services(original, log)
    standby = None
    before = None
    spawn_attempted = False
    log_result = dict(result='strip-window-not-completed', services_restored=False, child_spawned=False,
                      source_kind_declared=source_kind)
    try:
        # The live idle survey requires the original service listeners, while the
        # root holder census requires them stopped. Compare stable USB identity
        # on either side using the existing ordinary scanner identity check.
        from tools.scan_sane_1200 import connection
        before = connection(address)
        if prepared_connection is not None:
            need(package.encoded(before) == package.encoded(prepared_connection),
                 'Prepared USB connection changed before maintenance')
        port, interfaces = issue.scan_interface_identity(USB_PORT)
        need(before[0] == boot and before[2] == port, 'Original scanner connection differs')
        independent = independent_idle()
        with lease.clear():
            status = live.survey(scanner_inactive=original['airsaned.service']['ActiveState'] == 'inactive')
            need(window.snapshot() == original and independent_idle() == independent and connection(address) == before and
                 status['queue_coverage'] == 'pinned-cups-2.4.2-valid-active-job-list', 'Live idle window bookends')
            consumed = consume()
        log('window-begin', boot_id=boot, node_identity=before[1], port_identity=port, interface_identity=interfaces,
            address=address, units=original, package_sha256=pin, source_kind_declared=source_kind, output=str(output),
            consumption=consumed, lease_identity=list(lease.identity))
        services.pause()
        with lease.clear():
            standby = issue.device_holders(scope, scanner=True)
            need(identity(boot, standby) == before and standby['scan_interface_identity'] == interfaces and
                 scan_capture_package.kernel_boot_id() == boot,
                 'Pre-spawn scanner connection differs')
            services.paused()
            need(independent_idle() == independent, 'Independent service changed before scan launch')
            log('paused-census', **identity_fields(boot, standby))
        out, err = journal.create('child.stdout'), journal.create('child.stderr')
        log('child-spawn-intent', boot_id=boot, address=address, monotonic_usec=time.monotonic_ns() // 1000)
        spawn_attempted = True
        child = spawn(before, out, err)
        log_result['child_spawned'] = True
        code = window.wait_owned(child)
        os.fsync(out)
        os.fsync(err)
        stdout = os.pread(out, RECEIPT_LIMIT + 1, 0)
        stderr = os.pread(err, RECEIPT_LIMIT + 1, 0)
        log('child-wait-return', returncode=code, stdout_bytes=len(stdout), stderr_bytes=len(stderr),
            monotonic_usec=time.monotonic_ns() // 1000)
        log_result.update(child_wait=code, child_stdout_sha256=hashlib.sha256(stdout).hexdigest())
        checked = scan_strip_verify.verify(output, stdout, stderr, code, plan['qualification'], plan['capture'],
                                           address=address, library_sha256=plan['library_sha256'],
                                           connection=before, expected_ids=package.PACKAGE_IDS)
        log('known-child-cleanup', **checked)
        with lease.clear():
            cleanup = issue.device_holders(scope, scanner=True)
            need(scan_capture_package.kernel_boot_id() == boot and issue.same_scan_connection(standby, cleanup),
                 'Scanner connection changed during maintenance')
            services.paused()
            need(independent_idle() == independent, 'Independent service changed during scan')
            log('cleanup-census', **identity_fields(boot, cleanup))
        final = services.restore()
        log('window-finished', verification=checked, units=final)
        log_result.update(result='strip-window-finished', services_restored=True, verification=checked,
                          output=str(output), units=final)
    except BaseException as exc:
        log_result.update(error=type(exc).__name__, reason=str(exc)[:256])
        if services.pause_attempted and not spawn_attempted and journal.usable:
            try:
                with lease.clear():
                    services.states()
                    need(independent_idle() == independent, 'Independent service changed before rollback')
                    need(connection(address) == before and issue.scan_interface_identity(USB_PORT) == (port, interfaces),
                         'Same scanner connection required for pre-spawn rollback')
                    log('pre-spawn-cleanup', boot_id=boot, node_identity=before[1], port_identity=port,
                        interface_identity=interfaces)
                final = services.restore()
                log('pre-spawn-services-restored', units=final)
                log_result.update(services_restored=True, units=final)
            except (OSError, ValueError, RuntimeError) as rollback_error:
                log_result['restore_error'] = str(rollback_error)[:256]
        try:
            pending = lease.pending()
        except (OSError, ValueError):
            pending = 'unknown'
        log('window-stopped', error=log_result['error'], reason=log_result['reason'], spawn_attempted=spawn_attempted,
            child_spawned=log_result['child_spawned'], pending_lease=pending, lease_identity=list(lease.identity),
            monotonic_usec=time.monotonic_ns() // 1000)
    return log_result


def require_root_runtime():
    machine = os.uname()
    need((machine.nodename, machine.machine, os.getuid(), os.geteuid(), os.getgid(), os.getegid(), struct.calcsize('P')) ==
         ('printpi', 'armv6l', 0, 0, 0, 0, 4), 'Fixed root Pi process')
    need(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and os.getcwd() == '/',
         'Isolated root process')


def review(directory, package_pin, *, provision_state=False):
    """Validate the ordinary package without changing services or taking the USB lease."""
    from tools import scan_strip_provision

    require_root_runtime()
    reviewed = package.verify(directory, package_pin)
    state = scan_strip_provision.provision() if provision_state else scan_strip_provision.check()
    return dict(result='strip-package-verified', package_sha256=package_pin, plan=reviewed['plan'], root_state=state)


def run(directory, package_pin, source_kind, *, prepared_connection=None, previous=None):
    """Run only from the trusted root process on the Pi."""
    from tools import scan_strip_launcher, scan_strip_provision

    require_root_runtime()
    need(source_kind in ('non-sensitive', 'empty'), 'Current non-sensitive source information required')
    reviewed, files = package.read_verified(directory, package_pin)
    need(scan_strip_provision.check()['ready'], 'Strip root state must be provisioned first')
    plan = reviewed['plan']
    need((prepared_connection is None) == (previous is None), 'Readdressed connection and prior package must agree')
    if previous is not None:
        old_directory, old_pin = previous
        old, old_files = package.read_verified(old_directory, old_pin)
        need(old_pin != package_pin and old['plan']['address'] != plan['address'] and old_files == files and
             dict(old['plan'], address=plan['address'], output_name=plan['output_name']) == plan,
             'Readdressed package must retain the exact earlier bytes and plans')
    strip = package.validate_plan(plan)
    output = package.PACKAGE_PARENT / plan['output_name']
    need(not os.path.lexists(output), 'New strip output path required')
    profiles.require_capture_space(output.parent, archive=strip.archive)
    with ExitStack() as stack:
        anchor = root_directory(EVIDENCE, 0o700)
        stack.callback(os.close, anchor)
        fcntl.flock(anchor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        lease = LeasePin(stack, Path(package.DEVICE_LOCK))
        with lease.clear():
            pass
        os.mkdir(package_pin, 0o700, dir_fd=anchor)
        os.fsync(anchor)
        root = os.open(package_pin, DIR_FLAGS, dir_fd=anchor)
        stack.callback(os.close, root)
        journal = Journal(root, stack)
        args = package.child_arguments(directory, plan)
        with scan_strip_launcher.stage(files, args) as launch:
            return _maintain(plan, package_pin, output, source_kind, lease, journal,
                             lambda: consume_package(directory, package_pin, previous), launch,
                             prepared_connection=prepared_connection)
