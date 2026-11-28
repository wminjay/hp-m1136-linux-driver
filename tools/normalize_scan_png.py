#!/usr/bin/env python3
"""Remove only bytes after the first complete zlib stream within PNG IDAT.

Preserves every decoded pixel and all non-IDAT chunks. Never overwrites the
original. No external service or image synthesis is involved.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import zlib


def normalize(source, dest):
    blob = source.read_bytes()
    if blob[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('Not PNG')
    pos = 8
    chunks = []
    stream = bytearray()
    width = height = None
    idat_ended = False
    seen_idat = False
    while pos < len(blob):
        n = struct.unpack_from('>I', blob, pos)[0]
        kind = blob[pos+4:pos+8]
        data = blob[pos+8:pos+8+n]
        crc = struct.unpack_from('>I', blob, pos+8+n)[0]
        if zlib.crc32(kind+data) != crc:
            raise ValueError('Original chunk CRC mismatch')
        if kind == b'IHDR':
            width, height, depth, color, comp, filt, interlace = struct.unpack('>IIBBBBB', data)
            if (depth, color, comp, filt, interlace) != (8, 0, 0, 0, 0):
                raise ValueError('Only the expected 8-bit grayscale format is supported')
            if not (0 < width <= 10000 and 0 < height <= 10000):
                raise ValueError('Unexpected dimensions')
        if kind == b'IDAT':
            if idat_ended:
                raise ValueError('Nonconsecutive IDAT chunks')
            seen_idat = True
            stream.extend(data)
        elif seen_idat:
            idat_ended = True
        chunks.append((kind, data, blob[pos:pos+n+12]))
        pos += n+12
        if kind == b'IEND':
            break
    if chunks[-1][0] != b'IEND' or pos != len(blob):
        raise ValueError('Invalid final chunk')
    expected = (width+1)*height
    dec = zlib.decompressobj()
    pixels = dec.decompress(bytes(stream), expected+1)
    if not dec.eof or len(pixels) != expected or dec.unconsumed_tail:
        raise ValueError('Cannot normalize: incomplete or wrong-sized pixel stream')
    excess = len(dec.unused_data)
    keep = bytes(stream[:len(stream)-excess]) if excess else bytes(stream)
    if zlib.decompress(keep) != pixels:
        raise ValueError('Pixel preservation check failed')
    output = bytearray(blob[:8])
    wrote_idat = False
    for kind, data, original in chunks:
        if kind == b'IDAT':
            if not wrote_idat:
                output.extend(struct.pack('>I', len(keep))+b'IDAT'+keep+struct.pack('>I', zlib.crc32(b'IDAT'+keep)))
                wrote_idat = True
        else:
            output.extend(original)
    with dest.open('xb') as file:
        file.write(output)
    dest.chmod(0o600)
    return {'source': str(source), 'destination': str(dest),
            'discarded_post_zlib_bytes': excess, 'decoded_pixels_unchanged': True,
            'width': width, 'height': height,
            'original_sha256': hashlib.sha256(blob).hexdigest(),
            'normalized_sha256': hashlib.sha256(output).hexdigest(),
            'filtered_pixel_stream_sha256': hashlib.sha256(pixels).hexdigest()}


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('source', type=Path)
    ap.add_argument('destination', type=Path)
    args = ap.parse_args()
    print(json.dumps(normalize(args.source, args.destination), indent=2))
