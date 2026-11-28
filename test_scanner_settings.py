"""Synthetic/static-derived settings tests; NOT captured scanner requests."""
import unittest
from driver_reimplementation.scanner_settings import (
    ScanJobSettings, ScanRect, WiaRequest, reconstruct_wia_settings,
)


def template():
    # Distinct opaque words, deliberately not a usable device-default profile.
    return ScanJobSettings.from_wire(bytes(range(100))).with_words(
        {0x50:0,0x54:0,0x58:1500,0x5c:850})


def request(**changes):
    values = dict(x=0,y=0,width=1240,height=1753,x_dpi=150,y_dpi=150)
    values.update(changes)
    return WiaRequest(**values)


class SettingsCodecTests(unittest.TestCase):
    def test_literal_network_order_all_words(self):
        data = bytes(range(100))
        settings = ScanJobSettings.from_wire(data)
        for offset in range(0,100,4):
            with self.subTest(offset=offset):
                expected = (offset << 24) | ((offset+1) << 16) | ((offset+2) << 8) | (offset+3)
                self.assertEqual(settings.word_at(offset),expected)
        self.assertEqual(settings.to_wire(),data)

    def test_unknown_and_packed_words_not_lost(self):
        data = bytes(range(100))
        settings = ScanJobSettings.from_wire(data)
        for offset in (0x24,0x2c,0x30,0x34,0x38):
            self.assertEqual(settings.to_wire()[offset:offset+4],data[offset:offset+4])

    def test_exact_length_required(self):
        for size in (0,24,32,96,99,101,104):
            with self.subTest(size=size),self.assertRaises(ValueError):
                ScanJobSettings.from_wire(bytes(size))

    def test_bytes_only(self):
        for value in (100,'x'*100,bytearray(100),memoryview(bytes(100))):
            with self.subTest(kind=type(value)),self.assertRaises(TypeError):
                ScanJobSettings.from_wire(value)

    def test_word_count_and_uint32(self):
        for count in (0,24,26):
            with self.assertRaises(ValueError):
                ScanJobSettings(tuple([0]*count))
        for value in (-1,0x100000000,True,1.0,'1'):
            with self.subTest(value=value),self.assertRaises(ValueError):
                ScanJobSettings(tuple([value]+[0]*24))

    def test_constructor_snapshots_mutable_list(self):
        words = list(range(25)); settings = ScanJobSettings(words)
        words[0] = 99
        self.assertEqual(settings.words[0],0)

    def test_patch_only_changes_requested_word(self):
        before = ScanJobSettings.from_wire(bytes(range(100)))
        after = before.with_words({0x0c:300})
        expected = bytes(range(12))+b'\x00\x00\x01\x2c'+bytes(range(16,100))
        self.assertEqual(after.to_wire(),expected)
        self.assertEqual(before.to_wire(),bytes(range(100)))

    def test_offsets_checked(self):
        for offset in (-4,1,99,100,True,'4',4.0):
            with self.subTest(offset=offset):
                with self.assertRaises(ValueError):
                    template().word_at(offset)
                with self.assertRaises(ValueError):
                    template().with_words({offset:0})

    def test_failed_patch_does_not_mutate_original(self):
        original = template(); before = original.to_wire()
        with self.assertRaises(ValueError):
            original.with_words({0:99,4:-1})
        self.assertEqual(original.to_wire(),before)

    def test_patch_32_bit_extremes(self):
        settings = template().with_words({0:0xffffffff,4:0})
        self.assertEqual(settings.to_wire()[:8],b'\xff'*4+b'\0'*4)

    def test_named_fields_and_yx_rectangle_order(self):
        s = template().with_words({0x08:9,0x0c:150,0x38:0xaabb12dd,0x3c:10,
                                   0x40:11,0x44:22,0x48:33,0x4c:44,0x60:1})
        self.assertEqual(s.resolution_dpi,150)
        self.assertEqual(s.contrast_code,9)
        self.assertEqual(s.layout_code,10)
        self.assertEqual(s.source_selector_bits,0x12)
        self.assertEqual(s.color_flag,1)
        self.assertEqual(s.requested_rect,ScanRect(11,22,33,44))
        self.assertEqual(s.reported_rect,ScanRect(0,0,1500,850))

    def test_invalid_rectangle_preserved_not_sorted(self):
        s = template().with_words({0x40:100,0x44:200,0x48:10,0x4c:20})
        self.assertFalse(s.requested_rect.is_ordered)
        self.assertEqual(s.requested_rect,ScanRect(100,200,10,20))
        self.assertEqual(ScanJobSettings.from_wire(s.to_wire()),s)

    def test_raw_decoder_does_not_validate_device_capabilities(self):
        s = template().with_words({0x0c:0,0x3c:0xffffffff,0x60:99})
        self.assertEqual(ScanJobSettings.from_wire(s.to_wire()),s)


