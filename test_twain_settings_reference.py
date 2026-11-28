"""Compare native nonnegative coordinate math to recorded x86 double helpers."""
import ctypes as C
import math
from pathlib import Path
import random
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent


def native_round(value):
    truncated = math.trunc(value)
    return truncated+int(value-truncated >= 0.5)


def native_fix(value):
    raw = native_round(value*65536.0+0.5)
    return (raw >> 16) | ((raw & 65535) << 16)


class Reference(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix='m1136-settings-reference-')
        native = ROOT/'driver_reimplementation/native'
        library = Path(cls.temporary.name)/'oracle.so'
        args = [shutil.which('cc'), '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', '-shared', '-fPIC',
                '-I'+str(native), str(native/'twain_core.c'), str(native/'twain_scan_settings.c'), str(native/'twain_dib.c'),str(native/'twain_file.c'),
                str(ROOT/'test_twain_settings_bridge.c'), '-o', str(library)]
        result = subprocess.run(args, capture_output=True, timeout=45)
        if result.returncode:
            raise RuntimeError(result.stderr.decode())
        cls.library = C.CDLL(str(library))
        cls.library.tw_scan_mils_item.argtypes = [C.c_uint32]
        cls.library.tw_scan_mils_item.restype = C.c_uint32
        cls.library.settings_default_frame.argtypes = [C.c_uint16, C.c_void_p]
        cls.library.settings_default_frame.restype = C.c_uint16
        cls.library.settings_decode_top.argtypes = [C.c_int16, C.c_uint16, C.c_void_p]
        cls.library.settings_decode_top.restype = C.c_uint16

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def test_every_flatbed_mil_matches_native_double_rounding(self):
        for mils in range(11691):
            self.assertEqual(self.library.tw_scan_mils_item(mils), native_fix(mils/1000.0), mils)

    def test_default_frame_preserves_dpi_scaled_return(self):
        for dpi in (75, 100, 150, 200, 300, 600, 1200):
            out = (C.c_uint32*4)()
            self.assertEqual(self.library.settings_default_frame(dpi, out), 0)
            self.assertEqual(list(out), [native_fix(0), native_fix(0), native_fix(8.5*dpi), native_fix(11.69*dpi)])

    def test_fixed_coordinates_decode_with_native_half_up_rule(self):
        generator = random.Random(1136)
        cases = [(whole, fraction) for whole in range(13) for fraction in (0, 1, 31, 32, 33, 32767, 32768, 32769, 65535)]
        cases += [(generator.randrange(13), generator.randrange(65536)) for _ in range(1000)]
        cases += [(whole, fraction) for whole in (-32768, -2, -1) for fraction in (0, 1, 31, 32, 33, 32767, 32768, 32769, 65469, 65470, 65471, 65535)]
        cases += [(-1, fraction) for fraction in range(65470, 65536)]
        for whole, fraction in cases:
            expected = native_round((whole+fraction/65536.0)*1000.0)
            top = C.c_uint32(0xdeadbeef)
            condition = self.library.settings_decode_top(whole, fraction, C.byref(top))
            if 0 <= expected < 11690:
                self.assertEqual((condition, top.value), (0, expected), (whole, fraction))
            else:
                self.assertEqual((condition, top.value), (10, 0), (whole, fraction))


if __name__ == '__main__':
    unittest.main()
