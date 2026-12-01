"""Reconcile both phases of a sealed strip acquisition before restoring services."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import stat

from driver_reimplementation import scanner_capture_profile as profiles
from tools.scan_capture_package import encoded, need, read
from tools.scan_capture_verify import verify_evidence as verify_capture
from tools.scan_configure_verify import verify_evidence as verify_configuration


SCHEMA = 'm1136-strip-child-v1'
RECEIPT_LIMIT = 16 * 1024


def verify(output, stdout, stderr, wait, config_plan, capture_plan, *, address, library_sha256,
           connection, expected_ids):
    """Independently verify owned raw archives. A rejected envelope leaves recovery to the caller."""
    need(type(wait) is int and type(stdout) is bytes and 0 < len(stdout) <= 65536 and stderr == b'',
         'owned strip subprocess receipts')
    report = json.loads(stdout)
    need(type(report) is dict and encoded(report) == stdout, 'single canonical strip receipt')
    profile = capture_plan['profile']
    strip = profiles.ACQUISITIONS_1200.get(profile)
    need(strip is not None and strip.archive is not None and
         profiles.CONFIGURATIONS_1200.get(strip.configuration) is strip and
         config_plan == dict(capture_plan, profile=strip.configuration) and
         capture_plan['settings_sha256'] == strip.set_sha256, 'paired sealed strip plans')
    identity = [connection[0], list(connection[1]), list(connection[2])]
    output = Path(output)
    fixed = dict(schema=SCHEMA, profile=profile, address=address, library_sha256=library_sha256,
                 template_sha256=capture_plan['template_sha256'], output=str(output))
    need(set(report) == fixed.keys() | {'classification', 'events', 'qualification', 'capture', 'error'} and
         all(report[key] == value for key, value in fixed.items()) and type(report['address']) is int,
         'strip receipt pins')
    classification = report['classification']
    need(classification != 'unknown-ownership', 'strip ownership remains unresolved')
    matched_events, qualification, capture = report['events'], report['qualification'], report['capture']
    error = report['error']
    need(type(matched_events) is list and len(matched_events) <= 10 and
         all(type(event) is dict for event in matched_events), 'bounded strip event envelope')

    expected_events = []
    output_state = None

    def identity_of(meta):
        return (meta.st_dev, meta.st_ino, meta.st_mtime_ns, meta.st_ctime_ns)

    def note(event, **fields):
        expected_events.append(dict(sequence=len(expected_events), event=event, **fields))

    def connected():
        note('connection', boot_id=identity[0], node_identity=identity[1], port_identity=identity[2])

    def finish(known, exit_code, **verified):
        need(classification == known and wait == exit_code and matched_events == expected_events,
             'strip phase outcome, wait or event sequence differs')
        if output_state is not None:
            need(identity_of(os.lstat(output)) == output_state, 'strip output directory changed')
        return dict(classification=known, **verified)

    def open_private_output():
        fd = os.open(output, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            meta = os.fstat(fd)
            need((meta.st_uid, meta.st_gid, stat.S_IMODE(meta.st_mode)) == (*expected_ids, 0o700),
                 'private strip output directory')
            return fd
        except BaseException:
            os.close(fd)
            raise

    if qualification is None:
        need(capture is None, 'unexpected capture archive before USB intent')
        if matched_events and matched_events[0].get('event') == 'connection':
            connected()
        if classification == 'cancelled-before-open':
            need(expected_events and error is None and not os.path.lexists(output),
                 'pre-open cancellation requires checked admission and no archive')
            note('cancelled-before-open')
            return finish('cancelled-before-open', 130)
        need(type(error) is dict and set(error) == {'type', 'message'} and
             type(error['type']) is str and 0 < len(error['type']) <= 64 and
             type(error['message']) is str and len(error['message']) <= 256, 'early strip error receipt')
        if os.path.lexists(output):
            fd = open_private_output()
            try:
                output_state = identity_of(os.fstat(fd))
                need(not os.listdir(fd), 'unexpected evidence before USB intent')
            finally:
                os.close(fd)
        return finish('no-operation', 3)

    need(error is None and type(qualification) is dict and (capture is None or type(capture) is dict),
         'complete strip phase receipt')
    connected()
    note('qualification-intent')
    note('qualification-return')
    root = open_private_output()
    output_state = identity_of(os.fstat(root))
    try:
        @contextmanager
        def opened_phase(name):
            fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=root)
            try:
                before = identity_of(os.fstat(fd))
                yield fd
                after = os.stat(name, dir_fd=root, follow_symlinks=False)
                need(identity_of(after) == before, 'strip evidence directory changed')
            finally:
                os.close(fd)

        def require_saved(name, expected):
            raw = read(root, name, RECEIPT_LIMIT, 0o600, owner=expected_ids[0], group=expected_ids[1])
            need(encoded(expected) == raw, 'strip phase receipt differs from verified evidence')

        with opened_phase('qualification') as fd:
            proof = verify_configuration(output / 'qualification', qualification, config_plan,
                                         expected_ids=expected_ids, archive_fd=fd)
        note('qualification-verified', classification=proof['classification'])
        require_saved('qualification.json', dict(result=qualification, verification=proof,
                      library_sha256=library_sha256, connection=identity, address=address))

        phases = {'qualification', 'qualification.json'}
        if not proof['set_acknowledged']:
            need(capture is None and set(os.listdir(root)) == phases, 'capture followed a failed qualification')
            note('lease-settled')
            return finish('configuration-settings-mismatch', 2, qualification=proof)
        if capture is None:
            need(set(os.listdir(root)) == phases, 'unexpected archive after qualification')
            note('cancelled-before-capture')
            note('lease-settled')
            return finish('cancelled-before-start', 130, qualification=proof)

        note('capture-intent')
        with opened_phase('capture') as fd:
            checked = verify_capture(output / 'capture', capture, capture_plan,
                                     expected_ids=expected_ids, archive_fd=fd)
        if capture['result'] not in ('settings-changed-before-lock', 'cancelled-before-open', 'cancelled-after-settings'):
            note('capture-lock-intent')
        note('capture-return')
        capture_classification = checked['classification']
        note('capture-verified', classification=capture_classification)
        require_saved('capture.json', dict(result=capture, verification=checked,
                      qualification_manifest_sha256=proof['manifest_sha256']))
        need(set(os.listdir(root)) == phases | {'capture', 'capture.json'}, 'unexpected strip evidence')
        note('lease-settled')

        if capture_classification == 'known-scan-cancelled':
            known = 'known-cancelled' if capture.get('scan_may_have_started') is True else 'cancelled-before-start'
            return finish(known, 130, qualification=proof, capture=checked)
        known, exit_code = {
            'known-scan-normal': ('known-normal', 0),
            'known-scan-rejected': ('known-rejected', 2),
            'known-settings-changed-before-lock': ('capture-settings-mismatch', 2),
        }[capture_classification]
        return finish(known, exit_code, qualification=proof, capture=checked)
    finally:
        os.close(root)
