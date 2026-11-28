"""Native TWAIN negotiation and request preparation, without any transport."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent


class Native(unittest.TestCase):
    def check(self, flags):
        with tempfile.TemporaryDirectory(prefix='m1136-twain-settings-') as temporary:
            native = ROOT/'driver_reimplementation/native'
            binary = Path(temporary)/'test'
            args = [shutil.which('cc'), '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-I'+str(native), *flags, str(native/'twain_core.c'), str(native/'twain_scan_settings.c'), str(native/'twain_dib.c'),str(native/'twain_file.c'),
                    str(ROOT/'test_twain_scan_settings.c'), '-o', str(binary)]
            result = subprocess.run(args, capture_output=True, timeout=45)
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors='replace'))
            result = subprocess.run([str(binary)], capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors='replace'))
            self.assertEqual(result.stdout, b'12 TWAIN scan settings groups passed; no device I/O\n')
            self.assertFalse(result.stderr)

    def test_optimized(self):
        self.check(['-O2'])

    def test_asan_ubsan(self):
        self.check(['-O1', '-fsanitize=address,undefined', '-fno-omit-frame-pointer'])


if __name__ == '__main__':
    unittest.main()
