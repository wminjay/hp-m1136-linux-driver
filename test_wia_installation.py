"""Prevent broken architecture, device and COM wiring in the WIA candidate."""
from pathlib import Path
import unittest
from tools.package_wia_scanner import class_identity, validate_inf

NATIVE = Path(__file__).resolve().parent/'driver_reimplementation/native'


class Installation(unittest.TestCase):
    def setUp(self):
        self.header = (NATIVE/'wia_identity.h').read_text()
        self.identity = class_identity(self.header)
        self.inf = (NATIVE/'m1136wia.inf').read_text()

    def rejected(self, old, new):
        self.assertIn(old, self.inf)
        with self.assertRaises(ValueError):
            validate_inf(self.inf.replace(old, new), self.identity)

    def test_both_architectures_bind_exact_scanner_and_independent_class(self):
        result = validate_inf(self.inf, self.identity)
        self.assertEqual(result['hardware_id'], r'USB\VID_03F0&PID_042A&MI_02')
        self.assertEqual(result['source_paths'], {'x86': 'x86/m1136_wia2_com_partial.dll',
                                                'amd64': 'x64/m1136_wia2_com_partial.dll'})
        self.assertFalse(result['INF_WDK_verified'])

    def test_class_string_must_match_compiled_initializer(self):
        with self.assertRaises(ValueError):
            class_identity(self.header.replace('0xe58a949c', '0xe58a949d'))
        self.rejected(self.identity, '{73611158-2EB8-42CC-9F6D-32E27F15F5C9}')

    def test_print_ews_or_generic_hardware_must_not_match(self):
        for value in ('MI_00', 'MI_01', 'MI_*', 'MI_03'):
            with self.subTest(value=value):
                self.rejected('MI_02', value)
        self.rejected('PID_042A', 'PID_052A')
        self.rejected('ADF=No', 'ADF=Yes')

    def test_missing_kernel_include_service_or_registration_is_rejected(self):
        for old, new in (('Needs=STI.USBSection.Services', 'Needs=STI.USBSection'),
                ('Include=sti.inf', 'Include=other.inf'),
                ('CopyFiles=Scan.Files', 'CopyFiles=Missing.Files'),
                ('%%SystemRoot%%\\System32\\m1136_wia2_com_partial.dll', '%11%\\m1136_wia2_com_partial.dll'),
                ('0x00020000', '0x00000000'),
                ('ThreadingModel,,"Both"', 'ThreadingModel,,"Apartment"')):
            with self.subTest(old=old):
                self.rejected(old, new)

    def test_native_architecture_files_and_model_decorations_must_agree(self):
        self.rejected('m1136_wia2_com_partial.dll=1,x64', 'm1136_wia2_com_partial.dll=1,x86')
        self.rejected('NTamd64.10.0', 'NTarm64.10.0')
        self.rejected('[SourceDisksFiles.amd64]', '[SourceDisksFiles.NTamd64]')

    def test_extra_or_duplicate_install_sections_are_rejected(self):
        with self.assertRaises(ValueError):
            validate_inf(self.inf+'\n[Scan.Install.NT]\nInclude=other.inf\n', self.identity)
        with self.assertRaises(ValueError):
            validate_inf(self.inf+'\n[Extra.Services]\nAddService=Unexpected\n', self.identity)


if __name__ == '__main__':
    unittest.main()
