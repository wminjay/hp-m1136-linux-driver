"""Verify the GDI acceptance client's captured ZJS against the submitted raster."""
import argparse
import json
from pathlib import Path
import re
import subprocess

from driver_reimplementation import print_zjs as zjs
from driver_reimplementation.print_job import PROLOGUE

UEL = b'\x1b%-12345X'
MONITOR_START = re.compile(
    re.escape(UEL) + rb'\n@PJL JOB\n@PJL SET DENSITY=(?:0|-?[1-8])\n'
    rb'@PJL SET JAMRECOVERY=(?:OFF|ON)\n@PJL SET JOBATTR="JobAttr4=[0-9]{14}"\n')
MONITOR_EOJ = UEL + b'\n@PJL EOJ\n' + UEL
MONITOR_END = re.compile(
    re.escape(MONITOR_EOJ + UEL) + rb'\n@PJL SET LANG='
    rb'(?:ENGLISH|FRENCH|ITALIAN|GERMAN|SPANISH|DANISH|DUTCH|FINNISH|NORWEGIAN|SWEDISH|'
    rb'RUSSIAN|TURKISH|POLISH|CZECH|HUNGARIAN|PORTUGUESE)\n'
    rb'@PJL ECHO SYNCEND(?:0|[1-9A-F][0-9A-F]{0,7})\n' + re.escape(UEL))


def read_bounded(path, limit):
    with path.open('rb') as source:
        data = source.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f'{path.name} exceeds its size limit')
    return data


def read_trace(trace):
    names = (b'HORZRES', b'VERTRES', b'JOB_ID', b'GDI_SUBMITTED')
    lines = trace.splitlines()
    if len(lines) != len(names):
        raise ValueError('Incomplete GDI submission trace')
    values = []
    for line, name in zip(lines, names):
        matched = re.fullmatch(name + rb' 0x([0-9a-f]{8})', line)
        if not matched:
            raise ValueError('Unexpected GDI submission trace line')
        values.append(int(matched[1], 16))
    width, height, job, submitted = values
    if not 32 <= width < height <= 65535 or ((width + 31) // 32 * 32) * height > 64 * 1024 * 1024:
        raise ValueError('Unsupported GDI raster dimensions')
    if not job or submitted != 3:
        raise ValueError('Expected one successfully submitted three-page document')
    return width, height, job


def read_pages(raw):
    if not raw.startswith(PROLOGUE):
        raise ValueError('Missing M1136 PJL prologue')
    chunks = zjs.decode_stream(raw[len(PROLOGUE):])
    if chunks[0].kind != zjs.START_DOC or chunks[0].data or chunks[-1] != zjs.Chunk(zjs.END_DOC, (), b''):
        raise ValueError('Expected a single complete ZJS document')
    pages = []
    cursor = 1
    while cursor < len(chunks) - 1:
        start = cursor
        if chunks[cursor].kind != zjs.START_PAGE or chunks[cursor].data:
            raise ValueError('Missing ZJS page header')
        cursor += 1
        if chunks[cursor].kind != zjs.JBIG_BIH or len(chunks[cursor].data) != 20:
            raise ValueError('Missing 20-byte JBIG header')
        cursor += 1
        first_data = cursor
        while chunks[cursor].kind == zjs.JBIG_HID:
            cursor += 1
        if cursor == first_data or chunks[cursor:cursor + 2] != (
                zjs.Chunk(zjs.END_JBIG, (), b''), zjs.Chunk(zjs.END_PAGE, (), b'')):
            raise ValueError('Incomplete ZJS page')
        if any(chunk.items for chunk in chunks[start + 1:cursor]):
            raise ValueError('Unexpected attributes on a JBIG data chunk')
        cursor += 2
        pages.append(chunks[start:cursor])
    if len(pages) != 6 or pages[:3] != pages[3:]:
        raise ValueError('Expected six pages with the first three repeated in order')
    return pages[:3]


def expected_bitmap(width, height, raster_width, marks):
    stride = raster_width // 8
    row = bytearray(stride)
    for mark in range(marks):
        left = (2 + mark * 3) * (width // 16)
        for pixel in range(left, left + width // 8):
            row[pixel // 8] |= 0x80 >> (pixel % 8)
    start = height // 8
    return bytes(start * stride) + bytes(row) * start + bytes((height - 2 * start) * stride)


def unwrap_monitor(capture):
    """Recognize the default language monitor framing on the local file port."""
    start = MONITOR_START.match(capture)
    if start is None:
        raise ValueError('Missing or malformed language monitor startup')
    end = capture.rfind(MONITOR_EOJ, max(start.end(), len(capture) - 160))
    if end < 0 or not MONITOR_END.fullmatch(capture, end):
        raise ValueError('Missing or malformed language monitor completion')
    return capture[start.end():end]


def verify(capture, trace, decoder, *, monitor=False):
    width, height, job = read_trace(trace)
    raster_width = (width + 31) // 32 * 32
    document = unwrap_monitor(capture) if monitor else capture
    for marks, page in enumerate(read_pages(document), 1):
        fields = {item.identifier: item.value for item in page[0].items}
        required = {3: 9, 4: 1, 7: 1, 8: 600, 9: 600, 12: raster_width, 13: height,
                    16: 1, 17: raster_width, 18: height}
        if len(fields) != len(page[0].items) or any(fields.get(key) != value for key, value in required.items()):
            raise ValueError('Unexpected ZJS copy count, paper, or raster dimensions')
        body = b''.join(chunk.data for chunk in page[2:-2])
        unpadded = body.rstrip(b'\0')
        if len(body) % 16 or len(body) - len(unpadded) >= 16 or not unpadded.endswith(b'\xff\x02'):
            raise ValueError('Unexpected JBIG termination or ZJS padding')
        decoded = subprocess.run([decoder], input=page[1].data + unpadded, capture_output=True, timeout=30)
        if decoded.returncode:
            raise ValueError(f'JBIG decoder rejected logical page {marks}: {decoded.stderr.decode(errors="replace").strip()}')
        if decoded.stdout != expected_bitmap(width, height, raster_width, marks):
            raise ValueError(f'Logical page {marks} does not contain its expected marks')
    result = dict(job_id=job, raster_width=raster_width, height=height, device_copies_per_page=1,
                  page_order=[1, 2, 3, 1, 2, 3], capture_bytes=len(capture))
    if monitor:
        result['language_monitor_bytes'] = len(capture) - len(document)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('trace', type=Path)
    parser.add_argument('--decoder', type=Path, required=True, help='Executable built from print_jbig_decode_reference.c')
    parser.add_argument('--monitor', action='store_true', help='require the local file-port language monitor framing')
    args = parser.parse_args()
    try:
        result = verify(read_bounded(args.capture, zjs.MAX_STREAM), read_bounded(args.trace, 1024),
                        args.decoder.resolve(), monitor=args.monitor)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f'{exc}\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
