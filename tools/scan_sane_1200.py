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


REVIEWED_SET_SHA256 = '0f39c347283ea86c02564aac6139fc00e2178d07f35984a53bd45c3f841d961d'


def reviewed_plan(template, rect, mode, dpi):
    prepared = plan(template, rect, mode=mode, dpi=dpi, profile=profile.CAPTURE_1200)
    if prepared['settings_sha256'] != REVIEWED_SET_SHA256:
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
    prepared = reviewed_plan(template, rect, 'Gray8', 1200)
    config_plan = plan(template, rect, mode='Gray8', dpi=1200, profile=profile.CONFIGURE_1200)
    if config_plan['settings_sha256'] != prepared['settings_sha256']:
        raise ValueError('Configuration and acquisition must use the same 1200 dpi SET')
    if device_lock is None or not Path(device_lock).is_absolute():
        raise ValueError('1200 dpi service capture requires the shared device lease')
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.umask(0o077)
    expected_ids = (os.geteuid(), os.getegid())
    with capture_cancellation() as stopped, usb_lease(device_lock) as lease:
        admit(address)
        identity = connection(address)

        def require_connection():
            if connection(address) != identity:
                raise ValueError('1200 dpi service scanner connection changed')

        def authorize_start():
            require_connection()
            if stopped():
                raise ValueError('1200 dpi service scan cancelled before START')

        def begin_capture():
            require_connection()
            lease.begin('scan')

        if stopped():
            return {'result': 'cancelled-before-open'}
        from driver_reimplementation.scanner_linux import Library, LinuxBackend
        library = Library(library_path.resolve(strict=True), library_pin)

        def configuration_backend():
            return LinuxBackend(library, address, byte_budget=profile.CONFIGURE_1200_NATIVE_BYTES,
                                call_budget=profile.CONFIGURE_1200_NATIVE_CALLS)

        def capture_backend():
            return LinuxBackend(library, address, byte_budget=profile.CAPTURE_1200_NATIVE_BYTES,
                                call_budget=profile.CAPTURE_1200_NATIVE_CALLS)

        output.mkdir(mode=0o700)
        require_connection()
        lease.begin('scan-settings')
        configuration = output / 'qualification'
        # The no-START guard already owns this operation. Latch cancellation
        # while it reaches a known RELEASE, then omit the second transaction.
        qualification = configure(configuration, template, rect, configuration_backend,
                                  profile=profile.CONFIGURE_1200)
        proof = verify_configuration(configuration, qualification, config_plan, expected_ids=expected_ids)
        save_receipt(output / 'qualification.json', dict(result=qualification, verification=proof,
                     library_sha256=library_pin, connection=identity, address=address))
        require_connection()
        if not proof['set_acknowledged'] or stopped():
            lease.settle()
            return {'result': 'cancelled-before-open'} if stopped() else qualification

        admit(address)
        require_connection()
        lease.begin('scan-query')
        capture = output / 'capture'
        result = run(capture, template, rect, configuration_backend, mode='Gray8', dpi=1200,
                     profile=profile.CAPTURE_1200, stop=stopped, before_lock=begin_capture,
                     capture_backend_factory=capture_backend, authorize_start=authorize_start)
        checked = verify_scan(capture, result, prepared, expected_ids=expected_ids)
        save_receipt(output / 'capture.json', dict(result=result, verification=checked,
                     qualification_manifest_sha256=proof['manifest_sha256']))
        require_connection()
        lease.settle()
        return result
