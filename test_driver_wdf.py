"""Offline compatibility tests; expected values from reviewed behavior/API docs.

Not differential execution against the Windows DLL. Error-path injection is
explicit and does not imply each injected state arises with normal helpers.
"""
import unittest
from driver_reimplementation.wdf import (
    WideBuffer, StaticPathServices, StaticWindowsDirectory, UnspecifiedOriginalBehavior,
    base36, utf16_units, write_version_base36, major_version_prefix,
    write_driver_base_name, write_drivers_directory, build_driver_path,
)


class BufferTests(unittest.TestCase):
    def test_capacity_counts_terminator(self):
        b = WideBuffer(4)
        self.assertTrue(b.copy('abc'))
        self.assertFalse(b.append('d'))
        self.assertEqual(b.text,'abc')

    def test_truncation_keeps_prefix(self):
        b = WideBuffer(6,'ab')
        self.assertFalse(b.append('cdef'))
        self.assertEqual(b.text,'abcde')

    def test_wchar_units_not_utf8_or_python_characters(self):
        self.assertEqual(utf16_units('A😀中'),4)
        b = WideBuffer(4)
        self.assertTrue(b.copy('A😀'))
        self.assertEqual(b.text,'A😀')

    def test_truncation_can_leave_single_surrogate(self):
        b = WideBuffer(3)
        self.assertFalse(b.copy('A😀'))
        self.assertEqual(b.text,'A\ud83d')
        self.assertEqual(utf16_units(b.text),2)

    def test_embedded_nul_terminates_input(self):
        b = WideBuffer(4)
        self.assertTrue(b.copy('a\0long ignored text'))
        self.assertTrue(b.append('b\0ignored'))
        self.assertEqual(b.text,'ab')

    def test_zero_capacity(self):
        b = WideBuffer(0)
        self.assertFalse(b.copy(''))
        self.assertFalse(b.append('x'))
        self.assertEqual(b.text,'')

    def test_one_capacity_holds_only_nul(self):
        b = WideBuffer(1)
        self.assertTrue(b.copy(''))
        self.assertFalse(b.copy('a'))
        self.assertEqual(b.text,'')

    def test_oversized_capacity_not_allocated(self):
        b = WideBuffer(0xffffffff)
        self.assertFalse(b.copy('abc'))
        self.assertEqual(b.text,'')

    def test_invalid_initial_buffer(self):
        for capacity,text in ((2,'ab'),(0,'x'),(-1,''),(True,'')):
            with self.subTest(capacity=capacity,text=text):
                with self.assertRaises(ValueError):
                    WideBuffer(capacity,text)


class VersionTests(unittest.TestCase):
    def test_base36_known_values(self):
        for number,text in ((0,'0'),(9,'9'),(10,'a'),(35,'z'),(36,'10'),
                            (1295,'zz'),(1296,'100'),(46655,'zzz'),(0xffffffff,'1z141z3')):
            with self.subTest(number=number):
                self.assertEqual(base36(number),text)

    def test_encoder_known_versions(self):
        for major,minor,text in ((1,9,'01009'),(1,11,'0100b'),(0,0,'00000'),
                                 (35,35,'0z00z'),(36,36,'10010'),(1295,46655,'zzzzz'),
                                 (1296,1,'100001')):
            with self.subTest(major=major,minor=minor):
                b = WideBuffer(15)
                self.assertEqual(write_version_base36(major,minor,b),0)
                self.assertEqual(b.text,text)

    def test_encoder_all_minor_values_in_three_digit_domain(self):
        # Exhaustive input sweep, independently decoded with Python int(base=36).
        for minor in range(36**3):
            b = WideBuffer(6)
            self.assertEqual(write_version_base36(1,minor,b),0)
            self.assertEqual(len(b.text),5)
            self.assertEqual(b.text[:2],'01')
            self.assertEqual(int(b.text[2:],36),minor)

    def test_encoder_null_or_zero_capacity_returns_111(self):
        self.assertEqual(write_version_base36(1,9,None),111)
        self.assertEqual(write_version_base36(1,9,WideBuffer(0)),111)

    def test_encoder_major_stage_truncation(self):
        b = WideBuffer(2)
        self.assertEqual(write_version_base36(1,9,b),111)
        self.assertEqual(b.text,'0')

    def test_encoder_minor_stage_truncation(self):
        b = WideBuffer(5)
        self.assertEqual(write_version_base36(1,9,b),111)
        self.assertEqual(b.text,'0100')

    def test_four_digit_minor_returns_87_after_writing_major(self):
        b = WideBuffer(15)
        self.assertEqual(write_version_base36(1,46656,b),87)
        self.assertEqual(b.text,'01')

    def test_unmodeled_native_overflow_is_not_a_fake_error_code(self):
        with self.assertRaises(UnspecifiedOriginalBehavior):
            write_version_base36(36**5,0,WideBuffer(15))
        with self.assertRaises(UnspecifiedOriginalBehavior):
            write_version_base36(1,0xffffffff,WideBuffer(15))

    def test_major_prefix_modes_and_no_grammar_validation(self):
        for encoded,mode,text in (('01009',1,'1'),('01009',2,'01'),('zz000',1,'zz'),
                                  ('',2,''),('x',2,'x'),('abjunk',2,'ab'),('01009',99,'01')):
            with self.subTest(encoded=encoded,mode=mode):
                self.assertEqual(major_version_prefix(encoded,mode),text)

    def test_base_name_uses_major_only(self):
        for encoded,name in (('01009','wdf01000'),('0100b','wdf01000'),
                             ('02000','wdf02000'),('zzzzz','wdfzz000'),('', 'wdf000')):
            with self.subTest(encoded=encoded):
                b = WideBuffer(260)
                self.assertEqual(write_driver_base_name(encoded,b),0)
                self.assertEqual(b.text,name)

    def test_base_name_truncation(self):
        b = WideBuffer(8)
        self.assertEqual(write_driver_base_name('01009',b),111)
        self.assertEqual(b.text,'wdf0100')

    def test_base_name_invalid_destination(self):
        self.assertEqual(write_driver_base_name('01009',None),87)
        self.assertEqual(write_driver_base_name('01009',WideBuffer(0)),87)


