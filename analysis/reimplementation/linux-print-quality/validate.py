"""Validate CUPS toner save and RET against an older build and decoded pixels."""
import argparse
from pathlib import Path
import runpy
import struct
import subprocess
from tempfile import TemporaryDirectory

from driver_reimplementation import print_cups_usb, print_zjs as zjs
from driver_reimplementation.print_job import PROLOGUE


MEDIA_FIXTURE = Path(__file__).resolve().parent.parent / 'linux-print-media/validate.py'
RASTER_SYNC = {b'3SaR': '<', b'RaS3': '>'}
RASTER_INTEGER_9, RASTER_INTEGER_10 = 488, 492
RASTER_COLLATE, RASTER_COPIES = 264, 340
CASES = (
    (0, True, ()),
    (1, True, ('EconoMode=On',)),
    (0, False, ('RET=Off',)),
    (1, False, ('EconoMode=On', 'RET=Off')),
)


def page_options(job):
    print_cups_usb.check_job(job)
    chunks = zjs.decode_stream(job[len(PROLOGUE):])
    headers = [chunk for chunk in chunks if chunk.kind == zjs.START_PAGE]
    options = []
    for header in headers:
        fields = {item.identifier: item.value for item in header.items}
        options.append((fields[23], fields.get(22) == 1, fields[4]))
    return options, chunks


def modified_raster_page(page, endian, fields):
    changed = bytearray(page)
    for offset, number in fields.items():
        struct.pack_into(endian + 'I', changed, offset, number)
    return changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('filter', 'decoder', 'baseline-ppd', 'baseline-filter'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    fixture = runpy.run_path(str(MEDIA_FIXTURE))
    render, filter_job = fixture['render'], fixture['filter_job']
    with TemporaryDirectory(prefix='m1136-print-quality-') as directory:
        pdf = Path(directory) / 'raster.pdf'
        pdf.write_bytes(fixture['sample_pdf']())
        legacy_raster = subprocess.run(
            ['cupsfilter', '-p', args.baseline_ppd, '-m', 'application/vnd.cups-raster', pdf],
            capture_output=True, check=True, timeout=30).stdout
        legacy = filter_job(args.baseline_filter, legacy_raster)
        assert legacy.returncode == 0 and not legacy.stderr
        sync = legacy_raster[:4]
        endian = RASTER_SYNC[sync]
        pages = []
        for toner, ret, options in CASES:
            raster = render(pdf, options)
            assert raster[:4] == sync
            assert struct.unpack_from(endian + '2I', raster, 4 + RASTER_INTEGER_9) == (toner, int(not ret))
            assert raster[4 + fixture['RASTER_HEADER']:] == legacy_raster[4 + fixture['RASTER_HEADER']:]
            job = filter_job(args.filter, raster)
            assert job.returncode == 0 and not job.stderr
            if not options:
                assert job.stdout == legacy.stdout
                assert filter_job(args.filter, legacy_raster).stdout == legacy.stdout
            inspected, chunks = page_options(job.stdout)
            assert inspected == [(toner, ret, 1)]
            assert len(job.stdout) == len(legacy.stdout) - (0 if ret else 12)
            raw = b''.join(chunk.data for chunk in chunks if chunk.kind in (zjs.JBIG_BIH, zjs.JBIG_HID))
            decoded = subprocess.run([args.decoder], input=raw.rstrip(b'\0'), capture_output=True,
                                     check=True, timeout=30).stdout
            assert decoded == raster[4 + fixture['RASTER_HEADER']:]
            pages.append(raster[4:])

        mixed = filter_job(args.filter, sync + b''.join(pages))
        assert mixed.returncode == 0 and not mixed.stderr
        assert page_options(mixed.stdout)[0] == [(toner, ret, 1) for toner, ret, _ in CASES]
        repeated = [modified_raster_page(page, endian, {RASTER_COLLATE: 1, RASTER_COPIES: 2})
                    for page in (pages[1], pages[2])]
        collated = filter_job(args.filter, sync + b''.join(repeated))
        assert collated.returncode == 0 and not collated.stderr
        assert page_options(collated.stdout)[0] == [(1, True, 1), (0, False, 1)] * 2
        for offset in (RASTER_INTEGER_9, RASTER_INTEGER_10):
            for invalid in (2, 0xffffffff):
                bad = modified_raster_page(pages[0], endian, {offset: invalid})
                rejected = filter_job(args.filter, sync + pages[0] + bad)
                assert rejected.returncode == 1 and not rejected.stdout
                assert b'Unsupported raster toner save or RET setting' in rejected.stderr
    print('CUPS defaults, four page option pairs, exact pixels, mixed/collated pages, and invalid inputs passed')


if __name__ == '__main__':
    main()
