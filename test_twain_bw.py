"""BW1 core, real converters and independent Pillow decoding; no device I/O."""
from pathlib import Path
import ctypes as C
import io
import random
import shutil
import struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent
NATIVE = ROOT / 'driver_reimplementation/native'


class Page(C.Structure):
    _fields_ = [('data', C.c_void_p), ('lease', C.c_void_p),
                *[(n, C.c_uint32) for n in ('bytes', 'width', 'height', 'stride', 'xdpi', 'ydpi')],
                ('pixel_type', C.c_uint16)]


class BW(unittest.TestCase):
    def scenarios(self, flags):
        with tempfile.TemporaryDirectory(prefix='m1136-bw-') as tmp:
            binary = Path(tmp) / 'fixture'
            args = [shutil.which('cc'), '-std=c11', '-Wall', '-Wextra', '-Werror', *flags,
                    '-I' + str(NATIVE), *(str(NATIVE / (s + '.c')) for s in
                    ('twain_core', 'twain_scan_settings', 'twain_dib', 'twain_file', 'twain_bmp')),
                    str(ROOT / 'test_twain_bw.c'), '-o', str(binary)]
            r = subprocess.run(args, capture_output=True, timeout=45)
            self.assertEqual(r.returncode, 0, r.stderr.decode())
            r = subprocess.run([str(binary)], capture_output=True, timeout=45)
            self.assertEqual(r.returncode, 0, r.stderr.decode())
            self.assertEqual(r.stdout, b'10 TWAIN BW groups passed; synthetic pixels only\n')
            self.assertFalse(r.stderr)

    def test_optimized(self):
        self.scenarios(['-O2'])

    def test_sanitizers(self):
        self.scenarios(['-O1', '-fsanitize=address,undefined', '-fno-omit-frame-pointer'])

    def test_independent_decoding_and_thresholds(self):
        from PIL import Image
        with tempfile.TemporaryDirectory(prefix='m1136-bw-decoder-') as tmp:
            library = Path(tmp) / 'converters.so'
            r = subprocess.run([shutil.which('cc'), '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', '-shared', '-fPIC',
                                '-I' + str(NATIVE), str(NATIVE / 'twain_dib.c'), str(NATIVE / 'twain_bmp.c'), '-o', str(library)], capture_output=True, timeout=45)
            self.assertEqual(r.returncode, 0, r.stderr.decode())
            lib = C.CDLL(str(library))
            lib.tw_bw_pack_gray.argtypes = [C.POINTER(Page), C.c_void_p, C.c_uint32, C.c_uint16]
            lib.tw_dib_size.argtypes = [C.POINTER(Page), C.POINTER(C.c_uint32)]
            lib.tw_dib_encode.argtypes = [C.POINTER(Page), C.c_void_p, C.c_uint32]
            sink_type = C.CFUNCTYPE(C.c_uint16, C.c_void_p, C.c_void_p, C.c_uint32)
            lib.tw_bmp_encode.argtypes = [C.POINTER(Page), C.c_void_p, C.c_uint32, C.c_void_p, sink_type]
            rng = random.Random(1136)
            cases = 0
            for width in (1, 2, 3, 7, 8, 9, 13, 31, 32, 33, 255):
                for height in (1, 2, 9):
                    values = rng.randbytes(width * height)
                    stride = width + 5
                    source = b''.join(values[y*width:(y+1)*width] + b'\xe7'*5 for y in range(height))
                    src = C.create_string_buffer(source)
                    dpi = (75, 150, 1200)[height % 3]
                    gray = Page(C.addressof(src), C.addressof(src), len(source), width, height, stride, dpi, dpi, 1)
                    bw_stride = ((width + 31) // 32) * 4
                    for threshold in (0, 127, 128, 255):
                        target = (C.c_ubyte * (bw_stride*height+16))(*([0xa5]*(bw_stride*height+16)))
                        self.assertEqual(lib.tw_bw_pack_gray(C.byref(gray), target, bw_stride*height, threshold), 0)
                        self.assertEqual(bytes(target[-16:]), b'\xa5'*16)
                        self.assertEqual(src.raw[:len(source)], source)
                        page = Page(C.addressof(target), C.addressof(target), bw_stride*height, width, height, bw_stride, dpi, dpi, 0)
                        size = C.c_uint32()
                        self.assertEqual(lib.tw_dib_size(C.byref(page), C.byref(size)), 0)
                        dib = (C.c_ubyte * size.value)()
                        self.assertEqual(lib.tw_dib_encode(C.byref(page), dib, size.value), 0)
                        raw = bytes(dib)
                        bmp = b'BM' + struct.pack('<IHHI', len(raw)+14, 0, 0, 62) + raw
                        expected = bytes(255 if v >= threshold else 0 for v in values)
                        decoded = Image.open(io.BytesIO(bmp)); decoded.load()
                        self.assertEqual((decoded.size, decoded.convert('L').tobytes()), ((width, height), expected))
                        chunks = []
                        @sink_type
                        def sink(context, data, count):
                            chunks.append(C.string_at(data, count)); return 0
                        scratch = (C.c_ubyte * (width*3+4))()
                        self.assertEqual(lib.tw_bmp_encode(C.byref(page), scratch, len(scratch), None, sink), 0)
                        decoded = Image.open(io.BytesIO(b''.join(chunks))); decoded.load()
                        self.assertEqual((decoded.size, decoded.convert('L').tobytes()), ((width, height), expected))
                        cases += 1
            self.assertEqual(cases, 132)


if __name__ == '__main__':
    unittest.main()
