"""Verify all 18 model-specific fixed print sizes with CUPS, ZJS and JBIG-KIT."""
import argparse
from pathlib import Path
import runpy
import struct
from tempfile import TemporaryDirectory

from driver_reimplementation import print_cups_usb, print_zjs as zjs
from driver_reimplementation.print_job import PROLOGUE


DIRECTORY = Path(__file__).resolve().parent.parent
ADDITIONAL = {
    'A6': (24, {(298, 420, 2283, 3300), (298, 420, 2280, 3296)}),
    'A5': (25, {(420, 595, 3300, 4758), (420, 595, 3296, 4761)}),
    'Postcard': (71, {(283, 420, 2158, 3300), (283, 420, 2162, 3296)}),
    'DoublePostcard': (72, {(420, 567, 3300, 4525), (420, 567, 3296, 4525)}),
    'JB5': (96, {(516, 728, 4002, 5814), (516, 729, 4002, 5814), (516, 729, 3999, 5812)}),
    'Executive': (1, {(522, 756, 4150, 6100)}),
    '16k195x270': (34, {(553, 765, 4308, 6117), (553, 765, 4306, 6120)}),
    '16k184x260': (89, {(522, 737, 4150, 5942), (522, 737, 4147, 5942)}),
    '16k197x273': (17, {(558, 774, 4450, 6250)}),
    'FLSA': (10, {(612, 936, 4900, 7600)}),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('filter', 'decoder', 'baseline-ppd', 'baseline-filter'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    media = runpy.run_path(str(DIRECTORY / 'linux-print-media/validate.py'))
    common = runpy.run_path(str(DIRECTORY / 'linux-print-envelopes/validate.py'))
    ppd, filter_job = media['PPD'], media['filter_job']
    render, unpack = common['render'], common['unpack']
    page_chunks, verify_page, verify_pixels = (common[name] for name in ('page_chunks', 'verify_page', 'verify_pixels'))
    envelopes = common['ENVELOPES']
    with TemporaryDirectory(prefix='m1136-fixed-sizes-') as directory:
        pdf = Path(directory) / 'source.pdf'
        pdf.write_bytes(media['sample_pdf']())
        for name in ('A4', 'Letter', 'Legal', *envelopes):
            options = () if name == 'A4' else (f'media={name}',)
            if name in envelopes:
                options = (f'media={name},Manual,Envelope',)
            previous = render(args.baseline_ppd, pdf, *options)
            raster = render(ppd, pdf, *options)
            sync = previous[:4]
            baseline = filter_job(args.baseline_filter, previous)
            candidate = filter_job(args.filter, raster)
            assert baseline.returncode == candidate.returncode == 0 and not baseline.stderr and not candidate.stderr
            assert baseline.stdout == candidate.stdout == filter_job(args.filter, previous).stdout, name
            print(f'{name} byte-identical to 0.5 ({len(candidate.stdout)} ZJS bytes)')
            if name == 'EnvMonarch':
                monarch_raster, monarch_records = raster, page_chunks(candidate.stdout)

        for name, (paper, geometries) in ADDITIONAL.items():
            raster = render(ppd, pdf, f'media={name}')
            assert raster[:4] == sync
            size = (*unpack(raster, common['PAGE_SIZE'], 2), *unpack(raster, common['RASTER_SIZE'], 2))
            assert size in geometries, (name, size)
            assert unpack(raster, common['POSITION'])[0] in (0, 7) and unpack(raster, common['MEDIA_TYPE']) == (0,)
            result = filter_job(args.filter, raster)
            assert result.returncode == 0 and not result.stderr, (name, result.stderr)
            chunks = page_chunks(result.stdout)
            width, height = size[2:]
            aligned = (width + 31) // 32 * 32
            assert verify_page(chunks, paper, 7, 0) == (aligned, height)
            verify_pixels(args.decoder, raster, chunks, width, height)
            print(f'{name} {size[:2]} points, {width}×{height} raster, {aligned}×{height} JBIG, ZJS {paper}')
            if name == 'JB5':
                jb5_raster, jb5_records = raster, chunks

        combined = filter_job(args.filter, jb5_raster + monarch_raster[4:])
        assert combined.returncode == 0 and not combined.stderr
        assert page_chunks(combined.stdout) == (*jb5_records, *monarch_records)
        endian = common['SYNC_ORDERS'][sync]
        bad = bytearray(jb5_raster[4:])
        struct.pack_into(endian + '2I', bad, common['PAGE_SIZE'], 279, 540)
        rejected = filter_job(args.filter, monarch_raster + bad)
        assert rejected.returncode == 1 and not rejected.stdout and b'Unsupported raster paper size' in rejected.stderr

        # Keep the JB5 records with the same paper code but a Monarch BIH.
        chunks = list(zjs.decode_stream(combined.stdout[len(PROLOGUE):]))
        chunks[2] = monarch_records[1]
        mixed_geometry = PROLOGUE + zjs.encode_stream(tuple(chunks))
        try:
            print_cups_usb.check_job(mixed_geometry)
        except ValueError as error:
            assert 'JBIG header' in str(error), error
        else:
            raise AssertionError('JB5 page accepted a Monarch BIH')
    print('Verified all fixed sizes, including paired code-96 pages and crossed dimensions.')


if __name__ == '__main__':
    main()
