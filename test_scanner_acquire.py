"""Exercise native acquisition state/row code without any device backend."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent


class Native(unittest.TestCase):
    def check(self, flags):
        with tempfile.TemporaryDirectory(prefix='m1136-acquire-') as temporary:
            native = ROOT/'driver_reimplementation/native'
            binary = Path(temporary)/'test'
            args = [shutil.which('cc'), '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-I'+str(native), *flags, str(native/'scanner_acquire.c'),
                    str(ROOT/'test_scanner_acquire.c'), '-o', str(binary)]
            result = subprocess.run(args, capture_output=True, timeout=45)
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors='replace'))
            result = subprocess.run([str(binary)], capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors='replace'))
            self.assertEqual(result.stdout, b'12 native acquisition groups passed; synthetic frames only\n')
            self.assertFalse(result.stderr)

    def test_optimized(self):
        self.check(['-O2'])

    def test_asan_ubsan(self):
        self.check(['-O1', '-fsanitize=address,undefined', '-fno-omit-frame-pointer'])


if __name__ == '__main__':
    unittest.main()
