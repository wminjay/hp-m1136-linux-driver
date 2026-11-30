#!/usr/bin/env python3
"""Measure the two 100 mm ruler spans in an existing verified 600 dpi image."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import median

from PIL import Image


THRESHOLDS = (96, 128, 160)
RADIUS = 8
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


def span(image, points, axis):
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
    expected = PRINT_RASTER_SPANS[axis]
    return dict(samples=samples, length_pixels=length, nominal_mm=length * NOMINAL_MM_PER_PIXEL,
                threshold_range_pixels=(min(lengths), max(lengths)),
                reference_print_raster_pixels=expected,
                combined_scale_error_percent=100 * (length / expected - 1))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    for name in PRINT_RASTER_SPANS:
        parser.add_argument('--' + name, type=int, required=True, nargs=4, metavar=('X0', 'Y0', 'X1', 'Y1'))
    args = parser.parse_args()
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
    except (OSError, ValueError) as exc:
        parser.exit(2, f'{exc}\n')
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
