"""Verify the sealed Gray8 strip SET/RELEASE path without USB."""
from contextlib import nullcontext, redirect_stdout
import hashlib
from io import StringIO
import json
import struct
import unittest
from unittest.mock import Mock, patch

from driver_reimplementation.scanner_capture_profile import CAPTURES_1200, GRAY_1200_STRIP as STRIP
from driver_reimplementation.scanner_capture_run import run as capture
from driver_reimplementation.scanner_configure import header
from driver_reimplementation.scanner_settings import ScanJobSettings, ScanRect
import test_scanner_configure as model
from tools import scan_capture_once, scan_configure_once as entry, scan_configure_package as package


SET_PIN = 'f12906acdc622a9d7639e9f4f34415746cff2c7a8534e7d1dee6af807d971056'
RECT = ScanRect(*STRIP.rect)


class ConfigureGrayStrip(unittest.TestCase):
    def setUp(self):
        self.fixture = model.Configure()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        template = self.fixture.parent / 'settings.bin'
        template.write_bytes(model.OBSERVED)
        self.library = self.fixture.parent / 'model.so'
        self.library.touch()
        self.lease = self.fixture.parent / 'usb.lease'
        self.args = ['--template', str(template), '--template-sha256', hashlib.sha256(model.OBSERVED).hexdigest(),
                     '--library', str(self.library), '--library-sha256', '0'*64, '--address', '4',
                     '--output', str(self.fixture.output), '--roi', *map(str, STRIP.rect)]

    def execute(self, live_template):
        backend = self.fixture.factory(template=live_template, canonical=True)
        lease, stdout = Mock(), StringIO()
        with (patch.object(entry, 'require_paused') as paused,
              patch.object(entry, 'usb_lease', return_value=nullcontext(lease)) as acquire,
              patch.object(entry.resource, 'setrlimit'), patch.object(entry.os, 'umask'),
              patch('driver_reimplementation.scanner_linux.Library'),
              patch('driver_reimplementation.scanner_linux.LinuxBackend',
                    side_effect=lambda *args, **kwargs: backend()) as native,
              redirect_stdout(stdout)):
            code = entry.main([*self.args, '--profile', STRIP.configuration,
                               '--device-lock', str(self.lease), '--execute'])
        paused.assert_called_once_with(4)
        acquire.assert_called_once_with(self.lease)
        lease.begin.assert_called_once_with('scan-settings')
        lease.settle.assert_called_once_with()
        self.assertEqual([call.kwargs for call in native.call_args_list],
                         [dict(byte_budget=128*1024, call_budget=256)] * len(self.fixture.used))
        return code, json.loads(stdout.getvalue())

    def test_preview_seals_only_the_exact_strip(self):
        with (patch.object(entry, 'usb_lease', side_effect=AssertionError('Lease on dry run')),
              patch('ctypes.CDLL', side_effect=AssertionError('Native load on dry run')),
              redirect_stdout(StringIO()) as stdout):
            self.assertEqual(entry.main([*self.args, '--profile', STRIP.configuration]), 0)
        receipt = json.loads(stdout.getvalue())
        self.assertEqual(receipt['permitted_operations'], [6, 0, 7, 1])
        self.assertFalse(receipt['device_opened'] or receipt['native_library_loaded'])
        self.assertFalse(self.fixture.output.exists())
        plan = receipt['plan']
        self.assertEqual(plan['settings_sha256'], SET_PIN)
        self.assertEqual(package.configuration_arguments(plan),
                         ['--profile', STRIP.configuration, '--device-lock', '/var/lib/m1136-independent/usb.lease'])
        for changes in ({'rect': [0, 749, 1169, 850]}, {'mode': 'RGB8'}, {'source': 'Feeder'},
                        {'settings_sha256': '1'*64}, {'expected_rows': 14028}, {'resolution_dpi': 600}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                package.configuration_arguments(dict(plan, **changes))

    def test_set_and_release_without_start_and_independent_verification(self):
        code, result = self.execute(model.OBSERVED)
        self.assertEqual(code, 130)
        checked = self.fixture.assess(result, code)
        payload = (self.fixture.output / 'requested-settings.bin').read_bytes()
        words = struct.unpack('>25I', payload)
        self.assertEqual((words[3], words[15], words[16:20], words[24]), (1200, 6, STRIP.rect, 0))
        self.assertEqual(hashlib.sha256(payload).hexdigest(), SET_PIN)
        sends = [[event[1] for event in context.events if event[0] == 'write'] for context in self.fixture.used]
        self.assertEqual(sends, [[header(6)], [header(0), header(7, 100), payload, header(1)]])
        self.assertFalse(any(p.suffix in ('.pgm', '.ppm', '.partial') for p in self.fixture.output.iterdir()))
        self.assertEqual(package.restored_result(STRIP.configuration, checked, code), 'scan-config-window-finished')

    def test_get_mismatch_restores_without_qualifying_set(self):
        changed = ScanJobSettings.from_wire(model.OBSERVED).with_words({0x04: 0}).to_wire()
        code, result = self.execute(changed)
        self.assertEqual(code, 2)
        self.assertEqual(result['guarded_segment_counts'], [1])
        self.assertEqual(self.fixture.operations(), [])
        checked = self.fixture.assess(result, code)
        self.assertEqual(checked['classification'], 'known-settings-changed-before-lock')
        self.assertFalse(checked['set_acknowledged'])
        self.assertEqual(package.restored_result(STRIP.configuration, checked, code),
                         'scan-config-window-set-not-acknowledged')
        self.assertEqual(package.restored_result(None, checked, code), 'scan-config-window-finished')

    def test_strip_config_and_capture_remain_blocked_in_live_capture_entry(self):
        self.assertNotIn(STRIP.capture, CAPTURES_1200)
        backend = Mock()
        with self.assertRaisesRegex(ValueError, 'only through configuration'):
            capture(self.fixture.output, model.OBSERVED, RECT, backend, dpi=1200,
                    profile=STRIP.configuration)
        backend.assert_not_called()
        for profile in (STRIP.configuration, STRIP.capture):
            with self.subTest(profile=profile), redirect_stdout(StringIO()), patch('sys.stderr'):
                with self.assertRaises(SystemExit) as stopped:
                    scan_capture_once.main([*self.args, '--profile', profile, '--execute'])
                self.assertEqual(stopped.exception.code, 2)


if __name__ == '__main__':
    unittest.main()
