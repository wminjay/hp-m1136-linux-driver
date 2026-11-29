#!/usr/bin/env python3
"""Compare one eSCL grayscale PNG with its native Pi capture."""

import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image


def verify(capture, document):
    result = json.loads((capture / 'result.json').read_bytes())
    if (result['result'] != 'scan-complete-and-closed' or result['protocol_ownership'] != 'none'
            or result['protocol_complete'] is not True or result['local_closed'] is not True
            or result['query_local_closed'] is not True or result['native_pending'] is not False):
        raise ValueError('Native acquisition or USB cleanup was not confirmed')

    plan = result['plan']
    if (plan['mode'], plan['source'], plan['resolution_dpi']) != ('Gray8', 'Flatbed', 150):
        raise ValueError('Native capture did not use the 150 dpi grayscale platen plan')

    width, height = result['width'], result['height']
    if not 1050 <= width <= 1280 or not 1600 <= height <= 1850:
        raise ValueError('Unexpected dimensions for the A4 acquisition')
    header = f'P5\n{width} {height}\n255\n'.encode('ascii')
    expected = len(header) + width * height
    with (capture / 'image.pgm').open('rb') as source:
        pgm = source.read(expected + 1)
    pgm_digest = hashlib.sha256(pgm).hexdigest()
    if len(pgm) != expected or not pgm.startswith(header) or pgm_digest != result['pgm_sha256']:
        raise ValueError('Native PGM does not match the acquisition receipt')

    with Image.open(document, formats=('PNG',)) as decoded:
        if decoded.mode != 'L' or decoded.size != (width, height) or decoded.n_frames != 1:
            raise ValueError('PNG format or dimensions differ from the native capture')
        decoded.load()
        if decoded.tobytes() != pgm[len(header):]:
            raise ValueError('eSCL PNG pixels differ from the native capture')
        minimum, maximum = decoded.getextrema()
        if minimum == maximum:
            raise ValueError('Acquired page has no intensity variation')

    with document.open('rb') as stream:
        png_digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return {'result': result['result'], 'width': width, 'height': height, 'min_intensity': minimum,
            'max_intensity': maximum, 'pgm_sha256': pgm_digest, 'png_sha256': png_digest}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('document', type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.capture, args.document), sort_keys=True))
