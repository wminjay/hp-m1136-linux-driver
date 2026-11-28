#!/usr/bin/env python3
"""Local-only lossless card-copy PDF imposition. Never scans or prints.

Embeds original PNG compressed pixel streams unchanged. PDF clipping selects a
rectangle with 4mm of extra space around each detected card. Rotation is exactly
90 degrees, with no interpolation, retouching, OCR, perspective correction or
scale fitting. Human review of completeness and reading orientation is required.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import struct

from check_scan_png import check

MM = 72 / 25.4
DPI = 300
SCALE = 72 / DPI
PAGE_W, PAGE_H = 210 * MM, 297 * MM


def png_stream(path, expected_sha):
    report = check(path)
    if report['sha256'] != expected_sha or not report['crc_all_valid'] or not report['pixel_stream_complete']:
        raise ValueError('Source integrity mismatch')
    density = report['physical_density']
    if density != {'x_pixels_per_unit': 11811, 'y_pixels_per_unit': 11811, 'unit': 1}:
        raise ValueError('Expected 300 dpi physical density')
    data = path.read_bytes()
    if data[24:29] != bytes([8, 0, 0, 0, 0]):
        raise ValueError('Only noninterlaced 8-bit grayscale PNG is supported')
    offset, parts = 8, []
    while offset < len(data):
        length = struct.unpack('>I', data[offset:offset+4])[0]
        kind = data[offset+4:offset+8]
        if kind == b'IDAT':
            parts.append(data[offset+8:offset+8+length])
        offset += length + 12
    if offset != len(data) or not parts:
        raise ValueError('PNG framing mismatch')
    return report, b''.join(parts)


def region(geometry, width, height):
    # This task's actual cards are vertically oriented on the glass.
    candidates = []
    for r in geometry['rectangles']:
        x, y, w, h = r['bounds_top_left_pixels']
        if r['confidence'] >= 0.8 and 0.9*54*DPI/25.4 < w < 1.1*54*DPI/25.4 and 0.9*85.6*DPI/25.4 < h < 1.1*85.6*DPI/25.4:
            candidates.append((x, y, w, h))
    if len(candidates) != 1:
        raise ValueError('No unambiguous full-card rectangle; needs human review')
    x, y, w, h = candidates[0]
    pad = 4 * DPI / 25.4
    box = [math.floor(x-pad), math.floor(y-pad), math.ceil(x+w+pad), math.ceil(y+h+pad)]
    x0, y0, x1, y1 = box
    if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
        raise ValueError('Cannot preserve full 4mm safety margin at scan boundary')
    return box


def transform(width, height, box, out_x, out_y, clockwise):
    x0, y0, x1, y1 = box
    if clockwise:
        matrix = [0, -SCALE*width, SCALE*height, 0,
                  out_x+SCALE*(y1-height), out_y+SCALE*x1]
    else:
        matrix = [0, SCALE*width, -SCALE*height, 0,
                  out_x+SCALE*(height-y0), out_y-SCALE*x0]
    # Validate mapping of all crop corners, independent of image content.
    a, b, c, d, e, f = matrix
    points = []
    for x, y in ((x0,y0), (x1,y0), (x0,y1), (x1,y1)):
        u, v = x/width, 1-y/height
        points.append((a*u+c*v+e, b*u+d*v+f))
    actual = [min(p[0] for p in points), min(p[1] for p in points),
              max(p[0] for p in points), max(p[1] for p in points)]
    expected = [out_x, out_y, out_x+(y1-y0)*SCALE, out_y+(x1-x0)*SCALE]
    if any(abs(a-b) > 1e-7 for a, b in zip(actual, expected)):
        raise ValueError('PDF transform validation failed')
    return matrix


def stream(dictionary, data):
    return b'<< ' + dictionary + b' /Length ' + str(len(data)).encode() + b' >>\nstream\n' + data + b'\nendstream'


def pdf_bytes(objects):
    out = bytearray(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n')
    offsets = [0]
    for i, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out.extend(f'{i} 0 obj\n'.encode() + obj + b'\nendobj\n')
    xref = len(out)
    out.extend(f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode())
    for offset in offsets[1:]:
        out.extend(f'{offset:010d} 00000 n \n'.encode())
    out.extend(f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode())
    return bytes(out)


def exclusive_write(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as f:
        f.write(data)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('session', type=Path)
    ap.add_argument('--output', default='id-copy-a4-preview.pdf')
    ap.add_argument('--faces', choices=('front', 'both'), default='both',
                    help='Select front only or both faces; default preserves the ID-copy layout')
    ap.add_argument('--front-turn', choices=('clockwise', 'counterclockwise'), default='clockwise')
    ap.add_argument('--back-turn', choices=('clockwise', 'counterclockwise'), default='clockwise')
    args = ap.parse_args()
    if Path(args.output).name != args.output or not args.output.endswith('.pdf'):
        raise ValueError('Output must be a PDF basename')
    output = args.session / args.output
    report_path = output.with_suffix('.json')
    if output.exists() or report_path.exists():
        raise FileExistsError('Will not overwrite existing preview or report')
    geometries = {g['file']: g for g in json.loads((args.session/'rectangle-geometry.json').read_text())}
    inputs, records, operators = [], [], []
    top = 50 * MM
    face_specs = [('front', 'Front', args.front_turn)]
    if args.faces == 'both':
        face_specs.append(('back', 'Back', args.back_turn))
    for face, name, turn in face_specs:
        path = args.session / (face + '.png')
        remote = json.loads((args.session/(face+'-remote-result.json')).read_text())
        checked, compressed = png_stream(path, remote['sha256'])
        w, h = checked['width'], checked['height']
        box = region(geometries[path.name], w, h)
        x0, y0, x1, y1 = box
        frame_w, frame_h = (y1-y0)*SCALE, (x1-x0)*SCALE
        left, bottom = (PAGE_W-frame_w)/2, PAGE_H-top-frame_h
        if min(left, bottom, PAGE_W-left-frame_w, PAGE_H-bottom-frame_h) < 15*MM:
            raise ValueError('Content outside safe A4 margins')
        matrix = transform(w, h, box, left, bottom, turn == 'clockwise')
        operators.append('q\n'+f'{left:.6f} {bottom:.6f} {frame_w:.6f} {frame_h:.6f} re W n\n'+
                         ' '.join(f'{v:.6f}' for v in matrix)+f' cm\n/{name} Do\nQ\n')
        dictionary = (f'/Type /XObject /Subtype /Image /Width {w} /Height {h} '
                      f'/ColorSpace /DeviceGray /BitsPerComponent 8 /Interpolate false '
                      f'/Filter /FlateDecode /DecodeParms << /Predictor 15 /Colors 1 /BitsPerComponent 8 /Columns {w} >>').encode()
        inputs.append(stream(dictionary, compressed))
        records.append({'face': face, 'source': str(path), 'source_sha256': remote['sha256'],
                        'original_idat_preserved': True, 'source_size_pixels': [w,h],
                        'crop_top_left_pixels': box, 'extra_margin_mm': 4,
                        'rotation_90_degrees': turn, 'scale_points_per_pixel': SCALE,
                        'frame_pdf_points': [left,bottom,frame_w,frame_h], 'transform': matrix})
        top += frame_h + 20*MM
    resources = ' '.join(f'/{name} {5+i} 0 R' for i, (_, name, _) in enumerate(face_specs))
    objects = [b'<< /Type /Catalog /Pages 2 0 R /ViewerPreferences << /PrintScaling /None >> >>',
               b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
               (f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W:.6f} {PAGE_H:.6f}] '
                f'/Resources << /XObject << {resources} >> >> /Contents 4 0 R >>').encode(),
               stream(b'', ''.join(operators).encode()), *inputs]
    pdf = pdf_bytes(objects)
    report = {'output': str(output), 'sha256': hashlib.sha256(pdf).hexdigest(),
              'bytes': len(pdf), 'pages': 1, 'media_mm': [210,297], 'dpi': DPI,
              'printed': False, 'human_visual_review_required': True,
              'reading_orientation_confirmed': False, 'image_pixels_modified': False,
              'network_access': False, 'selected_faces': args.faces, 'faces': records}
    exclusive_write(output, pdf)
    exclusive_write(report_path, (json.dumps(report, indent=2)+'\n').encode())
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
