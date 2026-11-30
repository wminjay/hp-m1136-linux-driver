"""Render standard and envelope jobs with CUPS, then validate ZJS and decode JBIG."""
import argparse
from pathlib import Path
import runpy
import struct
import subprocess
from tempfile import TemporaryDirectory

from driver_reimplementation import print_cups_usb, print_zjs as zjs
from driver_reimplementation.print_job import PROLOGUE


MEDIA_FIXTURE = Path(__file__).resolve().parent.parent / 'linux-print-media/validate.py'
SYNC_ORDERS = {b'3SaR': '<', b'RaS3': '>'}
HEADER_SIZE = 1796
PAGE_SIZE, RASTER_SIZE, ROW_BYTES = 352, 372, 392
MANUAL_FEED, POSITION, MEDIA_TYPE = 320, 324, 380
ENVELOPES = {
    'EnvMonarch': (96, {(279, 540, 2025, 4242)}),
    'EnvDL': (27, {(311, 623, 2298, 4938), (312, 624, 2298, 4938)}),
    'Env10': (81, {(297, 684, 2275, 5500)}),
    'EnvC5': (91, {(459, 649, 3625, 5208), (459, 649, 3627, 5210)}),
    'EnvB5': (100, {(499, 709, 3958, 5708), (499, 709, 3958, 5706)}),
}


def render(ppd, pdf, *options):
    flags = [value for option in options for value in ('-o', option)]
    return subprocess.run(['cupsfilter', '-p', ppd, '-m', 'application/vnd.cups-raster', *flags, pdf],
                          capture_output=True, check=True, timeout=30).stdout


def unpack(raster, offset, count=1):
    return struct.unpack_from(f'{SYNC_ORDERS[raster[:4]]}{count}I', raster, 4 + offset)


def page_chunks(job):
    print_cups_usb.check_job(job)
    chunks = zjs.decode_stream(job[len(PROLOGUE):])
    return chunks[1:-1]


def verify_page(chunks, paper, source, media):
    assert chunks[0].kind == zjs.START_PAGE
    fields = {item.identifier: item.value for item in chunks[0].items}
    assert (fields[3], fields[5], fields[6]) == (paper, source, media)
    return fields[12], fields[13]


def verify_pixels(decoder, raster, chunks, width, height):
    row_bytes, = unpack(raster, ROW_BYTES)
    assert row_bytes == (width + 7) // 8
    stride = (width + 31) // 32 * 4
    pixels = raster[4 + HEADER_SIZE:]
    assert len(pixels) == row_bytes * height and any(pixels)
    raw = b''.join(chunk.data for chunk in chunks if chunk.kind in (zjs.JBIG_BIH, zjs.JBIG_HID))
    decoded = subprocess.run([decoder], input=raw.rstrip(b'\0'), capture_output=True,
                             check=True, timeout=30).stdout
    assert len(decoded) == stride * height
    mask = (0xff << ((-width) % 8)) & 0xff
    padding = bytes(stride - row_bytes)
    for row in range(height):
        start = row * row_bytes
        original = pixels[start:start + row_bytes]
        expected = original[:-1] + bytes((original[-1] & mask,)) + padding
        assert decoded[row * stride:(row + 1) * stride] == expected, row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('filter', 'decoder', 'baseline-ppd', 'baseline-filter'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    fixture = runpy.run_path(str(MEDIA_FIXTURE))
    ppd, filter_job = fixture['PPD'], fixture['filter_job']
    with TemporaryDirectory(prefix='m1136-envelopes-') as directory:
        pdf = Path(directory) / 'source.pdf'
        pdf.write_bytes(fixture['sample_pdf']())
        for name in ('A4', 'Letter', 'Legal'):
            legacy_raster = render(args.baseline_ppd, pdf, f'media={name}')
            same_settings = render(ppd, pdf, f'media={name}')
            assert unpack(legacy_raster, POSITION) == (0,) and unpack(same_settings, POSITION)[0] in (0, 7)
            legacy = filter_job(args.baseline_filter, legacy_raster)
            current = filter_job(args.filter, same_settings)
            assert legacy.returncode == current.returncode == 0 and not legacy.stderr and not current.stderr
            assert legacy.stdout == current.stdout == filter_job(args.filter, legacy_raster).stdout, name
            print(f'{name} defaults byte-identical ({len(current.stdout)} ZJS bytes)')

        pages, records = [], []
        sync = legacy_raster[:4]
        for name, (paper, geometries) in ENVELOPES.items():
            raster = render(ppd, pdf, f'media={name},Manual,Envelope')
            assert raster[:4] == sync
            size = (*unpack(raster, PAGE_SIZE, 2), *unpack(raster, RASTER_SIZE, 2))
            assert size in geometries, (name, size)
            assert unpack(raster, MANUAL_FEED, 2) == (0, 2) and unpack(raster, MEDIA_TYPE) == (267,)
            encoded = filter_job(args.filter, raster)
            assert encoded.returncode == 0 and not encoded.stderr, (name, encoded.stderr)
            chunks = page_chunks(encoded.stdout)
            width, height = size[2:]
            aligned = (width + 31) // 32 * 32
            assert verify_page(chunks, paper, 2, 267) == (aligned, height)
            verify_pixels(args.decoder, raster, chunks, width, height)
            print(f'{name} {size[:2]} points, {width}×{height} raster, {aligned}×{height} JBIG, source 2, media 267')
            pages.append(raster[4:])
            records.extend(chunks)

        normal_raster = render(ppd, pdf, 'PageSize=EnvMonarch', 'InputSlot=Auto', 'MediaType=Plain')
        normal = filter_job(args.filter, normal_raster)
        assert normal.returncode == 0 and not normal.stderr
        normal_records = page_chunks(normal.stdout)
        assert verify_page(normal_records, 96, 7, 0) == (2048, 4242)
        combined = filter_job(args.filter, sync + normal_raster[4:] + b''.join(pages))
        assert combined.returncode == 0 and not combined.stderr
        assert page_chunks(combined.stdout) == (*normal_records, *records)

        for offset, value in ((PAGE_SIZE, 516), (RASTER_SIZE + 4, 4241), (POSITION, 4),
                              (MANUAL_FEED, 1), (MEDIA_TYPE, 999)):
            bad = bytearray(pages[0])
            struct.pack_into(SYNC_ORDERS[sync] + 'I', bad, offset, value)
            rejected = filter_job(args.filter, sync + pages[0] + bad)
            assert rejected.returncode == 1 and not rejected.stdout and rejected.stderr, (offset, value)
    print('Verified mixed geometry, media and feed options and atomic rejection of invalid pages.')


if __name__ == '__main__':
    main()
