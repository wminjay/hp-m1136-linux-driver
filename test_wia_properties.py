"""Compile actual native policy and Win32 bridge with synthetic WIA services."""
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent


class Properties(unittest.TestCase):
    def check(self, flags):
        with tempfile.TemporaryDirectory(prefix='m1136-wia-properties-') as temporary:
            native = ROOT/'driver_reimplementation/native'
            binary = Path(temporary)/'test'
            args = [shutil.which('cc'), '-std=c11', '-Wall', '-Wextra', '-Werror', '-DWA_TEST_API', '-I'+str(native), *flags,
                    str(native/'wia_properties.c'), str(native/'wia_services_win32.c'), str(ROOT/'test_wia_properties.c'), '-o', str(binary)]
            result = subprocess.run(args, capture_output=True, timeout=45)
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors='replace'))
            result = subprocess.run([str(binary)], capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors='replace'))
            match = re.fullmatch(rb'12 WIA property groups passed; (\d+) requests; synthetic services only\n', result.stdout)
            self.assertIsNotNone(match, result.stdout)
            self.assertEqual(int(match.group(1)), 180)
            self.assertFalse(result.stderr)

    def test_optimized(self):
        self.check(['-O2'])

    def test_asan_ubsan(self):
        self.check(['-O1', '-fsanitize=address,undefined', '-fno-omit-frame-pointer'])


if __name__ == '__main__':
    unittest.main()
