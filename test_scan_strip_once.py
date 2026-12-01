"""End-to-end child receipts from modeled 1200 dpi transfers, without USB."""
from contextlib import ExitStack, nullcontext, redirect_stdout
from hashlib import sha256
from io import BytesIO, TextIOWrapper
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile
import unittest
from unittest.mock import Mock, call, patch

from driver_reimplementation import scanner_linux
from driver_reimplementation.scanner_capture_files import encoded
from driver_reimplementation.scanner_configure import header
from driver_reimplementation.scanner_settings import ScanJobSettings, ScanRect
from driver_reimplementation.scanner_transport_simulation import ManualClock
import test_scan_capture_gray1200_strip as gray
import test_scan_capture_rgb1200_strip as rgb
from test_scan_capture_verify import RecordedBackend
from test_scanner_capture import frame
from tools import scan_sane_1200 as service, scan_strip_once as child, scan_strip_verify as parent


IDENTITY = ('1' * 32, (2, 3, 4), (5, 6))
CHANGED = ScanJobSettings.from_wire(gray.TEMPLATE).with_words({0x04: 0}).to_wire()


class StripChild(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.umask, os.umask(0o077))
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.stage = Path(temporary.name).resolve()
        self.output = self.stage / 'output'
        self.template = self.stage / 'template.bin'
        self.template.write_bytes(gray.TEMPLATE)
        self.library = self.stage / 'libscan_usb_linux.so'
        self.library.touch()
        self.lease = Mock()
        self.backends = []
        self.clock = ManualClock()

    def invoke(self, admit, *, candidate=gray.STRIP, pin=None):
        args = ['--template', str(self.template), '--template-sha256', pin or sha256(gray.TEMPLATE).hexdigest(),
                '--library', str(self.library), '--library-sha256', '0' * 64, '--profile', candidate.capture,
                '--output', str(self.output), '--address', '4', '--device-lock', str(child.DEVICE_LOCK)]
        with TextIOWrapper(BytesIO()) as stdout, redirect_stdout(stdout):
            code = child.main(args, admit=admit)
            raw = stdout.buffer.getvalue()
        self.assertLessEqual(len(raw), child.MAX_ENVELOPE_BYTES)
        envelope = json.loads(raw)
        self.assertEqual(raw, encoded(envelope))
        self.assertEqual(envelope['schema'], child.SCHEMA)
        self.assertEqual(envelope['output'], str(self.output))
        self.assertEqual(envelope['profile'], candidate.capture)
        self.assertEqual(envelope['address'], 4)
        self.assertEqual(envelope['library_sha256'], '0' * 64)
        self.assertEqual(envelope['template_sha256'], pin or sha256(gray.TEMPLATE).hexdigest())
        self.assertEqual([row['sequence'] for row in envelope['events']], list(range(len(envelope['events']))))
        if pin is not None or code == 4:
            reason = 'receipt pins' if pin is not None else 'ownership remains unresolved'
            with self.assertRaisesRegex(ValueError, reason):
                self.verify_parent(raw, code, candidate)
        else:
            verified = self.verify_parent(raw, code, candidate)
            self.assertEqual(verified['classification'], envelope['classification'])
        return code, envelope

    def verify_parent(self, raw, code, candidate=gray.STRIP):
        capture = service.reviewed_plan(gray.TEMPLATE, ScanRect(*candidate.rect), candidate.mode,
                                       1200, candidate=candidate)
        configuration = dict(capture, profile=candidate.configuration)
        return parent.verify(self.output, raw, b'', code, configuration, capture, address=4,
                             library_sha256='0'*64, connection=IDENTITY,
                             expected_ids=(os.geteuid(), os.getegid()))

    def execute(self, *, fixture=gray, config_template=gray.TEMPLATE, capture_template=None,
                release=True, capture_data=b'', stopped=lambda: False):
        wanted = fixture.requested_settings()
        setup = header(0) + header(7) + (header(1) if release else b'')
        replies = iter((header(6, 100) + config_template, setup,
                        header(6, 100) + (capture_template or wanted), capture_data))

        def backend(*args, **kwargs):
            source = next(replies)
            if isinstance(source, bytes):
                model = RecordedBackend(self.clock, incoming=source)
            else:
                model = gray.FileBackedCapture(self.clock, source, profile=fixture.STRIP)
            self.backends.append(model)
            return model

        configure, run = service.configure, service.run
        with ExitStack() as scope:
            for owner, name, replacement in (
                (service, 'usb_lease', Mock(return_value=nullcontext(self.lease))),
                (service, 'connection', Mock(return_value=IDENTITY)),
                (service, 'capture_cancellation', Mock(return_value=nullcontext(stopped))),
                (service.resource, 'setrlimit', Mock()),
                (service.os, 'umask', Mock()),
                (scanner_linux, 'Library', Mock()),
                (scanner_linux, 'LinuxBackend', backend),
                (service, 'configure', lambda *a, **kw: configure(*a, clock=self.clock, **kw)),
                (service, 'run', lambda *a, **kw: run(*a, clock=self.clock, **kw)),
            ):
                scope.enter_context(patch.object(owner, name, replacement))
            return self.invoke(Mock(), candidate=fixture.STRIP)

    def check_phases(self, receipt, *events):
        self.assertEqual([row['event'] for row in receipt['events']], ['connection', *events])
        self.assertEqual(receipt['events'][0], dict(sequence=0, event='connection', boot_id=IDENTITY[0],
                         node_identity=list(IDENTITY[1]), port_identity=list(IDENTITY[2])))

    def closed(self, index):
        return len(self.backends) > index and any(event[0] == 'close' for event in self.backends[index].events)

    def sent_start(self):
        return len(self.backends) == 4 and any(event[:2] == ('write', header(2)) for event in self.backends[3].events)

    def test_unreviewed_template_stops_without_any_operation(self):
        with patch.object(service, '_execute_strip') as execute:
            code, receipt = self.invoke(Mock(), pin='3' * 64)
        execute.assert_not_called()
        self.assertEqual((code, receipt['classification'], receipt['events']), (3, 'no-operation', []))
        self.assertEqual(receipt['error']['type'], 'ValueError')
        self.assertFalse(self.output.exists())

    def test_pre_open_cancellation_does_not_create_an_archive_or_mark_a_lease(self):
        code, receipt = self.execute(stopped=lambda: True)
        self.assertEqual((code, receipt['classification']), (130, 'cancelled-before-open'))
        self.check_phases(receipt, 'cancelled-before-open')
        self.assertIsNone(receipt['qualification'])
        self.assertIsNone(receipt['capture'])
        self.assertFalse(self.output.exists())
        self.assertFalse(self.backends or self.lease.method_calls)

    def test_configuration_get_mismatch_has_a_closed_configuration_archive_only(self):
        code, receipt = self.execute(config_template=CHANGED)
        self.assertEqual((code, receipt['classification']), (2, 'configuration-settings-mismatch'))
        self.check_phases(receipt, 'qualification-intent', 'qualification-return', 'qualification-verified', 'lease-settled')
        saved = json.loads((self.output / 'qualification.json').read_bytes())
        self.assertEqual(receipt['qualification'], saved['result'])
        self.assertIsNone(receipt['capture'])
        self.assertEqual(len(self.backends), 1)
        self.assertEqual(self.lease.method_calls, [call.begin('scan-settings'), call.settle()])

    def test_parent_rejects_forged_wait_settlement_identity_and_saved_proof(self):
        code, receipt = self.execute(config_template=CHANGED)
        with self.assertRaisesRegex(ValueError, 'wait or event sequence'):
            self.verify_parent(encoded(receipt), 0)
        events = receipt['events']
        for modified in (events[:-1], [dict(events[0], port_identity=[9, 9]), *events[1:]]):
            with self.assertRaisesRegex(ValueError, 'wait or event sequence'):
                self.verify_parent(encoded(dict(receipt, events=modified)), code)
        saved_path = self.output / 'qualification.json'
        saved = json.loads(saved_path.read_bytes())
        saved['verification']['set_acknowledged'] = True
        saved_path.write_bytes(encoded(saved))
        with self.assertRaisesRegex(ValueError, 'receipt differs from verified evidence'):
            self.verify_parent(encoded(receipt), code)

    def test_parent_rejects_archive_directory_replaced_during_replay(self):
        code, receipt = self.execute(config_template=CHANGED)
        verify_configuration = parent.verify_configuration

        def move_archive(path, *args, **kwargs):
            path.rename(self.output / 'old-qualification')
            path.mkdir(mode=0o700)
            # The original evidence FD stays valid even after the pathname changes.
            return verify_configuration(path, *args, **kwargs)

        with patch.object(parent, 'verify_configuration', side_effect=move_archive):
            with self.assertRaisesRegex(ValueError, 'strip evidence directory changed'):
                self.verify_parent(encoded(receipt), code)

    def test_successful_configuration_then_cancel_has_no_acquisition_archive(self):
        code, receipt = self.execute(stopped=lambda: self.closed(1))
        self.assertEqual((code, receipt['classification']), (130, 'cancelled-before-start'))
        self.check_phases(receipt, 'qualification-intent', 'qualification-return', 'qualification-verified',
                          'cancelled-before-capture', 'lease-settled')
        self.assertTrue(receipt['qualification']['configuration_complete'])
        self.assertIsNone(receipt['capture'])
        self.assertEqual(len(self.backends), 2)
        self.assertEqual(self.lease.method_calls, [call.begin('scan-settings'), call.settle()])

    def test_cancel_after_second_get_references_both_closed_archives(self):
        code, receipt = self.execute(stopped=lambda: self.closed(2))
        self.assertEqual((code, receipt['classification']), (130, 'cancelled-before-start'))
        self.check_phases(receipt, 'qualification-intent', 'qualification-return', 'qualification-verified',
                          'capture-intent', 'capture-return', 'capture-verified', 'lease-settled')
        self.assertTrue(receipt['qualification']['configuration_complete'])
        self.assertEqual(receipt['capture']['result'], 'cancelled-after-settings')
        self.assertFalse(receipt['capture']['scan_may_have_started'])
        self.assertEqual(len(self.backends), 3)
        self.assertEqual(self.lease.method_calls, [call.begin('scan-settings'), call.begin('scan-query'), call.settle()])

    def test_mismatched_acquisition_get_references_both_closed_archives(self):
        code, receipt = self.execute(capture_template=CHANGED)
        self.assertEqual((code, receipt['classification']), (2, 'capture-settings-mismatch'))
        self.check_phases(receipt, 'qualification-intent', 'qualification-return', 'qualification-verified',
                          'capture-intent', 'capture-return', 'capture-verified', 'lease-settled')
        self.assertEqual(receipt['capture']['result'], 'settings-changed-before-lock')
        self.assertEqual(len(self.backends), 3)
        self.lease.settle.assert_called_once_with()

    def test_unconfirmed_configuration_release_reports_raw_evidence_and_retains_lease(self):
        code, receipt = self.execute(release=False)
        self.assertEqual((code, receipt['classification']), (4, 'unknown-ownership'))
        self.check_phases(receipt, 'qualification-intent', 'qualification-return')
        self.assertEqual(receipt['qualification']['guarded_segment_counts'], [1, 4])
        self.assertNotEqual(receipt['qualification']['protocol_ownership'], 'none')
        self.assertIsNone(receipt['capture'])
        self.assertTrue((self.output / 'qualification' / 'manifest.json').is_file())
        self.assertEqual(self.lease.method_calls, [call.begin('scan-settings')])

    def test_active_cancellation_with_confirmed_release_is_known(self):
        responses = b''.join(frame(op).to_wire() for op in (0, 7, 4, 2, 1))
        code, receipt = self.execute(capture_data=responses, stopped=self.sent_start)
        self.assertEqual((code, receipt['classification']), (130, 'known-cancelled'))
        self.check_phases(receipt, 'qualification-intent', 'qualification-return', 'qualification-verified',
                          'capture-intent', 'capture-lock-intent', 'capture-return', 'capture-verified', 'lease-settled')
        self.assertTrue(receipt['capture']['scan_may_have_started'])
        self.lease.settle.assert_called_once_with()

    def test_parent_rejects_resealed_false_pre_start_cancellation(self):
        responses = b''.join(frame(op).to_wire() for op in (0, 7, 4, 2, 1))
        code, receipt = self.execute(capture_data=responses, stopped=self.sent_start)
        archive = self.output / 'capture'
        result_path = archive / 'result.json'
        result = json.loads(result_path.read_bytes())
        result['scan_may_have_started'] = False
        altered = encoded(result)
        result_path.write_bytes(altered)
        manifest_path = archive / 'manifest.json'
        manifest = json.loads(manifest_path.read_bytes())
        manifest['files']['result.json'] = dict(bytes=len(altered), sha256=sha256(altered).hexdigest())
        manifest_path.write_bytes(encoded(manifest))
        receipt['capture'].update(scan_may_have_started=False, manifest_sha256=sha256(encoded(manifest)).hexdigest())
        receipt['classification'] = 'cancelled-before-start'
        sidecar_path = self.output / 'capture.json'
        sidecar = json.loads(sidecar_path.read_bytes())
        sidecar['result'] = receipt['capture']
        sidecar['verification']['manifest_sha256'] = receipt['capture']['manifest_sha256']
        sidecar_path.write_bytes(encoded(sidecar))
        with self.assertRaisesRegex(ValueError, 'START state differs from verified commands'):
            self.verify_parent(encoded(receipt), code)

    def test_interrupted_acquisition_retains_both_raw_results_and_lease(self):
        responses = b''.join(frame(op).to_wire() for op in (0, 7, 2))
        code, receipt = self.execute(capture_data=responses)
        self.assertEqual((code, receipt['classification']), (4, 'unknown-ownership'))
        self.check_phases(receipt, 'qualification-intent', 'qualification-return', 'qualification-verified',
                          'capture-intent', 'capture-lock-intent', 'capture-return')
        self.assertTrue(receipt['qualification']['configuration_complete'])
        self.assertTrue(receipt['capture']['scan_may_have_started'])
        self.assertNotEqual(receipt['capture']['protocol_ownership'], 'none')
        self.assertTrue((self.output / 'capture' / 'manifest.json').is_file())
        self.lease.settle.assert_not_called()

    def test_completed_gray_and_rgb_bind_both_verified_archives(self):
        for fixture, extension in ((gray, 'pgm'), (rgb, 'ppm')):
            with self.subTest(mode=fixture.STRIP.mode), TemporaryFile(dir=self.stage) as data:
                self.output = self.stage / extension
                self.backends.clear()
                self.lease.reset_mock()
                wanted = fixture.model_frames(data, fixture.requested_settings())
                code, receipt = self.execute(fixture=fixture, capture_data=data)
                self.assertEqual((code, receipt['classification']), (0, 'known-normal'))
                self.check_phases(receipt, 'qualification-intent', 'qualification-return', 'qualification-verified',
                                  'capture-intent', 'capture-lock-intent', 'capture-return', 'capture-verified', 'lease-settled')
                self.assertEqual(receipt['capture'][f'{extension}_sha256'], wanted)
                qualification = json.loads((self.output / 'qualification.json').read_bytes())
                capture = json.loads((self.output / 'capture.json').read_bytes())
                self.assertEqual(qualification['result'], receipt['qualification'])
                self.assertEqual(capture['result'], receipt['capture'])
                self.assertEqual(capture['qualification_manifest_sha256'], receipt['qualification']['manifest_sha256'])
                self.assertEqual(self.lease.method_calls, [call.begin('scan-settings'), call.begin('scan-query'),
                                                          call.begin('scan'), call.settle()])
