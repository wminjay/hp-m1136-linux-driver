"""Execute the actual Windows scanner transport against synthetic API stubs."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent


class Native(unittest.TestCase):
    def check(self, flags):
        with tempfile.TemporaryDirectory(prefix='m1136-scan-win32-') as temporary:
            native = ROOT / 'driver_reimplementation/native'
            binary = Path(temporary) / 'test'
            command = [shutil.which('cc'), '-std=c11', '-Wall', '-Wextra', '-Werror',
                       '-DSW_TEST_API', '-I'+str(native), *flags,
                       str(native / 'scanner_usb_win32.c'), str(ROOT / 'test_scanner_win32.c'), '-o', str(binary)]
            result = subprocess.run(command, capture_output=True, timeout=45)
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors='replace'))
            result = subprocess.run([str(binary)], capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors='replace'))
            self.assertEqual(result.stdout, b'16 Win32 scanner groups passed; synthetic API only\n')
            self.assertFalse(result.stderr)

    def test_optimized(self):
        self.check(['-O2'])

    def test_asan_ubsan(self):
        self.check(['-O1', '-fsanitize=address,undefined', '-fno-omit-frame-pointer'])


if __name__ == '__main__':
    unittest.main()
