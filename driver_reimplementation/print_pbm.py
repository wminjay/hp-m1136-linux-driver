# SPDX-License-Identifier: GPL-2.0-or-later
"""Strict single-image raw PBM (P4) -> packed RasterPage, for offline build_job.

One PBM bit per pixel, MSB first, 1=black. Discard only undefined bits beyond
width on each row and zero-fill to the driver's 32-pixel row alignment. No
Gray8 expansion, polarity inversion, halftoning, clipping or scale-to-fit.
Paper and DPI must be supplied; they cannot be inferred from a PBM header.
"""
from .print_input import MAX_HEADER, WHITESPACE
from .print_jbig import MAX_PIXELS
from .print_job import CODECS, RasterPage
from .print_zjs import MonoPage, WireFault, immutable, integer


def _header(data):
    end = min(len(data), MAX_HEADER)
    if end < 3 or data[:2] != b'P4' or data[2] not in WHITESPACE:
        raise WireFault('Expected raw P4 followed by whitespace')
    pos = 2
    dims = []
    for _ in range(2):
        while pos < end:
            if data[pos] in WHITESPACE:
                pos += 1
            elif data[pos] == ord('#'):
                while pos < end and data[pos] not in b'\r\n':
                    pos += 1
            else:
                break
        start = pos
        while pos < end and ord('0') <= data[pos] <= ord('9'):
            pos += 1
            if pos-start > 5:
                raise WireFault('Oversized PBM numeric field')
        if start == pos or pos == end or data[pos] not in WHITESPACE:
            raise WireFault('Incomplete or unsupported PBM header')
        dims.append(integer(int(data[start:pos]), 1, 65535))
    # Exactly one separator after height. Treat every remaining byte as raster.
    return dims[0], dims[1], pos+1


def page_from_pbm(data, settings, *, stripe_height, codec):
    """Return a complete RasterPage; input dimensions must match the visible canvas."""
    immutable(data, MAX_HEADER + MAX_PIXELS//8)
    if type(settings) is not MonoPage or type(codec) is not str or codec not in CODECS:
        raise WireFault('Explicit MonoPage and supported codec required')
    integer(stripe_height, 1, 65535)
    width, height, offset = _header(data)
    if (width, height) != (settings.width, settings.height):
        raise WireFault('PBM dimensions must match the explicit canvas')
    integer(settings.raster_width, 1, 65535)
    if settings.raster_width * height > MAX_PIXELS:
        raise WireFault('Page pixel budget')
    packed, stride = (width+7)//8, settings.raster_width//8
    if len(data)-offset != packed*height:
        raise WireFault('Expected exactly one complete packed PBM raster')
    if width == settings.raster_width:
        bitmap = data[offset:]
    else:
        source = memoryview(data)[offset:]
        bitmap = bytearray(stride*height)
        mask = (0xff << (-width % 8)) & 0xff
        for y in range(height):
            src, dst = y*packed, y*stride
            bitmap[dst:dst+packed] = source[src:src+packed]
            bitmap[dst+packed-1] &= mask
        bitmap = bytes(bitmap)
    return RasterPage(settings, bitmap, stripe_height, codec)
