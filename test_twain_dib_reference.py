"""Independently decode synthetic C-generated DIBs using Pillow's BMP decoder."""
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

ROOT = Path(__file__).resolve().parent


class Page(C.Structure):
    _fields_ = [('data', C.c_void_p), ('lease', C.c_void_p),
                *[(name, C.c_uint32) for name in ('bytes', 'width', 'height', 'stride', 'xdpi', 'ydpi')],
                ('pixel_type', C.c_uint16)]


class Reference(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix='m1136-dib-decoder-')
        native = ROOT/'driver_reimplementation/native'
        library = Path(cls.temporary.name)/'encoder.so'
        result = subprocess.run([shutil.which('cc'), '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', '-shared', '-fPIC',
                                 '-I'+str(native), str(native/'twain_dib.c'), '-o', str(library)], capture_output=True, timeout=45)
        if result.returncode:
            raise RuntimeError(result.stderr.decode())
        cls.library = C.CDLL(str(library))
        cls.library.tw_dib_size.argtypes = [C.POINTER(Page), C.POINTER(C.c_uint32)]
        cls.library.tw_dib_size.restype = C.c_uint16
        cls.library.tw_dib_encode.argtypes = [C.POINTER(Page), C.c_void_p, C.c_uint32]
        cls.library.tw_dib_encode.restype = C.c_uint16

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def test_decoder_preserves_pixels_resolution_orientation_and_padding(self):
        generator = random.Random(1136)
        cases = 0
        for pixel in (1, 2):
            components = 1 if pixel == 1 else 3
            for width in (1, 2, 3, 4, 5, 7, 31, 150):
                for height in (1, 2, 3, 9):
                    for dpi in (75, 150, 1200):
                        with self.subTest(pixel=pixel, width=width, height=height, dpi=dpi):
                            packed = generator.randbytes(width*height*components)
                            stride = width*components+5
                            source = b''.join(packed[y*width*components:(y+1)*width*components]+b'\xe7'*5 for y in range(height))
                            buffer = C.create_string_buffer(source)
                            page = Page(C.addressof(buffer), C.addressof(buffer), len(source), width, height, stride, dpi, dpi, pixel)
                            size = C.c_uint32()
                            self.assertEqual(self.library.tw_dib_size(C.byref(page), C.byref(size)), 0)
                            output = (C.c_ubyte*(size.value+16))(*([0xa5]*(size.value+16)))
                            self.assertEqual(self.library.tw_dib_encode(C.byref(page), output, size.value), 0)
                            self.assertEqual(bytes(output[size.value:]), b'\xa5'*16)
                            self.assertEqual(buffer.raw[:len(source)], source)
                            dib = bytes(output[:size.value])
                            row_size = ((width*components+3)//4)*4
                            palette = 1024 if pixel == 1 else 0
                            ppm = int(dpi/0.0254+0.5)
                            self.assertEqual(struct.unpack('<IiiHHIIiiII', dib[:40]),
                                             (40, width, height, 1, components*8, 0, row_size*height, ppm, ppm, 256 if pixel == 1 else 0, 0))
                            for y in range(height):
                                end = 40+palette+y*row_size+width*components
                                self.assertEqual(dib[end:40+palette+(y+1)*row_size], b'\0'*(row_size-width*components))
                            bmp = struct.pack('<2sIHHI', b'BM', 14+len(dib), 0, 0, 14+40+palette)+dib
                            with Image.open(io.BytesIO(bmp)) as decoded:
                                decoded.load()
                                self.assertEqual(decoded.size, (width, height))
                                self.assertEqual(decoded.convert('L' if pixel == 1 else 'RGB').tobytes(), packed)
                                self.assertAlmostEqual(decoded.info['dpi'][0], dpi, delta=0.014)
                            cases += 1
        self.assertEqual(cases, 192)


if __name__ == '__main__':
    unittest.main()
