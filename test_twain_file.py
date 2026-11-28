"""Core + real Win32 file adapter with synthetic APIs; no files are created."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent
STEMS = ('twain_core', 'twain_scan_settings', 'twain_dib', 'twain_file', 'twain_bmp', 'twain_file_win32')
CASES = ('normal', 'short', 'write-fail', 'zero-write', 'overcount', 'create-fail', 'close-fail', 'alloc-fail',
         'temp-path-fail', 'temp-name-fail', 'convert-fail', 'prepare-close-fail', 'free-fail', 'partial-fail', 'row-fail')


class File(unittest.TestCase):
    def check(self, flags):
        with tempfile.TemporaryDirectory(prefix='m1136-file-') as temporary:
            native = ROOT/'driver_reimplementation/native'
            binary = Path(temporary)/'test'
            args = [shutil.which('cc'), '-std=c11', '-Wall', '-Wextra', '-Werror', '-DSW_TEST_API', '-I'+str(native), *flags,
                    *[str(native/(stem+'.c')) for stem in STEMS], str(ROOT/'test_twain_file.c'), '-o', str(binary)]
            result = subprocess.run(args, capture_output=True, timeout=45)
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors='replace'))
            for case in CASES:
                with self.subTest(case=case):
                    result = subprocess.run([str(binary), case], capture_output=True, timeout=30)
                    self.assertEqual(result.returncode, 0, result.stderr.decode(errors='replace'))
                    self.assertEqual(result.stdout, (case+' file transfer passed; synthetic API only\n').encode())
                    self.assertFalse(result.stderr)

    def test_optimized(self):
        self.check(['-O2'])

    def test_asan_ubsan(self):
        self.check(['-O1', '-fsanitize=address,undefined', '-fno-omit-frame-pointer'])


if __name__ == '__main__':
    unittest.main()
