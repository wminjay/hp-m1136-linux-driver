# SPDX-License-Identifier: GPL-2.0-or-later
"""Strict single-image P5/255 input -> bounded offline print job.

PGM samples are used unchanged as Gray8 (0 black, 255 white). No implicit
normalization, gamma conversion, DPI, paper selection, resampling or repair.
Only one ASCII whitespace byte separates maxval and raster: never strip raw
pixels, fold CRLF or treat a raster '#' as a comment. This deliberately
limited profile is not a general Netpbm/PDF/CUPS input implementation.
"""
from dataclasses import dataclass

from .print_job import CODECS, MAX_COLLATED_PIXELS, MAX_PAGES
from .print_copies import build_copies_job,MAX_COPIES
from .print_render import GrayRaster, MAX_SOURCE, RenderPlan, render
from .print_zjs import MAX_STREAM, MonoPage, WireFault, immutable, integer

MAX_HEADER = 64 * 1024
MAX_FILE = MAX_SOURCE + MAX_HEADER
MAX_INPUT_TOTAL = MAX_SOURCE + MAX_PAGES * MAX_HEADER
MAX_COLLATED_INPUT_TOTAL = MAX_COLLATED_PIXELS + MAX_PAGES * MAX_HEADER
WHITESPACE = b' \t\r\n\v\f'


@dataclass(frozen=True)
class PgmImage:
    original: bytes
    raster_offset: int
    raster: GrayRaster


def parse_pgm(data):
    """Retain the exact file, header/comments included; reject trailing images."""
    immutable(data, MAX_FILE)
    end = min(len(data), MAX_HEADER)
    if end < 3 or data[:2] != b'P5' or data[2] not in WHITESPACE:
        raise WireFault('Expected P5 followed by whitespace')
    pos = 2

    def number():
        nonlocal pos
        while pos < end:
            if data[pos] in WHITESPACE:
                pos += 1
            elif data[pos] == ord('#'):
                while pos < end and data[pos] not in b'\r\n':
                    pos += 1
            else:
                break
        first = pos
        while pos < end and ord('0') <= data[pos] <= ord('9'):
            pos += 1
            if pos - first > 5:
                raise WireFault('PGM numeric token exceeds five digits')
        if pos == first or pos == end or data[pos] not in WHITESPACE:
            raise WireFault('Truncated/over-budget PGM header or invalid decimal separator')
        return int(data[first:pos])

    width, height, maxval = number(), number(), number()
    integer(width, 1, 65535)
    integer(height, 1, 65535)
    if maxval != 255:
        raise WireFault('Only P5 maxval=255 supported; no implicit sample scaling')
    offset = pos + 1  # Exactly one byte, including when that byte is CR.
    size = width * height
    if size > MAX_SOURCE or len(data) - offset != size:
        raise WireFault('Exact bounded PGM raster required; no truncation, tail or extra image')
    raster = GrayRaster(width, height, width, 'top-down', data[offset:])
    return PgmImage(data, offset, raster)


@dataclass(frozen=True)
class PreparedJob:
    inputs: tuple
    rendered: tuple
    job: bytes
    max_job_bytes: int
    copies: int=1
    collate: bool=False


def prepare_job(inputs, settings, plan, *, stripe_height, codec, max_job_bytes,copies=1,collate=False):
    """All pages share explicit settings/plan; page order is the tuple order.

    Validate every container and aggregate canvas budget before rendering.
    The result retains original input, intentionally lossy binary render and
    full job separately. This is not a memory/RSS or CPU-time hard limit.
    """
    if type(inputs) is not tuple or not 1 <= len(inputs) <= MAX_PAGES:
        raise WireFault('One to 32 complete PGM inputs required')
    if type(collate) is not bool:
        raise WireFault('Boolean collate setting required')
    for data in inputs:
        immutable(data, MAX_FILE)
    if sum(map(len, inputs)) > (MAX_COLLATED_INPUT_TOTAL if collate else MAX_INPUT_TOTAL):
        raise WireFault('Aggregate PGM input budget')
    if type(settings) is not MonoPage or type(plan) is not RenderPlan:
        raise WireFault('Explicit MonoPage and RenderPlan required')
    integer(settings.raster_width, 1, 65535)
    integer(stripe_height, 1, 65535)
    integer(max_job_bytes, 1, MAX_STREAM)
    integer(copies,1,MAX_COPIES)
    if type(codec) is not str or codec not in CODECS:
        raise WireFault('Explicit supported codec required')
    if settings.raster_width * settings.height * len(inputs) > (MAX_COLLATED_PIXELS if collate else 64 * 1024 * 1024):
        raise WireFault('Aggregate job canvas budget')
    parsed = tuple(parse_pgm(data) for data in inputs)
    if sum(len(image.raster.data) for image in parsed) > (MAX_COLLATED_PIXELS if collate else MAX_SOURCE):
        raise WireFault('Aggregate Gray8 source budget')
    for image in parsed:
        w, h = image.raster.width, image.raster.height
        tw, th = (h, w) if plan.rotation in (90, 270) else (w, h)
        if plan.left + tw > settings.width or plan.top + th > settings.height:
            raise WireFault('Complete PGM must fit the explicit canvas; no clipping or fit')
    rendered = tuple(render(image.raster, settings, plan,
                            stripe_height=stripe_height, codec=codec) for image in parsed)
    job = build_copies_job(tuple(page.raster for page in rendered),copies=copies,max_job_bytes=max_job_bytes,collate=collate)
    return PreparedJob(parsed, rendered, job, max_job_bytes,copies,collate)
