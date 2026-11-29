"""Check a three-page CUPS Raster fixture, its filters and the ZJS output."""
import argparse
from pathlib import Path
import struct
import subprocess

from driver_reimplementation import print_zjs as zjs
from driver_reimplementation.print_job import PROLOGUE
from tools.verify_print_spooler_gdi import read_pages


HEADER = 1796
STRIDE = 600
HEIGHT = 6827
PAGE_BYTES = HEADER + STRIDE * HEIGHT
FILTER_ARGS = ['1', 'lab', 'M1136 test', '1', '']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('filter', 'raster', 'decoder'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    executable, decoder = args.filter.resolve(), args.decoder.resolve()
    raw = args.raster.read_bytes()
    sync = raw[:4]
    endian = {b'3SaR': '<', b'RaS3': '>'}[sync]
    assert len(raw) == 4 + 3 * PAGE_BYTES
    records = [raw[pos:pos + PAGE_BYTES] for pos in range(4, len(raw), PAGE_BYTES)]
    assert len({page[HEADER:] for page in records}) == 3

    def header_values(record, fields):
        header = bytearray(record[:HEADER])
        for offset, value in fields.items():
            struct.pack_into(endian + 'I', header, offset, value)
        return bytes(header) + record[HEADER:]

    def filter_job(data, *, success=True):
        result = subprocess.run([executable, *FILTER_ARGS], input=data, capture_output=True, timeout=150)
        if success:
            assert result.returncode == 0 and not result.stderr, result.stderr
        else:
            assert result.returncode == 1 and not result.stdout, result.stderr
        return result.stdout

    collated = filter_job(sync + b''.join(header_values(r, {264: 1, 340: 2}) for r in records))
    pages = read_pages(collated)
    for page, record in zip(pages, records):
        fields = {item.identifier: item.value for item in page[0].items}
        assert all(fields[key] == value for key, value in {3: 9, 4: 1, 8: 600, 9: 600, 12: 4800, 13: HEIGHT}.items())
        body = b''.join(chunk.data for chunk in page[2:-2]).rstrip(b'\0')
        decoded = subprocess.run([decoder], input=page[1].data + body, capture_output=True, check=True, timeout=30)
        assert decoded.stdout == record[HEADER:]

    copies = filter_job(sync + b''.join(header_values(r, {264: 0, 340: 2}) for r in records))
    start = [chunk for chunk in zjs.decode_stream(copies[len(PROLOGUE):]) if chunk.kind == zjs.START_PAGE]
    assert len(start) == 3
    assert all([item.value for item in chunk.items if item.identifier == 4] == [2] for chunk in start)

    one_page = filter_job(sync + records[0])
    header = bytes(header_values(records[0][:HEADER], {384: 8, 388: 8, 392: 4800, 400: 18}))
    bit_values = [bytes(0 if byte & (0x80 >> bit) else 255 for bit in range(8)) for byte in range(256)]
    pixels = records[0][HEADER:]
    gray = b''.join(b''.join(bit_values[b] for b in pixels[pos:pos + STRIDE])
                    for pos in range(0, len(pixels), STRIDE))
    assert filter_job(sync + header + gray) == one_page

    invalid = (
        sync, b'RaS2' + records[0], sync + records[0][:-1], sync + records[0] + b'X',
        sync + header_values(records[0], {272: 1}), sync + header_values(records[0], {392: 599}),
        sync + header_values(records[0], {380: 1}),
        sync + records[0] + header_values(records[1], {340: 2}),
    )
    for bad in invalid:
        filter_job(bad, success=False)
    print(f'Whole-document collate, device copies, grayscale and {len(invalid)} invalid raster cases passed')


if __name__ == '__main__':
    main()
