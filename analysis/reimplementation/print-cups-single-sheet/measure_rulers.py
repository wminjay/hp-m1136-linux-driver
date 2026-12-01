#!/usr/bin/env python3
"""Measure the A4 sample's ruler spans, optionally with same-image reference ticks."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import median

from PIL import Image


THRESHOLDS = (96, 128, 160)
RADIUS = 8
MIN_REFERENCE_PIXELS = 32
NOMINAL_MM_PER_PIXEL = 25.4 / 600
PRINT_RASTER_SPANS = {'horizontal': 2363, 'vertical': 2362}


def tick_center(image, x, y, horizontal_ruler, threshold):
    """Local stroke center, selected on the free half of an outer tick."""
    radius = RADIUS
    bounds = x - radius, y - radius, x + radius + 1, y + radius + 1
    if min(bounds[:2]) < 0 or bounds[2] > image.width or bounds[3] > image.height:
        raise ValueError('Tick window is outside the image')
    patch = image.crop(bounds).convert('L')
    if not horizontal_ruler:
        patch = patch.transpose(Image.Transpose.TRANSPOSE)
    pixels = patch.load()
    centers = []
    for along in range(patch.height):
        ink = [across for across in range(patch.width) if pixels[across, along] < threshold]
        if (ink and 0 < ink[0] <= ink[-1] < patch.width - 1 and
                len(ink) == ink[-1] - ink[0] + 1 and len(ink) <= 10):
            centers.append((ink[0] + ink[-1]) / 2)
    if len(centers) < 13 or max(centers) - min(centers) > 6:
        raise ValueError('Tick window lacks an isolated stroke; mark the free half of the long tick')
    offset = median(centers) - radius
    return (x + offset, y) if horizontal_ruler else (x, y + offset)


def pixel_span(image, points, axis):
    horizontal = axis == 'horizontal'
    x0, y0, x1, y1 = points
    dx, dy = abs(x1 - x0), abs(y1 - y0)
    normal, lateral = (dx, dy) if horizontal else (dy, dx)
    if normal < 4 * max(lateral, RADIUS):
        raise ValueError(f'Mark opposite ends of the {axis} ruler with the page upright')
    samples = {}
    for threshold in THRESHOLDS:
        a = tick_center(image, x0, y0, horizontal, threshold)
        b = tick_center(image, x1, y1, horizontal, threshold)
        samples[threshold] = dict(center_pixels=(a, b), length_pixels=math.dist(a, b))
    length = samples[128]['length_pixels']
    lengths = [sample['length_pixels'] for sample in samples.values()]
    return dict(samples=samples, length_pixels=length, threshold_range_pixels=(min(lengths), max(lengths)))


def span(image, points, axis):
    result = pixel_span(image, points, axis)
    length = result['length_pixels']
    expected = PRINT_RASTER_SPANS[axis]
    return dict(result, nominal_mm=length * NOMINAL_MM_PER_PIXEL,
                reference_print_raster_pixels=expected,
                combined_scale_error_percent=100 * (length / expected - 1))


def endpoints(points):
    x0, y0, x1, y1 = points
    return (x0, y0), (x1, y1)


def reference_scale(image, marks, reference, axis, target, length_mm, tolerance_mm):
    """Separate print and scan scales using same-image, per-axis reference ticks."""
    if (not math.isfinite(length_mm) or not math.isfinite(tolerance_mm) or
            not 1 <= length_mm <= 400 or not 0 < tolerance_mm < length_mm):
        raise ValueError('Reference length must be between 1 and 400 mm with a smaller positive tolerance')
    if any(max(abs(a[0] - b[0]), abs(a[1] - b[1])) <= 2 * RADIUS
           for a in endpoints(marks) for b in endpoints(reference)):
        raise ValueError('Reference and printed tick windows must not overlap')
    ref = pixel_span(image, reference, axis)
    r = ref['length_pixels']
    if r < MIN_REFERENCE_PIXELS:
        raise ValueError('Reference span is too short')
    # Compare directions modulo 180 degrees, using the fitted stroke centers.
    def direction(sample):
        (x0, y0), (x1, y1) = sample['samples'][128]['center_pixels']
        return math.atan2(y1 - y0, x1 - x0)

    angle = abs(math.remainder(direction(ref) - direction(target), math.pi))
    if angle > math.radians(3):
        raise ValueError('Printed and reference spans must be aligned within 3 degrees')
    p = target['length_pixels']
    p_min, p_max = target['threshold_range_pixels']
    r_min, r_max = ref['threshold_range_pixels']
    low, high = length_mm - tolerance_mm, length_mm + tolerance_mm
    measured = p * length_mm / r
    nominal = target['reference_print_raster_pixels'] * NOMINAL_MM_PER_PIXEL
    return dict(
        printed_mark_pixels=endpoints(marks), reference_mark_pixels=endpoints(reference),
        reference_length_mm=length_mm, reference_tolerance_mm=tolerance_mm, reference=ref,
        direction_difference_deg=math.degrees(angle), scan_dpi_estimate=r * 25.4 / length_mm,
        scan_dpi_reference_and_threshold_bounds=(r_min * 25.4 / high, r_max * 25.4 / low),
        print_span_estimate_mm=measured, print_span_reference_and_threshold_bounds_mm=(p_min * low / r_max, p_max * high / r_min),
        print_scale_error_vs_rendered_raster_percent=100 * (measured / nominal - 1),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    for name in PRINT_RASTER_SPANS:
        parser.add_argument('--' + name, type=int, required=True, nargs=4, metavar=('X0', 'Y0', 'X1', 'Y1'))
        parser.add_argument(f'--{name}-reference', type=int, nargs=4, metavar=('X0', 'Y0', 'X1', 'Y1'),
                            help=f'two independently measured {name} reference ticks, in the same image')
        parser.add_argument(f'--{name}-reference-mm', type=float, nargs=2, metavar=('LENGTH', 'TOLERANCE'),
                            help='independent interval length and positive tolerance in mm')
    args = parser.parse_args()
    for name in PRINT_RASTER_SPANS:
        if (getattr(args, name + '_reference') is None) != (getattr(args, name + '_reference_mm') is None):
            parser.error(f'--{name}-reference and --{name}-reference-mm must be supplied together')
    try:
        with args.image.open('rb') as source:
            digest = hashlib.file_digest(source, 'sha256').hexdigest()
            source.seek(0)
            with Image.open(source) as image:
                if image.format not in ('PNG', 'PPM') or image.mode not in ('L', 'RGB') or image.width * image.height > 36 * 1024**2:
                    raise ValueError('Expected one bounded, unscaled 8-bit PGM, PPM or PNG')
                measurements = {name: span(image, getattr(args, name), name) for name in PRINT_RASTER_SPANS}
                result = dict(image_sha256=digest, image_pixels=image.size, assumed_scan_dpi=600,
                              metrologically_calibrated=False, rulers=measurements)
                estimates = {}
                for name, measured in measurements.items():
                    reference = getattr(args, name + '_reference')
                    if reference is not None:
                        estimates[name] = reference_scale(image, getattr(args, name), reference, name,
                                                          measured, *getattr(args, name + '_reference_mm'))
                if estimates:
                    result['same_image_reference_estimates'] = estimates
                    result['reference_scope'] = ('User-supplied reference dimensions; bounds cover reference tolerance '
                                                 'and threshold variation only, not placement, skew or local distortion.')
    except (OSError, ValueError) as exc:
        parser.exit(2, f'{exc}\n')
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
