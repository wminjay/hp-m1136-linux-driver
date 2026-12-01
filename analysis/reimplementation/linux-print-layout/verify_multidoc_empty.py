# SPDX-License-Identifier: GPL-2.0-or-later
"""Account for an empty PDF page range without printing a blank sheet."""
import gzip
from hashlib import sha256
import os
from pathlib import Path
import re
import struct
import subprocess

from layout import A4, URI, pdf
from raw_ipp import send_gzip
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
        last = index == len(documents)
        if path.endswith('.gz'):
            send_gzip(URI, Path(path).read_bytes(), job=job, last=last)
            continue
        request('Send-Document', f'''ATTR integer job-id {job}
ATTR boolean last-document {str(last).lower()}
ATTR mimetype document-format application/pdf
FILE {path}''')
    state = wait_for_job(name, job)
    compressed = sum(path.endswith('.gz') for path in documents)
    if compressed:
        log = '\n'.join(line for line in Path('scheduler.log').read_text().splitlines()
                        if f'[Job {job}]' in line)
        assert log.count('Started filter /tmp/m1136-layout/serverbin/filter/gziptoany') == compressed, log
        if 'broken-gzip.gz' in documents:
            assert 'Cannot decode complete CUPS gzip document' in log, log
        if 'over-member-limit.gz' in documents:
            assert 'CUPS gzip member limit exceeded' in log, log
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


def check_private_header(pdf_data):
    token_path = Path('render-token').resolve()
    token = token_path.read_bytes()
    assert len(token) == 32
    env = dict(os.environ, CONTENT_TYPE='application/pdf', CUPS_FILETYPE='document',
               M1136_RENDER_TOKEN_FILE=str(token_path))
    header = b'M13G' + token + struct.pack('>Q', len(pdf_data))
    wrong_token = bytes([token[0] ^ 1]) + token[1:]
    invalid = (
        ('short header', header[:-1], b'invalid private gzip PDF header'),
        ('wrong token', b'M13G' + wrong_token + header[-8:] + pdf_data, b'invalid private gzip PDF header'),
        ('short body', header + pdf_data[:-1], b'truncated private gzip PDF'),
        ('extra body', header + pdf_data + b'\0', b'private gzip PDF exceeds declared length'),
    )
    for nup in (1, 2):
        command = ('serverbin/filter/pdftopdf', '1', 'user', 'title', '1',
                   f'number-up={nup} page-ranges=2-2')

        def run(data, *args):
            return subprocess.run((*command, *args), input=data, capture_output=True, env=env, timeout=15)

        good = run(header + pdf_data)
        assert good.returncode == 0 and good.stdout == b'M13E' + token, good.stderr
        for name, data, error in invalid:
            result = run(data)
            assert result.returncode == 1 and not result.stdout and error in result.stderr, (name, result)
        assert not run(pdf_data).stdout.startswith(b'M13E'), 'unframed pipe issued an empty-selection receipt'
        # QPDF can accept leading bytes before a regular PDF. A file argument
        # still takes the PDF path, not the reserved pipe framing path.
        Path('not-a-private-pipe.pdf').write_bytes(invalid[1][1])
        result = run(b'', 'not-a-private-pipe.pdf')
        assert b'invalid private gzip PDF header' not in result.stderr, result
        print(f'nup{nup}-private-header: token and exact extent checked; ordinary pipe cannot attest', flush=True)


def main():
    pdf('a.pdf', [(*A4, [(70, 300, 49, 20)])])
    pdf('b.pdf', [(*A4, [(100, 500, 14, 26)]), (*A4, [(130, 400, 20, 38)])])
    pdf('c.pdf', [(*A4, [(70, 560, 38, 46)]), (*A4, [(320, 140, 15, 22)])])
    a = Path('a.pdf').read_bytes()
    damaged, changes = re.subn(rb'(startxref\s+)[0-9]+', rb'\g<1>1', a)
    assert changes == 1 and damaged != a
    Path('broken.pdf').write_bytes(damaged)
    compressed = gzip.compress(a[:3], mtime=0) + gzip.compress(a[3:], mtime=0)
    Path('a.pdf.gz').write_bytes(compressed)
    Path('b.pdf.gz').write_bytes(gzip.compress(Path('b.pdf').read_bytes(), mtime=0))
    check_private_header(a)
    # The complete decoded PDF is a legitimate empty selection, so a broken
    # later gzip member must not let the printable sibling through.
    Path('broken-gzip.gz').write_bytes(gzip.compress(a, mtime=0) + gzip.compress(b'\n', mtime=0)[:-3])
    Path('broken-pdf.gz').write_bytes(gzip.compress(damaged, mtime=0))
    Path('over-member-limit.gz').write_bytes(gzip.compress(a, mtime=0) + gzip.compress(b'', mtime=0) * 4096)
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
        check('compressed-skip-first', ('a.pdf.gz', 'b.pdf'), b)
        check('compressed-skip-last', ('b.pdf', 'a.pdf.gz'), b)
        check('compressed-all-empty', ('a.pdf.gz', 'a.pdf'), [])
        check('compressed-selected-page', ('a.pdf', 'b.pdf.gz'), b)
        check('invalid-compressed-first', ('broken-gzip.gz', 'b.pdf'), failed=True)
        check('invalid-compressed-last', ('b.pdf', 'broken-gzip.gz'), failed=True)
        check('malformed-compressed-pdf', ('b.pdf', 'broken-pdf.gz'), failed=True)
        check('over-member-limit', ('b.pdf', 'over-member-limit.gz'), failed=True)


if __name__ == '__main__':
    main()