class WiaTransformationTests(unittest.TestCase):
    def test_grayscale_known_pixel_geometry(self):
        s = reconstruct_wia_settings(template(),request())
        self.assertEqual(s.resolution_dpi,150)
        # ceil(1240*100/150)=827; ceil(1753*100/150)=1169.
        self.assertEqual(s.requested_rect,ScanRect(0,0,1169,827))
        self.assertEqual((s.layout_code,s.color_flag),(6,0))
        self.assertEqual(s.word_at(0x04),6)
        self.assertEqual(s.contrast_code,6)

    def test_color_uses_windows_10_not_linux_2(self):
        s = reconstruct_wia_settings(template(),request(mode=3))
        self.assertEqual((s.layout_code,s.color_flag),(10,1))

    def test_mode_zero_forces_contrast_six(self):
        s = reconstruct_wia_settings(template(),request(mode=0,contrast_code=11,control_04=9))
        self.assertEqual(s.contrast_code,6)
        self.assertEqual(s.word_at(0x04),9)
        self.assertEqual((s.layout_code,s.color_flag),(6,0))

    def test_nonzero_controls_preserved_as_codes(self):
        s = reconstruct_wia_settings(template(),request(contrast_code=11,control_04=4))
        self.assertEqual(s.contrast_code,11)
        self.assertEqual(s.word_at(0x04),4)

    def test_unknown_mode_does_not_guess_layout(self):
        before = template().with_words({0x3c:123,0x60:99})
        for mode in (1,4,0xffffffff):
            with self.subTest(mode=mode):
                after = reconstruct_wia_settings(before,request(mode=mode))
                self.assertEqual((after.layout_code,after.color_flag),(123,99))

    def test_source_bits_are_ored_not_replaced(self):
        before = template().with_words({0x38:0xaabb12dd})
        after = reconstruct_wia_settings(before,request(source_selector=0x180))
        self.assertEqual(after.word_at(0x38),0xaabb92dd)

    def test_zero_selector_does_not_clear_existing_bits(self):
        before = template().with_words({0x38:0xdeadbeef})
        self.assertEqual(reconstruct_wia_settings(before,request()).word_at(0x38),0xdeadbeef)

    def test_different_axis_dpi_and_origin_rounding(self):
        s = reconstruct_wia_settings(template(),request(x=7,y=11,width=20,height=30,x_dpi=150,y_dpi=200))
        self.assertEqual(s.requested_rect,ScanRect(5,4,20,18))
        self.assertEqual(s.resolution_dpi,150)  # The wire word stores X DPI.

    def test_reported_maximum_clips_far_end_only(self):
        before = template().with_words({0x50:20,0x54:30,0x58:900,0x5c:700})
        after = reconstruct_wia_settings(before,request())
        self.assertEqual(after.requested_rect,ScanRect(0,0,900,700))
        self.assertEqual(after.reported_rect,before.reported_rect)

    def test_origin_beyond_max_is_not_silently_repaired(self):
        s = reconstruct_wia_settings(template(),request(x=2000,width=20))
        self.assertEqual(s.requested_rect.left,1333)
        self.assertEqual(s.requested_rect.right,850)
        self.assertFalse(s.requested_rect.is_ordered)

    def test_zero_extent_preserved(self):
        s = reconstruct_wia_settings(template(),request(width=0,height=0))
        self.assertEqual(s.requested_rect,ScanRect(0,0,0,0))

    def test_all_unmodified_words_preserved(self):
        before = template()
        after = reconstruct_wia_settings(before,request(mode=3,source_selector=1))
        changed = {0x04,0x08,0x0c,0x38,0x3c,0x40,0x44,0x48,0x4c,0x60}
        for offset in range(0,100,4):
            if offset not in changed:
                self.assertEqual(after.word_at(offset),before.word_at(offset))
        self.assertEqual(before,template())

    def test_division_by_zero_rejected(self):
        for changes in ({'x_dpi':0},{'y_dpi':0}):
            with self.assertRaises(ValueError):
                request(**changes)

    def test_bad_python_values_rejected(self):
        for field in ('x','y','width','height','x_dpi','y_dpi','mode','contrast_code','control_04','source_selector'):
            for value in (-1,True,1.5,0x100000000):
                with self.subTest(field=field,value=value),self.assertRaises(ValueError):
                    request(**{field:value})

    def test_x86_overflow_domain_rejected(self):
        for changes in ({'x':0x7fffffff},{'width':0x7fffffff},
                        {'height':21474836,'y_dpi':150},{'y_dpi':0x80000000}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                reconstruct_wia_settings(template(),request(**changes))

    def test_signed_comparison_domain_for_reported_limits(self):
        with self.assertRaises(ValueError):
            reconstruct_wia_settings(template().with_words({0x5c:0xffffffff}),request())

    def test_rounding_sweep_against_integer_inequalities(self):
        for dpi in (75,100,150,200,300,600,1200):
            for origin in range(0,20):
                for extent in range(0,20):
                    r = reconstruct_wia_settings(template(),request(x=origin,y=origin,width=extent,height=extent,x_dpi=dpi,y_dpi=dpi)).requested_rect
                    self.assertLessEqual(r.left*dpi,origin*100)
                    self.assertGreater((r.left+1)*dpi,origin*100)
                    length = r.right-r.left
                    self.assertGreaterEqual(length*dpi,extent*100)
                    self.assertLess((length-1)*dpi,extent*100)


if __name__=='__main__':
    unittest.main()
