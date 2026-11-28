"""Live Source ownership against a real pthread and native raw scanner parser."""
from pathlib import Path
import shutil, subprocess, tempfile, unittest
ROOT = Path(__file__).resolve().parent
CASES = ('release-fail', 'discard-fail', 'duplicate', 'snapshot', 'invalid-page',
         'guard-fail', 'timeout', 'reset', 'end-before-transfer', 'disable', 'close')
CASES += tuple('metadata-' + str(i) for i in (1, 2, 3, 4, 5, 6, 7, 10, 11, 12, 13, 14))
LIFECYCLES = ('empty', 'memory-cancel', 'partial-reset', 'worker-error', 'ui-cancel', 'late-end', 'join-race', 'repeat')

class Live(unittest.TestCase):
    def check(self, flags):
        with tempfile.TemporaryDirectory(prefix='m1136-live-') as td:
            n = ROOT / 'driver_reimplementation/native'
            binary = Path(td) / 'live'
            stems = ('twain_core', 'twain_scan_settings', 'twain_dib', 'twain_file',
                     'twain_publication', 'scanner_acquire')
            r = subprocess.run([shutil.which('cc'), '-std=c11', '-Wall', '-Wextra', '-Werror',
                '-pthread', *flags, '-I' + str(n), *[str(n / (s + '.c')) for s in stems],
                str(ROOT / 'test_twain_live.c'), '-o', str(binary)], capture_output=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr.decode(errors='replace'))
            for case in ('matrix', 'channel', *CASES, *LIFECYCLES):
                with self.subTest(case=case):
                    r = subprocess.run([str(binary), case], capture_output=True, timeout=45)
                    self.assertEqual(r.returncode, 0, r.stderr.decode(errors='replace'))
                    expected = ('48 live TWAIN flows passed; raw frames, real pthreads, four formats, three transfers\n'
                                if case == 'matrix' else
                                '4 publication channel groups passed; FIFO, alias, budget, ownership, counters, guards\n'
                                if case == 'channel' else case + ' live publication ' +
                                ('lifecycle' if case in LIFECYCLES else 'ownership') + ' passed\n')
                    self.assertEqual(r.stdout, expected.encode())
                    self.assertFalse(r.stderr)
    def test_optimized(self): self.check(['-O2'])
    def test_sanitizers(self): self.check(['-O1', '-fsanitize=address,undefined', '-fno-omit-frame-pointer'])

if __name__ == '__main__': unittest.main()