class DirectoryTests(unittest.TestCase):
    def test_directory_success(self):
        b = WideBuffer(260)
        self.assertEqual(write_drivers_directory(b,StaticWindowsDirectory()),0)
        self.assertEqual(b.text,'C:\\Windows\\system32\\drivers\\')

    def test_directory_null_is_13_not_87(self):
        self.assertEqual(write_drivers_directory(None,StaticWindowsDirectory()),13)

    def test_directory_api_error_is_propagated(self):
        b = WideBuffer(260,'before')
        self.assertEqual(write_drivers_directory(b,StaticWindowsDirectory(None,5)),5)
        self.assertEqual(b.text,'before')

    def test_zero_count_with_zero_last_error_is_not_reinterpreted(self):
        b = WideBuffer(260)
        self.assertEqual(write_drivers_directory(b,StaticWindowsDirectory(None,0)),0)
        self.assertEqual(b.text,'')

    def test_directory_suffix_overflow_is_122(self):
        b = WideBuffer(15)
        self.assertEqual(write_drivers_directory(b,StaticWindowsDirectory()),122)
        self.assertEqual(b.text,'C:\\Windows\\sys')

    def test_api_insufficient_buffer_is_explicitly_unspecified(self):
        with self.assertRaises(UnspecifiedOriginalBehavior):
            write_drivers_directory(WideBuffer(4),StaticWindowsDirectory())

    def test_original_does_not_check_positive_count_against_capacity(self):
        def injected_api(b):
            # Defined test contents despite a positive oversized count; not a
            # claim about what real Win32 puts in an insufficient buffer.
            b.copy('D:')
            return 999,0
        b = WideBuffer(100)
        self.assertEqual(write_drivers_directory(b,injected_api),0)
        self.assertEqual(b.text,'D:\\system32\\drivers\\')


class PathTests(unittest.TestCase):
    def test_package_default_version_and_path(self):
        b = WideBuffer(260)
        self.assertEqual(build_driver_path(b,StaticPathServices()),0)
        self.assertEqual(b.text,'C:\\Windows\\system32\\drivers\\wdf01000.sys')

    def test_no_host_path_normalization(self):
        services = StaticPathServices(windows_api=StaticWindowsDirectory('D:\\Windows\\'))
        b = WideBuffer(260)
        self.assertEqual(build_driver_path(b,services),0)
        self.assertIn('Windows\\\\system32',b.text)

    def test_non_bmp_directory_exact_fit(self):
        directory = 'C:\\😀系统'
        expected = directory+'\\system32\\drivers\\wdf01000.sys'
        b = WideBuffer(utf16_units(expected)+1)
        self.assertEqual(build_driver_path(b,StaticPathServices(windows_api=StaticWindowsDirectory(directory))),0)
        self.assertEqual(b.text,expected)

    def test_final_path_overflow_is_111_and_preserves_prefix(self):
        expected = 'C:\\Windows\\system32\\drivers\\wdf01000.sys'
        b = WideBuffer(len(expected))
        self.assertEqual(build_driver_path(b,StaticPathServices()),111)
        self.assertEqual(b.text,expected[:-1])

    def test_directory_overflow_122_is_propagated(self):
        b = WideBuffer(15)
        self.assertEqual(build_driver_path(b,StaticPathServices()),122)

    def test_invalid_output_short_circuits_services(self):
        class Forbidden:
            def write_version(self,output):
                raise AssertionError('Should not be called')
        self.assertEqual(build_driver_path(None,Forbidden()),87)
        self.assertEqual(build_driver_path(WideBuffer(0),Forbidden()),87)

    def test_each_helper_failure_propagates_and_stops(self):
        for failed in ('version','name','directory'):
            with self.subTest(failed=failed):
                events=[]
                class Injected:
                    def write_version(self,b):
                        events.append('version'); b.copy('01009')
                        return 1234 if failed=='version' else 0
                    def write_base_name(self,encoded,b):
                        events.append('name'); b.copy('wdf01000')
                        return 1234 if failed=='name' else 0
                    def write_directory(self,b):
                        events.append('directory'); b.copy('partial')
                        return 1234 if failed=='directory' else 0
                b = WideBuffer(260,'old content')
                self.assertEqual(build_driver_path(b,Injected()),1234)
                self.assertEqual(events,['version','name','directory'][:['version','name','directory'].index(failed)+1])
                self.assertEqual(b.text,'partial' if failed=='directory' else '')

    def test_injected_long_base_name_fails_before_directory_call(self):
        class Injected(StaticPathServices):
            def write_base_name(self,encoded,b):
                b.copy('x'*259)
                return 0
            def write_directory(self,b):
                raise AssertionError('Should not be reached after .sys overflow')
        b = WideBuffer(260,'before')
        self.assertEqual(build_driver_path(b,Injected()),111)
        self.assertEqual(b.text,'')

    def test_windows_api_error_propagates_through_full_path(self):
        b = WideBuffer(260,'before')
        self.assertEqual(build_driver_path(b,StaticPathServices(windows_api=StaticWindowsDirectory(None,5))),5)
        self.assertEqual(b.text,'')


if __name__=='__main__':
    unittest.main()
