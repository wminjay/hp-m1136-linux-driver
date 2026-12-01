"""Replay the large 1200 dpi profiles under one service-side USB lease."""
from contextlib import ExitStack, contextmanager, nullcontext
from hashlib import file_digest
import json
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile
import unittest
from unittest.mock import Mock, call, patch

from driver_reimplementation import scanner_linux
from driver_reimplementation.scanner_configure import header
from driver_reimplementation.scanner_transport_simulation import ManualClock
import test_scan_capture_gray1200_strip as gray
import test_scan_capture_rgb1200_strip as rgb
from test_scan_capture_verify import RecordedBackend
from tools import scan_sane_1200 as service


class StripService(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.parent = Path(directory.name)
        self.output = self.parent / 'job'
        self.device_lock = self.parent / 'usb.lease'
        self.library = self.parent / 'scan.so'
        self.library.touch()
        self.active = False
        self.lease = Mock()
        self.owner = Mock()
        self.calls = []
        self.backends = []

    @contextmanager
    def holding_lease(self, lease_path):
        self.assertEqual(lease_path, self.device_lock)
        self.assertFalse(self.active)
        self.active = True
        try:
            yield self.lease
        finally:
            self.active = False

    def transfer(self, fixture, *, release_config=True, connection=None):
        candidate = fixture.STRIP
        setup = header(0) + header(7)
        if release_config:
            setup += header(1)
        clock = ManualClock()
        requested = fixture.requested_settings()
        initial = iter((header(6, 100) + fixture.TEMPLATE, setup, header(6, 100) + requested))
        native = Mock()

        def admit(address):
            self.assertTrue(self.active)
            self.owner(address)

        with TemporaryFile(dir=self.parent) as raw, ExitStack() as scope:
            expected = fixture.model_frames(raw, requested) if release_config else None

            def backend(library, address, **limits):
                self.assertTrue(self.active)
                self.assertIs(library, native)
                self.assertEqual(address, 4)
                self.calls.append(limits)
                if len(self.calls) == 4:
                    child = gray.FileBackedCapture(clock, raw, profile=candidate)
                else:
                    child = RecordedBackend(clock, incoming=next(initial))
                self.backends.append(child)
                return child

            configure, run = service.configure, service.run
            for owner, name, replacement in (
                (service, 'usb_lease', self.holding_lease),
                (service, 'connection', connection or (lambda _: ('boot', 'node', 'port'))),
                (service, 'capture_cancellation', lambda: nullcontext(lambda: False)),
                (service.resource, 'setrlimit', Mock()),
                (service.os, 'umask', Mock()),
                (scanner_linux, 'Library', Mock(return_value=native)),
                (scanner_linux, 'LinuxBackend', backend),
                (service, 'configure', lambda *a, **k: configure(*a, clock=clock, **k)),
                (service, 'run', lambda *a, **k: run(*a, clock=clock, **k)),
            ):
                scope.enter_context(patch.object(owner, name, replacement))
            result = service._execute_strip(candidate, self.output, fixture.TEMPLATE, fixture.RECT,
                                            4, self.library, '0' * 64, self.device_lock, admit=admit)
            if candidate.first_image_ms:
                native.first_image_reader.assert_called_once_with()
        return result, expected

    def writes(self, index):
        return [event[1] for event in self.backends[index].events if event[0] == 'write']

    def verify_full_job(self, fixture, extension):
        result, expected = self.transfer(fixture)
        self.assertEqual(result['result'], 'scan-complete-and-closed')
        self.assertEqual((result['width'], result['height']), (fixture.WIDTH, fixture.ROWS))
        with (self.output / 'capture' / f'image.{extension}').open('rb') as image:
            self.assertEqual(file_digest(image, 'sha256').hexdigest(), expected)
        configuration = json.loads((self.output / 'qualification.json').read_bytes())
        capture = json.loads((self.output / 'capture.json').read_bytes())
        proof = configuration['verification']
        self.assertTrue(proof['set_acknowledged'] and proof['protocol_released'])
        self.assertFalse(proof['start_sent'])
        self.assertEqual(capture['qualification_manifest_sha256'], proof['manifest_sha256'])
        self.assertEqual(capture['verification']['classification'], 'known-scan-normal')
        self.assertEqual(capture['verification'][f'{extension}_sha256'], expected)
        requested = fixture.requested_settings()
        self.assertEqual(self.writes(0), [header(6)])
        self.assertEqual(self.writes(1), [header(0), header(7, 100), requested, header(1)])
        self.assertEqual(self.writes(2), [header(6)])
        self.assertEqual(self.writes(3), [header(0), header(7, 100), requested, header(2), header(1)])
        self.assertEqual(self.owner.call_args_list, [call(4), call(4)])
        self.assertEqual(self.lease.method_calls,
                         [call.begin('scan-settings'), call.begin('scan-query'), call.begin('scan'), call.settle()])
        limits = self.calls[-1]
        self.assertEqual((limits['byte_budget'], limits['call_budget']),
                         (fixture.STRIP.native_bytes, fixture.STRIP.native_calls))
        self.assertEqual(limits.get('first_image_ms', 0), fixture.STRIP.first_image_ms)

    def test_gray_strip_uses_same_lease_set_qualification_and_raw_capture(self):
        self.verify_full_job(gray, 'pgm')

    def test_rgb_strip_uses_same_lease_set_qualification_and_raw_capture(self):
        self.verify_full_job(rgb, 'ppm')

    def test_normal_service_cannot_select_either_strip(self):
        with patch.object(service, 'usb_lease') as lease:
            for fixture in (gray, rgb):
                with self.subTest(profile=fixture.STRIP.capture), self.assertRaisesRegex(ValueError, 'Built-in reviewed'):
                    service._execute_reviewed(fixture.STRIP, self.output, fixture.TEMPLATE, fixture.RECT,
                                              4, self.library, '0' * 64, self.device_lock, admit=self.owner)
        lease.assert_not_called()
        self.owner.assert_not_called()

    def test_unconfirmed_strip_release_prevents_start_and_retains_lease(self):
        with self.assertRaises(ValueError):
            self.transfer(gray, release_config=False)
        self.assertEqual(len(self.backends), 2)
        self.assertNotIn(header(2), self.writes(1))
        self.assertEqual(self.lease.method_calls, [call.begin('scan-settings')])
        self.assertFalse((self.output / 'capture').exists())

    def test_changed_connection_after_configuration_cannot_start(self):
        stable = ('boot', 'node', 'port')
        connection = Mock(side_effect=(stable, stable, ('boot', 'other-node', 'other-port')))
        with self.assertRaisesRegex(ValueError, 'scanner connection changed'):
            self.transfer(rgb, connection=connection)
        self.assertEqual(len(self.backends), 2)
        self.assertNotIn(header(2), self.writes(1))
        self.assertEqual(self.lease.method_calls, [call.begin('scan-settings')])
        self.assertTrue((self.output / 'qualification.json').is_file())
        self.assertFalse((self.output / 'capture').exists())

    def test_disk_preflight_happens_before_the_lease_or_native_library(self):
        with patch.object(service.profile, 'require_capture_space', side_effect=OSError('No reserve')) as check, \
                patch.object(service, 'usb_lease') as lease, patch.object(scanner_linux, 'Library') as native:
            with self.assertRaisesRegex(OSError, 'No reserve'):
                service._execute_strip(gray.STRIP, self.output, gray.TEMPLATE, gray.RECT,
                                       4, self.library, '0' * 64, self.device_lock, admit=self.owner)
        check.assert_called_once_with(self.parent, archive=gray.STRIP.archive)
        lease.assert_not_called()
        native.assert_not_called()
        self.owner.assert_not_called()
        self.assertFalse(self.output.exists())
