"""Decode actual streaming file output independently; synthetic pixels only."""
import ctypes as C
import io
from pathlib import Path
import random
import shutil
import struct
import subprocess
import tempfile
import unittest
from PIL import Image
from test_twain_dib_reference import Page

ROOT = Path(__file__).resolve().parent
SINK = C.CFUNCTYPE(C.c_uint16, C.c_void_p, C.c_void_p, C.c_uint32)


class Reference(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix='m1136-bmp-reference-')
        native = ROOT/'driver_reimplementation/native'
        library = Path(cls.temporary.name)/'encoder.so'
        result = subprocess.run([shutil.which('cc'), '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', '-shared', '-fPIC',
                                 '-I'+str(native), str(native/'twain_bmp.c'), '-o', str(library)], capture_output=True, timeout=45)
        if result.returncode:
            raise RuntimeError(result.stderr.decode())
        cls.library = C.CDLL(str(library))
        cls.library.tw_bmp_size.argtypes = [C.POINTER(Page), C.POINTER(C.c_uint32), C.POINTER(C.c_uint32)]
        cls.library.tw_bmp_size.restype = C.c_uint16
        cls.library.tw_bmp_encode.argtypes = [C.POINTER(Page), C.c_void_p, C.c_uint32, C.c_void_p, SINK]
        cls.library.tw_bmp_encode.restype = C.c_uint16

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def test_bmp_24bit_stream_pixels_and_first_failure(self):
        generator = random.Random(1136)
        cases = 0
        for pixel in (1, 2):
            components = 1 if pixel == 1 else 3
            for width in (1, 2, 3, 4, 5, 7, 31, 150):
                for height in (1, 2, 3, 9):
                    for dpi in (75, 150, 1200):
                        with self.subTest(pixel=pixel, width=width, height=height, dpi=dpi):
                            packed = generator.randbytes(width*height*components)
                            source = b''.join(packed[y*width*components:(y+1)*width*components]+b'\xe7'*5 for y in range(height))
                            buffer = C.create_string_buffer(source)
                            page = Page(C.addressof(buffer), C.addressof(buffer), len(source), width, height, width*components+5, dpi, dpi, pixel)
                            total = C.c_uint32();stride = C.c_uint32()
                            self.assertEqual(self.library.tw_bmp_size(C.byref(page), C.byref(total), C.byref(stride)), 0)
                            self.assertEqual(stride.value, ((3*width+3)//4)*4)
                            row = (C.c_ubyte*(stride.value+16))(*([0xa5]*(stride.value+16)))
                            chunks = []

                            @SINK
                            def sink(context, data, size):
                                chunks.append(C.string_at(data, size))
                                return 0

                            self.assertEqual(self.library.tw_bmp_encode(C.byref(page), row, stride.value, None, sink), 0)
                            self.assertEqual(bytes(row[stride.value:]), b'\xa5'*16)
                            self.assertEqual(buffer.raw[:len(source)], source)
                            self.assertEqual([len(part) for part in chunks], [54]+[stride.value]*height)
                            bmp = b''.join(chunks)
                            self.assertEqual(len(bmp), total.value)
                            self.assertEqual(struct.unpack('<2sIHHI', bmp[:14]), (b'BM', len(bmp), 0, 0, 54))
                            self.assertEqual(struct.unpack_from('<H', bmp, 28), (24,))
                            for y in range(height):
                                self.assertEqual(bmp[54+y*stride.value+width*3:54+(y+1)*stride.value], b'\0'*(stride.value-width*3))
                            expected = packed if pixel == 2 else b''.join(bytes((value,))*3 for value in packed)
                            with Image.open(io.BytesIO(bmp)) as decoded:
                                decoded.load();self.assertEqual(decoded.mode, 'RGB')
                                self.assertEqual(decoded.size, (width, height))
                                self.assertEqual(decoded.tobytes(), expected)
                                self.assertAlmostEqual(decoded.info['dpi'][0], dpi, delta=0.014)
                            stopped = []

                            @SINK
                            def fail_first(context, data, size):
                                stopped.append(size)
                                return 22

                            self.assertEqual(self.library.tw_bmp_encode(C.byref(page), row, stride.value, None, fail_first), 22)
                            self.assertEqual(stopped, [54])
                            cases += 1
        self.assertEqual(cases, 192)


if __name__ == '__main__':
    unittest.main()
