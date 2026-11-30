"""The installed service worker qualifies each 1200 roi job under one modeled USB lease."""
from contextlib import ExitStack, contextmanager, nullcontext
from io import BytesIO
import json
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

from driver_reimplementation import scanner_capture_profile as profile, scanner_linux
from driver_reimplementation.scanner_capture import flatbed_settings
from driver_reimplementation.scanner_configure import header
from driver_reimplementation.scanner_settings import ScanJobSettings
from driver_reimplementation.scanner_transport_simulation import ManualClock
from driver_reimplementation.scanner_wire import ImageDataHeader
from test_scan_capture_verify import RecordedBackend
from test_scanner_capture import frame, stream
from test_scanner_configure import OBSERVED, ROI_1200
from tools import scan_capture_once, scan_sane_1200 as candidate, scan_sane_worker as worker


class Service1200Test(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.state = Path(temporary.name)
        self.lock = self.state / 'usb.lease'
        self.out = self.state / 'capture-test'
        self.clock = ManualClock()
        self.lease = Mock()
        self.library = Mock()
        self.active = False
        self.backends = []
        self.arguments = []
        self.service_admission = Mock()
        self.legacy_idle = Mock()
        self.account_check = Mock(side_effect=lambda _:self.assertTrue(self.active))
        self.device_check = Mock()
        self.addCleanup(os.umask, os.umask(0o077))
        self.pixels = (bytes(range(250)) * 4 + bytes(range(200))) * 1200
        self.requested = flatbed_settings(ScanJobSettings.from_wire(OBSERVED), ROI_1200, 'Gray8',
                                          dpi=1200, profile=profile.CAPTURE_1200).to_wire()
        self.args = ['Gray8', '1200', *map(str, profile.CONFIGURE_1200_RECT), '--profile', profile.SERVICE_1200,
                     '--library', str(self.state / 'library.so'), '--library-sha256', '0'*64,
                     '--device-lock', str(self.lock)]
        (self.state / 'library.so').touch()

    def writes(self, index):
        return [event[1] for event in self.backends[index].events if event[0] == 'write']

    def run_worker(self, *, maintenance=False, identity=None, stopped=lambda:False, config_release=True, fresh=None,
                   replacements=()):
        @contextmanager
        def lease(path):
            self.assertFalse(self.active)
            self.assertEqual(path, self.lock)
            self.active = True
            try:
                yield self.lease
            finally:
                self.active = False

        configuration = header(0) + header(7)
        if config_release:
            configuration += header(1)
        fresh = self.requested if fresh is None else fresh
        events = stream(())
        events[3] = frame(9, self.requested)
        raw = (self.pixels[:1200] + bytes(16)) * 1200
        image = ImageDataHeader((6, 99, 77, 1, 1200, 1216)).to_wire()
        events[6:6] = [frame(5, image + raw[i:i+65009]) for i in range(0,len(raw),65009)]
        if identity is not None:
            # An identity loss test runs only through the pre-START RELEASE.
            events = [frame(0), frame(7), frame(1)]
        payloads = iter((header(6,100) + OBSERVED, configuration, header(6,100) + fresh,
                         b''.join(event.to_wire() for event in events)))

        def backend(library, address, **budgets):
            self.assertTrue(self.active)
            self.assertIs(library, self.library)
            self.assertEqual(address, 4)
            self.arguments.append(budgets)
            native = RecordedBackend(self.clock, incoming=next(payloads))
            self.backends.append(native)
            return native

        opaque = BytesIO()
        with ExitStack() as scope:
            for owner, name, value in (
                (candidate, 'usb_lease', lease),
                (candidate, 'capture_cancellation', lambda:nullcontext(stopped)),
                (candidate, 'connection', identity or (lambda _:'stable')),
                (candidate.resource, 'setrlimit', Mock()),
                (scanner_linux, 'Library', lambda *_:self.library),
                (scanner_linux, 'LinuxBackend', backend),
                (worker, 'SERVICE_STATE', self.state / 'unused-service' if maintenance else self.state),
                (worker, 'STATE', self.state if maintenance else self.state / 'unused'),
                (worker, 'MAINTENANCE_UID', os.geteuid() if maintenance else -1),
                (worker, 'require_scan_service', Mock()),
                (worker, 'admit_service', self.service_admission),
                (scan_capture_once, 'require_pi_account', self.account_check),
                (scan_capture_once, 'require_legacy_idle', self.legacy_idle),
                (scan_capture_once, 'require_scanner_identity', self.device_check),
                (worker, 'read_template', lambda *_:OBSERVED),
                (worker, 'configured_pin', lambda _:'0'*64),
                (worker, 'device_address', lambda:4),
                (worker, 'token_hex', lambda _:'test'),
                (worker.sys, 'stdout', SimpleNamespace(buffer=opaque)),
                *replacements,
            ):
                scope.enter_context(patch.object(owner, name, value))
            code = worker.main(self.args)
        return code, opaque.getvalue()

    def test_full_service_flow_and_raw_wire_receipts(self):
        status, data = self.run_worker()
        self.assertEqual(status, 0)
        self.assertEqual(data, struct.pack('>4sIII', b'M113', 1200, 1200, 1) + self.pixels)
        self.assertEqual(self.writes(0), [header(6)])
        self.assertEqual(self.writes(1), [header(0), header(7,100), self.requested, header(1)])
        self.assertEqual(self.writes(2), [header(6)])
        self.assertEqual(self.writes(3), [header(0), header(7,100), self.requested, header(2), header(1)])
        self.assertEqual(self.arguments, [dict(byte_budget=128*1024, call_budget=256)]*3 +
                         [dict(byte_budget=8*1024*1024, call_budget=2048)])
        self.assertEqual(self.lease.method_calls,
                         [call.begin('scan-settings'), call.begin('scan-query'), call.begin('scan'), call.settle()])
        proof = json.loads((self.out / 'qualification.json').read_bytes())
        result = json.loads((self.out / 'capture.json').read_bytes())
        self.assertFalse(proof['verification']['start_sent'])
        self.assertTrue(proof['verification']['protocol_released'])
        self.assertEqual(proof['verification']['manifest_sha256'], result['qualification_manifest_sha256'])
        self.assertEqual(result['verification']['classification'], 'known-scan-normal')

    def check_maintenance_scan(self):
        status, data = self.run_worker(maintenance=True)
        self.assertEqual(status, 0)
        self.assertEqual(data, struct.pack('>4sIII', b'M113', 1200, 1200, 1) + self.pixels)
        self.assertEqual(self.account_check.call_args_list, [call(1000), call(1000)])
        self.assertEqual(self.legacy_idle.call_count, 2)
        self.assertEqual(self.device_check.call_args_list, [call(4), call(4)])
        self.service_admission.assert_not_called()
        self.assertEqual(self.writes(1), [header(0), header(7,100), self.requested, header(1)])
        self.assertEqual(self.writes(3), [header(0), header(7,100), self.requested, header(2), header(1)])
        self.lease.settle.assert_called_once_with()
        return data

    def test_maintenance_scan_checks_paused_admission_inside_the_lease(self):
        self.check_maintenance_scan()

    def test_maintenance_busy_prevents_any_native_call(self):
        self.legacy_idle.side_effect = worker.ScanWindowBusy('Legacy service still active')
        self.assertEqual(self.run_worker(maintenance=True), (worker.BUSY, b''))
        self.account_check.assert_called_once_with(1000)
        self.assertFalse(self.backends)
        self.assertFalse(self.out.exists())
        self.assertEqual(self.lease.method_calls, [])

    def test_maintenance_rechecks_paused_services_before_the_fresh_get(self):
        self.legacy_idle.side_effect = [None, worker.ScanWindowBusy('Legacy service resumed')]
        self.assertEqual(self.run_worker(maintenance=True), (worker.BUSY, b''))
        self.assertEqual(len(self.backends), 2)
        self.assertEqual(self.writes(1)[-1], header(1))
        self.assertTrue((self.out / 'qualification.json').is_file())
        self.assertFalse((self.out / 'capture').exists())
        self.lease.settle.assert_not_called()

    def test_maintenance_rejects_nonprivate_state(self):
        self.state.chmod(0o750)
        self.assertEqual(self.run_worker(maintenance=True), (worker.ACCESS, b''))
        self.account_check.assert_not_called()
        self.assertFalse(self.backends)
        self.assertFalse(self.out.exists())

    def test_maintenance_requires_the_admitted_host_and_account(self):
        self.account_check.side_effect = PermissionError('Wrong host or account')
        self.assertEqual(self.run_worker(maintenance=True), (worker.ACCESS, b''))
        self.account_check.assert_called_once_with(1000)
        self.legacy_idle.assert_not_called()
        self.assertFalse(self.backends)
        self.assertFalse(self.out.exists())

    def test_missing_release_cannot_proceed_or_settle(self):
        self.assertEqual(self.run_worker(config_release=False), (worker.IO_ERROR, b''))
        self.assertEqual(len(self.backends), 2)
        self.assertFalse((self.out / 'capture').exists())
        self.lease.settle.assert_not_called()

    def test_configuration_must_match_its_raw_evidence(self):
        configure = candidate.configure
        def corrupt(output, *args, **kwargs):
            result = configure(output, *args, **kwargs)
            (output / 'query-reply.bin').write_bytes(b'invalid')
            return result
        self.assertEqual(self.run_worker(replacements=((candidate, 'configure', corrupt),)), (worker.IO_ERROR, b''))
        self.assertEqual(len(self.backends), 2)
        self.assertFalse((self.out / 'capture').exists())
        self.lease.settle.assert_not_called()

    def test_cancellation_latched_during_configuration_releases_without_fresh_get(self):
        def stopped():
            return len(self.backends) > 1
        self.assertEqual(self.run_worker(stopped=stopped), (worker.CANCEL, b''))
        self.assertEqual(len(self.backends), 2)
        self.assertEqual(self.writes(1)[-1], header(1))
        self.lease.settle.assert_called_once_with()
        self.assertFalse((self.out / 'capture').exists())

    def test_connection_lost_after_fresh_set_blocks_start(self):
        def identity(_):
            return 'reconnected' if len(self.backends) == 4 and self.requested in self.writes(3) else 'stable'
        self.assertEqual(self.run_worker(identity=identity), (worker.IO_ERROR, b''))
        self.assertEqual(self.writes(3), [header(0), header(7,100), self.requested, header(1)])
        self.lease.settle.assert_not_called()
        self.assertFalse((self.out / 'capture' / 'image.pgm').exists())

    def test_fresh_get_with_changed_preserved_byte_cannot_reach_second_lock(self):
        changed = ScanJobSettings.from_wire(self.requested).with_words({0x20:1}).to_wire()
        self.assertEqual(self.run_worker(fresh=changed), (worker.IO_ERROR, b''))
        self.assertEqual(len(self.backends), 3)
        self.lease.settle.assert_called_once_with()

    def test_profile_cannot_use_unreviewed_set(self):
        def unreviewed(*_):
            return ScanJobSettings.from_wire(OBSERVED).with_words({0x20:1}).to_wire()
        for maintenance in (False, True):
            with self.subTest(maintenance=maintenance):
                status = self.run_worker(maintenance=maintenance, replacements=((worker, 'read_template', unreviewed),))
                self.assertEqual(status, (worker.INVALID, b''))
                self.assertFalse(self.backends)
                self.assertFalse(self.out.exists())


if __name__ == '__main__':
    unittest.main()
