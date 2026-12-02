# SPDX-License-Identifier: GPL-2.0-or-later
"""Generate a two-sheet A/B witness and replay it on the isolated Pi CUPS queue."""
import argparse
import hashlib
import json
from pathlib import Path

from verify import A4, pdf, verify as compare_raster

# Block letters read at arm's length without depending on the host PDF fonts.
GLYPHS = (
    ('01110', '11011', '10001', '11111', '10001', '10001', '10001'),
    ('11110', '10001', '10001', '11110', '10001', '10001', '11110'),
)


def witness(path):
    pages = []
    for pattern in GLYPHS:
        marks = [(50, 760, 24, 8), (516, 67, 8, 22)]  # Top-left dash; bottom-right bar.
        for row, pixels in enumerate(pattern):
            marks.extend((262 + col * 14, 455 - row * 14, 14, 14)
                         for col, ink in enumerate(pixels) if ink == '1')
        pages.append((*A4, marks))
    pdf(path, pages)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify():
    from verify_multidoc_backend import captured_raster, run

    if not __debug__:
        raise RuntimeError('Copy witness checks require Python assertions enabled')
    filename = Path('m1136-a4-copy-witness.pdf')
    digest = witness(filename)
    doc = ((filename.name, 'application/pdf'),)
    expected = {'single': 'AB', 'collated': 'ABAB', 'uncollated': 'AABB'}
    results = {}
    for name, sequence in expected.items():
        wire, job = run(f'copy-witness-{name}', doc, copies=len(sequence) // 2,
                        collated=name != 'uncollated', success=True, print_job=True)
        pages = compare_raster(captured_raster(job), wire)
        assert len(pages) == len(sequence), (name, pages)
        if name == 'single':
            assert len({page['sha256'] for page in pages}) == 2
            assert all(0 < page['ink'] < 0.015 * 4800 * 6827 for page in pages), pages
            reference = dict(zip(sequence, pages))
        assert pages == [reference[letter] for letter in sequence], (name, sequence, pages)
        results[name] = dict(order=sequence, job_id=job, zjs_sha256=hashlib.sha256(wire).hexdigest())
    print(json.dumps(dict(pdf_sha256=digest, results=results,
                          scope='real CUPS and packaged driver; simulated USB only'), sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--generate', type=Path, help='write only the non-sensitive PDF; no CUPS access')
    args = parser.parse_args()
    if args.generate is not None:
        if args.generate.exists():
            parser.error('output already exists')
        print(witness(args.generate))
    else:
        verify()


if __name__ == '__main__':
    main()
