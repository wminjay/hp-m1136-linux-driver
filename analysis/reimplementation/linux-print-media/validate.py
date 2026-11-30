"""Render the candidate PPD through CUPS and verify the resulting ZJS independently."""
import argparse
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

from driver_reimplementation import print_cups_usb, print_zjs as zjs
from driver_reimplementation.print_job import PROLOGUE


PPD = Path(__file__).resolve().parents[3] / 'driver_reimplementation/native/m1136-cups.ppd'
MEDIA = {'Plain': 0, 'Light': 258, 'MidWeight': 282, 'Heavy': 262, 'ExtraHeavy': 283, 'Transparency': 2,
         'Labels': 265, 'Letterhead': 513, 'Preprinted': 514, 'Prepunched': 515, 'Color': 512, 'Envelope': 267}
RASTER_HEADER, MEDIA_OFFSET, ROW_BYTES, HEIGHT = 1796, 380, 600, 6827
FILTER_ARGS = ['1', 'lab', 'M1136 media test', '1', '']


def sample_pdf():
    content = b'0 g\n96 680 35 14 re f\n43 97 16 28 re f\n'
    objects = (
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595.28 841.89] /Resources << >> /Contents 4 0 R >>',
        f'<< /Length {len(content)} >>\nstream\n'.encode('ascii') + content + b'endstream',
    )
    document = bytearray(b'%PDF-1.4\n')
    offsets = [0]
    for number, body in enumerate(objects, 1):
        offsets.append(len(document))
        document.extend(f'{number} 0 obj\n'.encode('ascii') + body + b'\nendobj\n')
    index = len(document)
    document.extend(f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode('ascii'))
    for offset in offsets[1:]:
        document.extend(f'{offset:010d} 00000 n \n'.encode('ascii'))
    document.extend(f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{index}\n%%EOF\n'.encode('ascii'))
    return bytes(document)


def render(pdf, options=()):
    options = [value for option in options for value in ('-o', option)]
    raster = subprocess.run(['cupsfilter', '-p', PPD, '-m', 'application/vnd.cups-raster', *options, pdf],
                            capture_output=True, check=True, timeout=30).stdout
    assert len(raster) == 4 + RASTER_HEADER + ROW_BYTES * HEIGHT
    return raster


def raster_code(raster):
    endian = {b'3SaR': '<', b'RaS3': '>'}[raster[:4]]
    return struct.unpack_from(endian + 'I', raster, 4 + MEDIA_OFFSET)[0]


def filter_job(path, raster):
    return subprocess.run([path, *FILTER_ARGS], input=raster, capture_output=True, timeout=30)


def verify_job(job, expected_media):
    print_cups_usb.check_job(job)
    chunks = zjs.decode_stream(job[len(PROLOGUE):])
    heads = [chunk for chunk in chunks if chunk.kind == zjs.START_PAGE]
    geometry = {3: 9, 4: 1, 8: 600, 9: 600, 12: 4800, 13: HEIGHT}
    observed_media = []
    for head in heads:
        values = {item.identifier: item.value for item in head.items}
        assert all(values[key] == value for key, value in geometry.items())
        observed_media.append(values[6])
    assert observed_media == expected_media
    return chunks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--filter', type=Path, required=True)
    parser.add_argument('--decoder', type=Path, required=True)
    args = parser.parse_args()
    with TemporaryDirectory() as directory:
        source = Path(directory) / 'media.pdf'
        source.write_bytes(sample_pdf())
        default = render(source)
        assert raster_code(default) == 0
        reference = filter_job(args.filter, default)
        assert reference.returncode == 0 and not reference.stderr
        reference_chunks = verify_job(reference.stdout, [0])
        pixels = default[4 + RASTER_HEADER:]
        assert any(pixels)
        records = {}
        for name, expected in MEDIA.items():
            raster = render(source, (f'MediaType={name}',))
            assert raster_code(raster) == expected, name
            result = filter_job(args.filter, raster)
            assert result.returncode == 0 and not result.stderr, (name, result.stderr)
            chunks = verify_job(result.stdout, [expected])
            for chunk, original in zip(chunks, reference_chunks, strict=True):
                if chunk.kind != zjs.START_PAGE:
                    assert chunk == original, name
            header, *blocks = [chunk.data for chunk in chunks if chunk.kind in (zjs.JBIG_BIH, zjs.JBIG_HID)]
            decoded = subprocess.run([args.decoder], input=header + b''.join(blocks).rstrip(b'\0'),
                                     capture_output=True, check=True, timeout=30)
            assert raster[4 + RASTER_HEADER:] == decoded.stdout == pixels, name
            records[name] = raster[4:]
        assert raster_code(render(source, ('media=A4,Labels',))) == 265

        sync = default[:4]
        names = ('Heavy', 'Transparency', 'Plain')
        mixed = filter_job(args.filter, sync + b''.join(records[name] for name in names))
        assert mixed.returncode == 0 and not mixed.stderr
        verify_job(mixed.stdout, [MEDIA[name] for name in names])
        for unsupported in (1, 516, 999, 0xffffffff):
            bad = bytearray(records['Plain'])
            endian = {b'3SaR': '<', b'RaS3': '>'}[sync]
            struct.pack_into(endian + 'I', bad, MEDIA_OFFSET, unsupported)
            rejected = filter_job(args.filter, sync + records['Heavy'] + bad)
            assert rejected.returncode == 1 and not rejected.stdout
            assert b'Unsupported raster media type' in rejected.stderr
    print(f'{len(MEDIA)} media options decoded to matching pixels; mixed media and four rejections passed')


if __name__ == '__main__':
    main()
