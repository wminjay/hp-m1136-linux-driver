"""Verify the sealed RGB8 bottom-strip SET/RELEASE path without USB."""
from contextlib import nullcontext, redirect_stdout
import hashlib
from io import StringIO
import json
import struct
import unittest
from unittest.mock import Mock, patch

from driver_reimplementation.scanner_capture_profile import CAPTURES_1200, RGB_1200_STRIP as STRIP
from driver_reimplementation.scanner_capture_run import run as capture
from driver_reimplementation.scanner_configure import header
from driver_reimplementation.scanner_settings import ScanJobSettings, ScanRect
from driver_reimplementation.scanner_wire import Frame
import test_scanner_configure as model
from tools import scan_capture_once, scan_configure_once as entry, scan_configure_package as package


SET_PIN = 'bf5769ac2f5bf2a238bdec89766b853cc5ca83c9427de55f3b37b8859710284e'


class ConfigureRGBStrip(unittest.TestCase):
    def setUp(self):
        self.fixture = model.Configure()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        template = self.fixture.parent / 'settings.bin'
        template.write_bytes(model.OBSERVED)
        self.library = self.fixture.parent / 'model.so'
        self.library.touch()
        self.lock = self.fixture.parent / 'usb.lease'
        self.args = ['--template', str(template), '--template-sha256', hashlib.sha256(model.OBSERVED).hexdigest(),
                     '--library', str(self.library), '--library-sha256', '0' * 64, '--address', '4',
                     '--output', str(self.fixture.output), '--roi', *map(str, STRIP.rect),
                     '--profile', STRIP.configuration]

    def execute(self, *, settled, **responses):
        backend = self.fixture.factory(canonical=True, **responses)
        lease, stdout = Mock(), StringIO()
        run = entry.run
        with (patch.object(entry, 'require_paused') as paused,
              patch.object(entry, 'usb_lease', return_value=nullcontext(lease)) as acquire,
              patch.object(entry, 'run', side_effect=lambda *args, **kw: run(*args, clock=self.fixture.clock, **kw)),
              patch.object(entry.resource, 'setrlimit'), patch.object(entry.os, 'umask'),
              patch('driver_reimplementation.scanner_linux.Library') as library,
              patch('driver_reimplementation.scanner_linux.LinuxBackend',
                    side_effect=lambda *args, **kwargs: backend()) as native,
              redirect_stdout(stdout)):
            code = entry.main([*self.args, '--device-lock', str(self.lock), '--execute'])
        paused.assert_called_once_with(4)
        acquire.assert_called_once_with(self.lock)
        lease.begin.assert_called_once_with('scan-settings')
        self.assertEqual(lease.settle.call_count, int(settled))
        library.return_value.first_image_reader.assert_not_called()
        self.assertEqual([call.kwargs for call in native.call_args_list],
                         [dict(byte_budget=128 * 1024, call_budget=256)] * len(self.fixture.used))
        return code, json.loads(stdout.getvalue())

    def test_preview_and_package_pin_exact_rgb_set(self):
        with (patch.object(entry, 'usb_lease', side_effect=AssertionError('Lease on dry run')),
              patch('ctypes.CDLL', side_effect=AssertionError('Native load on dry run')),
              redirect_stdout(StringIO()) as stdout):
            self.assertEqual(entry.main(self.args), 0)
        receipt = json.loads(stdout.getvalue())
        self.assertEqual(receipt['permitted_operations'], [6, 0, 7, 1])
        self.assertFalse(receipt['device_opened'] or receipt['native_library_loaded'])
        self.assertFalse(self.fixture.output.exists())
        plan = receipt['plan']
        self.assertEqual(plan['settings_sha256'], SET_PIN)
        self.assertEqual(package.configuration_arguments(plan),
                         ['--profile', STRIP.configuration, '--device-lock', '/var/lib/m1136-independent/usb.lease'])
        for changes in ({'rect': [1068, 0, 1169, 850]}, {'mode': 'Gray8'}, {'source': 'Feeder'},
                        {'schema': 'm1136-one-gray-scan-v1'}, {'settings_sha256': '1' * 64},
                        {'expected_width': 10200}, {'resolution_dpi': 600}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                package.configuration_arguments(dict(plan, **changes))

    def test_independent_ack_release_verification_has_no_capture_grant(self):
        code, result = self.execute(template=model.OBSERVED, settled=True)
        self.assertEqual(code, 130)
        checked = self.fixture.assess(result, code)
        plan = result['plan']
        payload = (self.fixture.output / 'requested-settings.bin').read_bytes()
        words = struct.unpack('>25I', payload)
        self.assertEqual((words[3], words[15], words[16:20], words[24]), (1200, 10, STRIP.rect, 1))
        self.assertEqual(hashlib.sha256(payload).hexdigest(), SET_PIN)
        sent = [[event[1] for event in context.events if event[0] == 'write'] for context in self.fixture.used]
        self.assertEqual(sent, [[header(6)], [header(0), header(7, 100), payload, header(1)]])
        self.assertTrue(checked['set_acknowledged'] and checked['protocol_released'])
        self.assertFalse(checked['start_sent'])
        self.assertEqual(package.restored_result(STRIP.configuration, checked, code), 'scan-config-window-finished')
        with self.assertRaises(ValueError):
            package.rgb_qualification('boot-id', 4, [1, 2, 3, 4], '1' * 64, plan, '2' * 64, checked)
        self.assertFalse(package.may_issue_capture_grant(plan['profile']))

    def test_get_mismatch_stops_before_lock_and_reports_non_success(self):
        changed = ScanJobSettings.from_wire(model.OBSERVED).with_words({0x04: 0}).to_wire()
        code, result = self.execute(template=changed, settled=True)
        self.assertEqual(code, 2)
        self.assertEqual(result['guarded_segment_counts'], [1])
        self.assertEqual(self.fixture.operations(), [])
        checked = self.fixture.assess(result, code)
        self.assertEqual(checked['classification'], 'known-settings-changed-before-lock')
        self.assertEqual(package.restored_result(STRIP.configuration, checked, code),
                         'scan-config-window-set-not-acknowledged')

    def test_missing_set_ack_retains_lease_and_prohibits_start_and_retry(self):
        code, result = self.execute(template=model.OBSERVED, frames=[Frame.from_wire(header(0))], settled=False)
        self.assertEqual(code, 2)
        self.assertFalse(result['configuration_complete'] or result['scan_may_have_started'])
        self.assertEqual(result['guarded_segment_counts'], [1, 3])
        self.assertEqual(self.fixture.operations(), [0, 7])
        with self.assertRaises(ValueError):
            self.fixture.assess(result, code)

    def test_capture_entries_refuse_both_profile_names_before_native_access(self):
        self.assertNotIn(STRIP.capture, CAPTURES_1200)
        backend = Mock()
        with self.assertRaisesRegex(ValueError, 'only through configuration'):
            capture(self.fixture.output, model.OBSERVED, ScanRect(*STRIP.rect), backend,
                    mode='RGB8', dpi=1200, profile=STRIP.configuration)
        backend.assert_not_called()
        for profile in (STRIP.configuration, STRIP.capture):
            with self.subTest(profile=profile), patch('sys.stderr'):
                with self.assertRaises(SystemExit) as stopped:
                    scan_capture_once.main([*self.args[:-1], profile, '--execute'])
                self.assertEqual(stopped.exception.code, 2)
        self.assertFalse(self.fixture.output.exists())


if __name__ == '__main__':
    unittest.main()
