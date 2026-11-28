"""Actual Win32 stream owner/channel/module code against real pthread APIs."""
from pathlib import Path
import shutil, subprocess, tempfile, unittest
ROOT = Path(__file__).resolve().parent
CASES = ('matrix', 'backpressure', 'byte-budget', 'cache-error', 'heap-fail', 'post-fail', 'free-fail', 'module-fail',
         'provider-error', 'reset', 'close', 'thread-fail', 'event-fail-1', 'event-fail-2',
         'event-fail-3', 'critical-fail-1', 'critical-fail-2')
CASES += ('signal-changed', 'signal-space', 'signal-cancel', 'reset-changed',
          'close-thread', 'close-cancel', 'close-changed', 'close-space')
CASES += ('preview-gray','preview-rgb','preview-cancel','preview-error')
class NativeStream(unittest.TestCase):
    def check(self, flags):
        with tempfile.TemporaryDirectory(prefix='m1136-native-stream-') as td:
            n = ROOT / 'driver_reimplementation/native'; binary = Path(td) / 'test'
            stems = ('twain_core', 'twain_scan_settings', 'twain_dib', 'twain_file',
                     'twain_async_win32', 'twain_stream_win32', 'twain_publication')
            r = subprocess.run([shutil.which('cc'), '-std=c11', '-Wall', '-Wextra', '-Werror',
                '-DSW_TEST_API', '-pthread', *flags, '-I' + str(n), *[str(n / (s + '.c')) for s in stems],
                str(ROOT / 'test_twain_stream_win32.c'), '-o', str(binary)], capture_output=True, timeout=90)
            self.assertEqual(r.returncode, 0, r.stderr.decode(errors='replace'))
            for case in CASES:
                with self.subTest(case=case):
                    r = subprocess.run([str(binary), case], capture_output=True, timeout=45)
                    self.assertEqual(r.returncode, 0, r.stderr.decode(errors='replace'))
                    expected = '24 native bound stream ownership flows passed\n' if case == 'matrix' else case + ' native bound stream ownership passed\n'
                    self.assertEqual(r.stdout, expected.encode()); self.assertFalse(r.stderr)
    def test_optimized(self): self.check(['-O2'])
    def test_sanitizers(self): self.check(['-O1', '-fsanitize=address,undefined', '-fno-omit-frame-pointer'])
if __name__ == '__main__': unittest.main()
