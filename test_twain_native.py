"""Actual native transfer implementation with opaque synthetic allocation handles."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent


class Native(unittest.TestCase):
    def check(self, flags):
        with tempfile.TemporaryDirectory(prefix='m1136-twain-native-') as temporary:
            native = ROOT/'driver_reimplementation/native'
            binary = Path(temporary)/'test'
            args = [shutil.which('cc'), '-std=c11', '-Wall', '-Wextra', '-Werror', '-I'+str(native), *flags,
                    *[str(native/(stem+'.c')) for stem in ('twain_core', 'twain_scan_settings', 'twain_dib', 'twain_file')],
                    str(ROOT/'test_twain_native.c'), '-o', str(binary)]
            result = subprocess.run(args, capture_output=True, timeout=45)
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors='replace'))
            result = subprocess.run([str(binary)], capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors='replace'))
            self.assertEqual(result.stdout, b'12 TWAIN native DIB groups passed; synthetic snapshots only\n')
            self.assertFalse(result.stderr)

    def test_optimized(self):
        self.check(['-O2'])

    def test_asan_ubsan(self):
        self.check(['-O1', '-fsanitize=address,undefined', '-fno-omit-frame-pointer'])


if __name__ == '__main__':
    unittest.main()
