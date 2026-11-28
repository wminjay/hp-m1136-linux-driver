"""Real capture/USB/parser/transform provider against retained baseline bytes."""
from pathlib import Path
import hashlib, json, shutil, subprocess, tempfile, unittest
from test_capture_win32 import STEMS
ROOT = Path(__file__).resolve().parent
HERE = ROOT / 'analysis/reimplementation/scan-live-provider'

class Provider(unittest.TestCase):
    def check(self, flags):
        rows = json.loads((HERE / 'legacy-provider-references.json').read_bytes())['rows']
        gold = (HERE / 'legacy-provider-references.bin').read_bytes()
        self.assertEqual(len(rows), 48)
        with tempfile.TemporaryDirectory(prefix='m1136-live-provider-') as td:
            n = ROOT / 'driver_reimplementation/native'; binary = Path(td) / 'provider'
            r = subprocess.run([shutil.which('cc'), '-std=c11', '-Wall', '-Wextra', '-Werror',
                '-ffp-contract=off', '-DSW_TEST_API', '-pthread', *flags, '-I' + str(n),
                *[str(n / (s + '.c')) for s in STEMS], str(ROOT / 'test_scan_live_provider.c'),
                '-o', str(binary)], capture_output=True, timeout=90)
            self.assertEqual(r.returncode, 0, r.stderr.decode(errors='replace'))
            for row in rows:
                expected = gold[row['offset']:row['offset'] + row['bytes']]
                self.assertEqual(hashlib.sha256(expected).hexdigest(), row['sha256'])
                for mode in ('stream', 'legacy'):
                    with self.subTest(mode=mode, parameters=row['parameters']):
                        r = subprocess.run([str(binary), mode, *map(str, row['parameters'])], capture_output=True, timeout=30)
                        self.assertEqual(r.returncode, 0, r.stderr.decode(errors='replace'))
                        self.assertFalse(r.stderr); self.assertEqual(r.stdout, expected)
            for pixel in range(4):
                for method in (0, 2):
                    with self.subTest(mode='threaded', pixel=pixel, method=method):
                        row = next(r for r in rows if r['parameters'] == [pixel, method, 1])
                        r = subprocess.run([str(binary), 'threaded', str(pixel), str(method), '1'], capture_output=True, timeout=30)
                        self.assertEqual(r.returncode, 0, r.stderr.decode(errors='replace'))
                        self.assertFalse(r.stderr); self.assertEqual(r.stdout, gold[row['offset']:row['offset'] + row['bytes']])
            for mode in ('empty', *('failure-' + str(i) for i in range(1, 8))):
                with self.subTest(mode=mode):
                    r = subprocess.run([str(binary), mode, '1', '2', '0'], capture_output=True, timeout=30)
                    self.assertEqual(r.returncode, 0, r.stderr.decode(errors='replace'))
                    self.assertFalse(r.stdout); self.assertFalse(r.stderr)
    def test_optimized(self): self.check(['-O2'])
    def test_sanitizers(self): self.check(['-O1', '-fsanitize=address,undefined', '-fno-omit-frame-pointer'])

if __name__ == '__main__': unittest.main()
