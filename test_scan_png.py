import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from tools.check_scan_png import check
from tools.normalize_scan_png import normalize


def chunk(kind, data):
    return struct.pack('>I', len(data))+kind+data+struct.pack('>I', zlib.crc32(kind+data))


def sample(extra=b''):
    header = struct.pack('>IIBBBBB', 2, 2, 8, 0, 0, 0, 0)
    rows = b'\x00\x04\xff\x00\x80\xc8'
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR', header)+chunk(b'IDAT', zlib.compress(rows)+extra)+chunk(b'IEND', b'')


class ScanPNGTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.src = Path(self.tmp.name)/'source.png'
        self.dest = Path(self.tmp.name)/'verified.png'

    def test_valid_image(self):
        self.src.write_bytes(sample())
        r = check(self.src)
        self.assertTrue(r['pixel_stream_complete'])
        self.assertEqual((r['width'], r['height'], r['gray_min'], r['gray_max']), (2, 2, 4, 255))

    def test_detect_post_zlib_tail(self):
        self.src.write_bytes(sample(b'excess'))
        with self.assertRaises(ValueError):
            check(self.src)

    def test_normalize_preserves_original_and_pixels(self):
        original = sample(b'excess')
        self.src.write_bytes(original)
        report = normalize(self.src, self.dest)
        self.assertEqual(report['discarded_post_zlib_bytes'], 6)
        self.assertEqual(self.src.read_bytes(), original)
        self.assertEqual(self.dest.read_bytes(), sample())
        self.assertTrue(check(self.dest)['crc_all_valid'])

    def test_refuse_bad_crc(self):
        data = bytearray(sample())
        data[-1] ^= 1
        self.src.write_bytes(data)
        with self.assertRaises(ValueError):
            check(self.src)
        with self.assertRaises(ValueError):
            normalize(self.src, self.dest)

    def test_never_overwrite_existing_destination(self):
        self.src.write_bytes(sample())
        self.dest.write_bytes(b'keep')
        with self.assertRaises(FileExistsError):
            normalize(self.src, self.dest)
        self.assertEqual(self.dest.read_bytes(), b'keep')


if __name__ == '__main__':
    unittest.main()
