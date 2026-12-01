import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image, ImageDraw, ImageFilter

from measure_rulers import reference_scale, span, tick_center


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

    def scale_fixture(self):
        image = Image.new('L', (2700, 2700), 255)
        draw = ImageDraw.Draw(image)
        horizontal = (100, 150, 2440, 150)     # 2340 px; 97.5 mm at 24 px/mm
        h_ref = (500, 220, 1700, 220)          # 1200 px; 50 mm
        vertical = (150, 350, 150, 2610)       # 2260 px; 98.2609 mm at 23 px/mm
        v_ref = (220, 750, 220, 1900)          # 1150 px; 50 mm
        tilted = (500, 300, 1700, 400)
        for points, across in ((horizontal, True), (h_ref, True), (vertical, False), (v_ref, False), (tilted, True)):
            for x, y in zip(points[::2], points[1::2]):
                dx, dy = (0, 20) if across else (20, 0)
                draw.line((x - dx, y - dy, x + dx, y + dy), fill=0, width=3)
        return image, horizontal, h_ref, vertical, v_ref, tilted

    def test_same_image_reference_separates_the_two_axes(self):
        image, horizontal, h_ref, vertical, v_ref, _ = self.scale_fixture()
        for axis, points, ref, dpi, mm in (
            ('horizontal', horizontal, h_ref, 24 * 25.4, 2340 / 24),
            ('vertical', vertical, v_ref, 23 * 25.4, 2260 / 23),
        ):
            with self.subTest(axis=axis):
                target = span(image, points, axis)
                estimate = reference_scale(image, points, ref[2:] + ref[:2], axis, target, 50, .1)
                self.assertAlmostEqual(estimate['scan_dpi_estimate'], dpi)
                self.assertAlmostEqual(estimate['print_span_estimate_mm'], mm)
                self.assertNotAlmostEqual(estimate['print_span_estimate_mm'], target['nominal_mm'])
                for key, middle in (('scan_dpi_reference_and_threshold_bounds', dpi),
                                    ('print_span_reference_and_threshold_bounds_mm', mm)):
                    lower, upper = estimate[key]
                    self.assertLess(lower, middle)
                    self.assertLess(middle, upper)

    def test_bad_reference_is_rejected(self):
        image, points, ref, _, _, tilted = self.scale_fixture()
        target = span(image, points, 'horizontal')
        with self.assertRaisesRegex(ValueError, 'must not overlap'):
            reference_scale(image, points, points, 'horizontal', target, 50, .1)
        with self.assertRaisesRegex(ValueError, 'within 3 degrees'):
            reference_scale(image, points, tilted, 'horizontal', target, 50, .1)
        for length, tolerance in ((float('nan'), .1), (50, float('inf')), (50, 0), (10, 10), (450, .1)):
            with self.subTest(length=length, tolerance=tolerance), self.assertRaises(ValueError):
                reference_scale(image, points, ref, 'horizontal', target, length, tolerance)

    def test_cli_allows_an_independent_reference_for_only_one_axis(self):
        image, points, ref, vertical, _, _ = self.scale_fixture()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'verified.pgm'
            image.save(path)
            args = [sys.executable, str(Path(__file__).with_name('measure_rulers.py')), str(path),
                    '--horizontal', *map(str, points), '--vertical', *map(str, vertical)]
            normal = json.loads(subprocess.check_output(args))
            self.assertEqual(normal['image_sha256'], hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertNotIn('same_image_reference_estimates', normal)
            ref_args = [*args, '--horizontal-reference', *map(str, ref)]
            failed = subprocess.run(ref_args, capture_output=True)
            self.assertEqual(failed.returncode, 2)
            self.assertIn(b'must be supplied together', failed.stderr)
            result = json.loads(subprocess.check_output([*ref_args, '--horizontal-reference-mm', '50', '0.1']))
            self.assertEqual(result['rulers'], normal['rulers'])
            self.assertFalse(result['metrologically_calibrated'])
            self.assertEqual(set(result['same_image_reference_estimates']), {'horizontal'})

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
