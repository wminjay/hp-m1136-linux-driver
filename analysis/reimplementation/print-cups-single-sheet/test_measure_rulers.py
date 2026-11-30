import math
import unittest

from PIL import Image, ImageDraw, ImageFilter

from measure_rulers import span, tick_center


class RulerMeasurements(unittest.TestCase):
    def test_tilt_faint_ink_off_center_marks_and_speckles(self):
        size = (3300, 3400)
        angle = 2.5
        image = Image.new('L', size, 238)
        draw = ImageDraw.Draw(image)
        horizontal = ((420, 470), (2837, 470))
        vertical = ((500, 650), (500, 2951))
        for x, y in horizontal:
            draw.line((x, y - 45, x, y + 45), fill=45, width=6)
        for x, y in vertical:
            draw.line((x - 45, y, x + 45, y), fill=60, width=5)
        rotated = image.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor=238)
        blurred = rotated.filter(ImageFilter.GaussianBlur(radius=0.65))
        sine, cosine = math.sin(math.radians(angle)), math.cos(math.radians(angle))
        cx, cy = (side / 2 for side in size)

        def tilted(x, y):
            return (round(cx + (x - cx) * cosine + (y - cy) * sine),
                    round(cy - (x - cx) * sine + (y - cy) * cosine))

        for axis, ends, expected in (('horizontal', horizontal, 2417), ('vertical', vertical, 2301)):
            with self.subTest(axis=axis):
                a, b = [tilted(*point) for point in ends]
                first, last = ((a[0] + 4, a[1] - 3), (b[0] - 3, b[1] + 4))
                blurred.putpixel((first[0] + 6, first[1] + 1), 20)
                blurred.putpixel((last[0] + 6, last[1] - 1), 20)
                found = span(blurred.convert('RGB'), (*first, *last), axis)
                self.assertLess(abs(found['length_pixels'] - expected), 2)
                low, high = found['threshold_range_pixels']
                self.assertLessEqual(high - low, 1.5)

    def test_clipped_or_ambiguous_strokes_are_rejected(self):
        image = Image.new('L', (40, 40), 255)
        with self.assertRaisesRegex(ValueError, 'outside the image'):
            tick_center(image, 3, 20, True, 128)
        with self.assertRaisesRegex(ValueError, 'isolated stroke'):
            tick_center(image, 20, 20, True, 128)
        draw = ImageDraw.Draw(image)
        draw.line((20, 2, 20, 37), fill=0, width=3)
        draw.line((26, 2, 26, 37), fill=0, width=2)
        with self.assertRaisesRegex(ValueError, 'isolated stroke'):
            tick_center(image, 20, 20, True, 128)


if __name__ == '__main__':
    unittest.main()
