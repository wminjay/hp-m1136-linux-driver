"""Exercise the opt-in RGB sealed configuration entry and its separate receipt."""
import contextlib
import hashlib
import io
import json
import struct
import unittest
from unittest import mock

from driver_reimplementation import scanner_capture_profile as profiles
from driver_reimplementation.scanner_configure import header, plan
from driver_reimplementation.scanner_settings import ScanJobSettings
from driver_reimplementation.scanner_wire import Frame
from tools import scan_capture_once, scan_capture_package, scan_configure_once, scan_configure_package
import test_scanner_configure as model


RGB = profiles.RGB_1200
SET_PIN = '39471b238dc6facbfcb1c69b690491abadb041c43d9a3704b4b87a5c4dee0962'


class ConfigureRGB(unittest.TestCase):
    def setUp(self):
        self.fixture = model.Configure()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.template = self.fixture.parent / 'template.bin'
        self.template.write_bytes(model.OBSERVED)
        self.library = self.fixture.parent / 'model.so'
        self.lock = self.fixture.parent / 'usb.lease'
        self.lease = mock.Mock()
        self.stdout = io.StringIO()
        self.args = ['--template', str(self.template), '--template-sha256',
                     hashlib.sha256(model.OBSERVED).hexdigest(),
                     '--library', str(self.library), '--library-sha256', '1' * 64,
                     '--address', '4', '--output', str(self.fixture.output),
                     '--roi', *map(str, RGB.rect), '--profile', RGB.configuration]

    def execute(self, factory):
        self.library.touch()
        with (mock.patch.object(scan_configure_once, 'require_paused') as paused,
              mock.patch.object(scan_configure_once, 'usb_lease',
                                return_value=contextlib.nullcontext(self.lease)) as acquire,
              mock.patch.object(scan_configure_once.resource, 'setrlimit'),
              mock.patch.object(scan_configure_once.os, 'umask'),
              mock.patch('driver_reimplementation.scanner_linux.Library'),
              mock.patch('driver_reimplementation.scanner_linux.LinuxBackend',
                         side_effect=lambda *a, **k: factory()) as native,
              contextlib.redirect_stdout(self.stdout)):
            code = scan_configure_once.main([*self.args, '--device-lock', str(self.lock), '--execute'])
        acquire.assert_called_once_with(self.lock)
        paused.assert_called_once_with(4)
        self.lease.begin.assert_called_once_with('scan-settings')
        for invocation in native.call_args_list:
            self.assertEqual(invocation.kwargs, {'byte_budget': 128 * 1024, 'call_budget': 256})
        self.assertEqual(native.call_count, len(self.fixture.used))
        return code, json.loads(self.stdout.getvalue())

    def test_valid_rgb_exact_set_and_independent_receipt(self):
        factory = self.fixture.factory(template=model.OBSERVED, canonical=True)
        code, result = self.execute(factory)
        self.assertEqual(code, 130)
        self.assertFalse(result['scan_may_have_started'])
        self.lease.settle.assert_called_once_with()
        self.assertEqual(result['plan']['settings_sha256'], SET_PIN)
        settings = (self.fixture.output / 'requested-settings.bin').read_bytes()
        words = struct.unpack('>25I', settings)
        self.assertEqual((words[3], words[15], words[16:20], words[24]), (1200, 10, RGB.rect, 1))
        self.assertEqual(hashlib.sha256(settings).hexdigest(), SET_PIN)
        sent = [[event[1] for event in context.events if event[0] == 'write'] for context in self.fixture.used]
        self.assertEqual(sent, [[header(6)], [header(0), header(7, 100), settings, header(1)]])
        checked = self.fixture.assess(result, code)
        self.assertEqual(checked['classification'], 'known-settings-acknowledged-released-without-start')
        self.assertTrue(checked['protocol_released'])
        self.assertFalse(checked['start_sent'])

    def test_missing_release_keeps_lease_unsettled(self):
        factory = self.fixture.factory(template=model.OBSERVED, canonical=True,
            frames=[Frame.from_wire(header(op)) for op in (0, 7)])
        code, result = self.execute(factory)
        self.assertEqual(code, 2)
        self.assertFalse(result['configuration_complete'])
        self.assertFalse(result['scan_may_have_started'])
        self.assertEqual(self.fixture.operations(), [0, 7, 1])
        self.lease.settle.assert_not_called()
        with self.assertRaises(ValueError):
            self.fixture.assess(result, code)

    def test_changed_live_template_stops_after_get_and_active_lease_settles(self):
        changed = ScanJobSettings.from_wire(model.OBSERVED).with_words({0x04: 0}).to_wire()
        code, result = self.execute(self.fixture.factory(template=changed, canonical=True))
        self.assertEqual(code, 2)
        self.assertEqual(result['result'], 'settings-changed-before-lock')
        self.assertEqual(result['guarded_segment_counts'], [1])
        self.assertEqual(self.fixture.operations(), [])
        self.lease.settle.assert_called_once_with()
        checked = self.fixture.assess(result, code)
        self.assertEqual(checked['classification'], 'known-settings-changed-before-lock')
        self.assertFalse(checked['set_acknowledged'])

    def test_preview_and_package_accept_only_opt_in_configuration(self):
        with (mock.patch.object(scan_configure_once, 'usb_lease', side_effect=AssertionError('No lease on preview')),
              mock.patch('ctypes.CDLL', side_effect=AssertionError('No load on preview')),
              contextlib.redirect_stdout(self.stdout)):
            self.assertEqual(scan_configure_once.main(self.args), 0)
        preview = json.loads(self.stdout.getvalue())
        self.assertEqual(preview['permitted_operations'], [6, 0, 7, 1])
        self.assertFalse(preview['device_opened'])
        self.assertFalse(preview['native_library_loaded'])
        self.assertFalse(self.fixture.output.exists())
        prepared = preview['plan']
        self.assertEqual(scan_configure_package.configuration_arguments(prepared),
                         ['--profile', RGB.configuration, '--device-lock', '/var/lib/m1136-independent/usb.lease'])
        for change in ({'mode': 'Gray8'}, {'rect': [100, 100, 200, 201]}, {'settings_sha256': '0' * 64},
                       {'resolution_dpi': 600}, {'profile': RGB.capture}, {'expected_rows': 1200}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                scan_configure_package.configuration_arguments(dict(prepared, **change))
        with self.assertRaisesRegex(ValueError, 'inherited qualification receipt'):
            scan_capture_once.main([*self.args[:-1], RGB.capture, '--mode', 'RGB8', '--dpi', '1200',
                                    '--execute', '--source-kind', 'empty'])

    def test_rgb_proof_is_distinct_and_binds_independent_evidence(self):
        prepared = plan(model.OBSERVED, model.ROI_1200, profile=RGB.configuration)
        checked = {'classification': 'known-settings-acknowledged-released-without-start',
                   'set_acknowledged': True, 'protocol_released': True,
                   'start_sent': False, 'manifest_sha256': '2' * 64}
        node = [1, 2, 3, 4]
        arguments = ('boot-id', 4, node, '3' * 64, prepared, '4' * 64)
        receipt = scan_configure_package.rgb_qualification(*arguments, checked)
        self.assertEqual(json.loads(receipt), {
            'schema': 'm1136-rgb-1200-configured-v1', 'boot_id': 'boot-id', 'address': 4,
            'node_identity': node, 'library_sha256': '3' * 64, 'package_sha256': '4' * 64,
            'manifest_sha256': '2' * 64, 'profile': RGB.configuration,
            'mode': 'RGB8', 'resolution_dpi': 1200, 'rect': list(RGB.rect),
            'template_sha256': prepared['template_sha256'], 'settings_sha256': SET_PIN,
        })
        gray = plan(model.OBSERVED, model.ROI_1200, profile=profiles.CONFIGURE_1200)
        gray_receipt = scan_capture_package.qualification('boot-id', 4, node, '3' * 64, gray)
        self.assertEqual(json.loads(gray_receipt)['schema'], 'm1136-gray-1200-configured-v1')
        self.assertNotEqual(receipt, gray_receipt)
        self.assertNotEqual(scan_configure_package.RGB_QUALIFICATION_FILE, scan_capture_package.QUALIFICATION_FILE)
        for altered in ({'start_sent': True}, {'set_acknowledged': False}, {'protocol_released': False},
                        {'manifest_sha256': 'missing'}):
            with self.subTest(altered=altered), self.assertRaises(ValueError):
                scan_configure_package.rgb_qualification(*arguments, dict(checked, **altered))


if __name__ == '__main__':
    unittest.main()
