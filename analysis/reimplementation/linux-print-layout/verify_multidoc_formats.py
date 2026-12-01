# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify mixed filtered IPP formats through CUPS and the private backend."""
from pathlib import Path
import struct
import zlib

from verify_multidoc_backend import pages, run
from layout import A4, pdf


def chunk(tag, data):
    return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data))


def make_png(path):
    width, height = 100, 70
    rows = b''.join(b'\0' + bytes(
        0 if (10 < x < 32 and 8 < y < 29) or (45 < x < 89 and 35 < y < 59) else 255
        for x in range(width)
    ) for y in range(height))
    png = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 0, 0, 0, 0))
           + chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b''))
    path.write_bytes(png)


def main():
    pdf('mixed.pdf', [(*A4, [(67, 154, 24, 16)]), (*A4, [(127, 271, 35, 17)])])
    make_png(Path('mixed.png'))
    Path('mixed.txt').write_text('M1136 multi-document text\n\nThird source document.\n', encoding='ascii')
    Path('broken.png').write_bytes(b'\x89PNG\r\n\x1a\n' + bytes(20))
    sources = (
        ('mixed.pdf', 'application/pdf'),
        ('mixed.png', 'image/png'),
        ('mixed.txt', 'text/plain'),
    )
    controls = []
    for name, source in zip(('pdf', 'png', 'text'), sources):
        data, _ = run(name + '-control', (source,), success=True, print_job=True)
        controls.append(pages(data))
    assert tuple(map(len, controls)) == (2, 1, 1)
    all_pages = sum(controls, [])
    assert len(set(all_pages)) == len(all_pages)
    for name, order, copies, collated in (
        ('pdf-png', (0, 1), 1, True),
        ('png-pdf', (1, 0), 1, True),
        ('pdf-png-text-collated', (0, 1, 2), 2, True),
        ('text-png-uncollated', (2, 1), 2, False),
    ):
        logical = sum((controls[index] for index in order), [])
        expected = logical * copies if collated else [page for page in logical for _ in range(copies)]
        data, _ = run(name, tuple(sources[index] for index in order), copies=copies, collated=collated, success=True)
        assert pages(data) == expected
        print(name, 'verified', len(expected), 'pages', flush=True)
    run('pdf-broken-png', (sources[0], ('broken.png', 'image/png')), success=False)
    print('All eight mixed-format IPP checks passed.', flush=True)


if __name__ == '__main__':
    main()
