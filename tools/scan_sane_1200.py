# SPDX-License-Identifier: GPL-2.0-or-later
"""Own both exact 1200 dpi USB transactions under the service's single lease."""
import os
from pathlib import Path
import resource
import stat

from driver_reimplementation import scanner_capture_profile as profile
from driver_reimplementation.scanner_capture_files import encoded
from driver_reimplementation.scanner_capture_run import plan, run
from driver_reimplementation.scanner_configure import run as configure
from driver_reimplementation.usb_lease import usb_lease
from tools import scan_capture_package as package
from tools.scan_capture_once import capture_cancellation, require_scanner_identity
from tools.scan_capture_verify import verify_evidence as verify_scan
from tools.scan_configure_verify import verify_evidence as verify_configuration


def reviewed_plan(template, rect, mode, dpi, *, candidate=profile.GRAY_1200):
    prepared = plan(template, rect, mode=mode, dpi=dpi, profile=candidate.capture)
    if prepared['settings_sha256'] != candidate.set_sha256:
        raise ValueError('Installed template does not produce the reviewed 1200 dpi SET')
    return prepared


def connection(address):
    require_scanner_identity(address)
    info = os.stat('/sys/bus/usb/devices/1-1.3')
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0:
        raise ValueError('Fixed scanner port identity changed')
    # Successful usbfs calls can change ctime, so bind to stable identity.
    return (package.kernel_boot_id(), package.usb_node_identity(address)[:3], (info.st_dev, info.st_ino))


def save_receipt(output, result):
    with output.open('xb') as receipt:
        receipt.write(encoded(result))
        receipt.flush()
        os.fsync(receipt.fileno())
    fd = os.open(output.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def execute(output, template, rect, address, library_path, library_pin, device_lock, *, admit):
    return _execute_reviewed(profile.GRAY_1200, output, template, rect, address, library_path,
                             library_pin, device_lock, admit=admit)


def _execute_reviewed(candidate, output, template, rect, address, library_path, library_pin, device_lock, *, admit):
    if profile.CAPTURES_1200.get(candidate.capture) is not candidate:
        raise ValueError('Built-in reviewed 1200 dpi profile required')
    return _execute_two_stage(candidate, output, template, rect, address, library_path,
                              library_pin, device_lock, admit=admit)


def _execute_strip(candidate, output, template, rect, address, library_path, library_pin, device_lock, *,
                   admit, record_phase=None):
    if (candidate.archive is None or profile.ACQUISITIONS_1200.get(candidate.capture) is not candidate or
            profile.STRIP_CONFIGURATIONS_1200.get(candidate.configuration) is not candidate):
        raise ValueError('Built-in reviewed 1200 dpi strip profile required')
    return _execute_two_stage(candidate, output, template, rect, address, library_path,
                              library_pin, device_lock, admit=admit, record_phase=record_phase)


def _execute_two_stage(candidate, output, template, rect, address, library_path, library_pin, device_lock, *,
                       admit, record_phase=None):
    def note(event, **facts):
        if record_phase is not None:
            record_phase(event, **facts)

    prepared = reviewed_plan(template, rect, candidate.mode, 1200, candidate=candidate)
    config_plan = plan(template, rect, mode=candidate.mode, dpi=1200, profile=candidate.configuration)
    if config_plan['settings_sha256'] != prepared['settings_sha256']:
        raise ValueError('Configuration and acquisition must use the same 1200 dpi SET')
    if device_lock is None or not Path(device_lock).is_absolute():
        raise ValueError('1200 dpi service capture requires the shared device lease')
    if candidate.archive is not None:
        profile.require_capture_space(Path(output).parent, archive=candidate.archive)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.umask(0o077)
    expected_ids = (os.geteuid(), os.getegid())
    with capture_cancellation() as stopped, usb_lease(device_lock) as lease:
        admit(address)
        identity = connection(address)
        note('connection', boot_id=identity[0], node_identity=identity[1], port_identity=identity[2])

        def require_connection():
            if connection(address) != identity:
                raise ValueError('1200 dpi service scanner connection changed')

        def authorize_start():
            require_connection()
            if stopped():
                raise ValueError('1200 dpi service scan cancelled before START')

        def begin_capture():
            require_connection()
            note('capture-lock-intent')
            lease.begin('scan')

        def settle():
            lease.settle()
            note('lease-settled')

        if stopped():
            note('cancelled-before-open')
            return {'result': 'cancelled-before-open'}
        from driver_reimplementation.scanner_linux import Library, LinuxBackend
        library = Library(library_path.resolve(strict=True), library_pin)
        if candidate.first_image_ms:
            library.first_image_reader()

        def configuration_backend():
            return LinuxBackend(library, address, byte_budget=profile.CONFIGURE_1200_NATIVE_BYTES,
                                call_budget=profile.CONFIGURE_1200_NATIVE_CALLS)

        def capture_backend():
            timing=dict(first_image_ms=candidate.first_image_ms) if candidate.first_image_ms else {}
            return LinuxBackend(library, address, byte_budget=candidate.native_bytes,
                                call_budget=candidate.native_calls, **timing)

        output.mkdir(mode=0o700)
        require_connection()
        note('qualification-intent')
        lease.begin('scan-settings')
        configuration = output / 'qualification'
        # The no-START guard already owns this operation. Latch cancellation
        # while it reaches a known RELEASE, then omit the second transaction.
        qualification = configure(configuration, template, rect, configuration_backend,
                                  profile=candidate.configuration)
        note('qualification-return', result=qualification)
        proof = verify_configuration(configuration, qualification, config_plan, expected_ids=expected_ids)
        note('qualification-verified', classification=proof['classification'])
        save_receipt(output / 'qualification.json', dict(result=qualification, verification=proof,
                     library_sha256=library_pin, connection=identity, address=address))
        require_connection()
        cancelled = stopped()
        if not proof['set_acknowledged'] or cancelled:
            if proof['set_acknowledged'] and cancelled:
                note('cancelled-before-capture')
            settle()
            return {'result': 'cancelled-before-open'} if cancelled else qualification

        admit(address)
        require_connection()
        note('capture-intent')
        lease.begin('scan-query')
        capture = output / 'capture'
        result = run(capture, template, rect, configuration_backend, mode=candidate.mode, dpi=1200,
                     profile=candidate.capture, stop=stopped, before_lock=begin_capture,
                     capture_backend_factory=capture_backend, authorize_start=authorize_start)
        note('capture-return', result=result)
        checked = verify_scan(capture, result, prepared, expected_ids=expected_ids)
        note('capture-verified', classification=checked['classification'])
        save_receipt(output / 'capture.json', dict(result=result, verification=checked,
                     qualification_manifest_sha256=proof['manifest_sha256']))
        require_connection()
        settle()
        return result
