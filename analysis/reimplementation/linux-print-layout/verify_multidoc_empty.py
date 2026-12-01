# SPDX-License-Identifier: GPL-2.0-or-later
"""Account for an empty PDF page range without printing a blank sheet."""
import gzip
from hashlib import sha256
from pathlib import Path
import re

from layout import A4, pdf
from verify_multidoc import field, request, wait_for_job
from verify_multidoc_backend import pages


def submit(name, documents, nup, expected=None, *, copies=1, failed=False):
    response = request('Create-Job', f'''ATTR name job-name {name}
GROUP job-attributes-tag
ATTR keyword media iso_a4_210x297mm
ATTR keyword multiple-document-handling separate-documents-collated-copies
ATTR rangeOfInteger page-ranges 2-2
ATTR integer number-up {nup}
ATTR integer copies {copies}''')
    job = field(response, 'job-id', 'integer')
    for index, path in enumerate(documents, start=1):
        last = str(index == len(documents)).lower()
        compression = 'gzip' if path.endswith('.gz') else 'none'
        request('Send-Document', f'''ATTR integer job-id {job}
ATTR boolean last-document {last}
ATTR mimetype document-format application/pdf
ATTR keyword compression {compression}
FILE {path}''')
    state = wait_for_job(name, job)
    path = Path('capture') / f'{job}.usb-events'
    events = path.read_text().splitlines() if path.exists() else []
    wire = Path('capture') / f'{job}.usb-zjs'
    marker = Path('backend-state') / f'M1136.{job}.attempt'
    assert Path('lease/device.lock').read_bytes() == b''
    assert not Path('backend-state/device.pending').exists()
    assert events and events[0].startswith('backend '), (name, state, events)
    if failed or expected == []:
        states = ('processing-stopped', 'canceled', 'aborted') if failed else ('completed',)
        assert state in states and events[1:] == [f'return {5 if failed else 0}'], (name, state, events)
        assert not wire.exists() and not marker.exists(), (name, events)
        print(f'{name}: {state}, no USB attempt', flush=True)
        return []
    assert state == 'completed', (name, state, events)
    data = wire.read_bytes()
    bitmaps = pages(data)
    assert bitmaps and all(count == 1 for count, _ in bitmaps)
    if expected is None:
        assert len(bitmaps) == 1
    else:
        assert bitmaps == expected, (name, bitmaps, expected)
    assert events[1:] == ['open', 'claim', f'write {len(data)}', 'close', 'return 0'], (name, events)
    assert marker.read_text() == f'{len(data)} {sha256(data).hexdigest()}\n'
    print(f'{name}: {len(bitmaps)} exact pages in one USB transaction', flush=True)
    return bitmaps


def main():
    pdf('a.pdf', [(*A4, [(70, 300, 49, 20)])])
    pdf('b.pdf', [(*A4, [(100, 500, 14, 26)]), (*A4, [(130, 400, 20, 38)])])
    pdf('c.pdf', [(*A4, [(70, 560, 38, 46)]), (*A4, [(320, 140, 15, 22)])])
    a = Path('a.pdf').read_bytes()
    damaged, changes = re.subn(rb'(startxref\s+)[0-9]+', rb'\g<1>1', a)
    assert changes == 1 and damaged != a
    Path('broken.pdf').write_bytes(damaged)
    Path('a.pdf.gz').write_bytes(gzip.compress(a, mtime=0))
    for nup in (1, 2):
        def check(name, documents, expected=None, **options):
            return submit(f'nup{nup}-{name}', documents, nup, expected, **options)

        b = check('b-only', ('b.pdf',))
        c = check('c-only', ('c.pdf',))
        assert b != c
        check('skip-first', ('a.pdf', 'b.pdf'), b)
        check('skip-last', ('b.pdf', 'a.pdf'), b)
        check('three-docs-two-copies', ('b.pdf', 'a.pdf', 'c.pdf'), (b + c) * 2, copies=2)
        check('all-empty', ('a.pdf', 'a.pdf'), [])
        check('bad-reference', ('broken.pdf', 'b.pdf'), failed=True)
        check('empty-and-bad-reference', ('a.pdf', 'broken.pdf'), failed=True)
        check('compressed-no-proof', ('a.pdf.gz', 'b.pdf'), failed=True)


if __name__ == '__main__':
    main()
