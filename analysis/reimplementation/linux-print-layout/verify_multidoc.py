# SPDX-License-Identifier: GPL-2.0-or-later
"""Observe document boundaries at the backend of a private CUPS queue."""
from hashlib import sha256
import os
from pathlib import Path
import re
import subprocess
import time

from driver_reimplementation import print_zjs as zjs
from driver_reimplementation.print_cups_usb import check_job
from driver_reimplementation.print_job import PROLOGUE
from layout import A4, URI, pdf


def request(operation, attributes):
    template = Path('multidoc.test')
    template.write_text(f'''{{
OPERATION {operation}
GROUP operation-attributes-tag
ATTR charset attributes-charset utf-8
ATTR language attributes-natural-language en
ATTR uri printer-uri $uri
ATTR name requesting-user-name root
{attributes}
STATUS successful-ok
}}
''', encoding='ascii')
    return subprocess.run(('ipptool', '-tv', URI, str(template)), capture_output=True,
                          check=True, text=True, timeout=15).stdout


def field(response, name, kind, *, missing=None):
    values = re.findall(rf'^\s+{name} \({kind}\) = (.+)$', response, flags=re.MULTILINE)
    if not values and missing is not None:
        return missing
    assert len(values) == 1, response
    return values[0]


def submit(name, sources, copies=1, collated=True):
    job, state = submit_documents(name, [(filename, 'application/pdf') for filename in sources],
                                  copies, collated)
    active = (Path('capture') / (job + '.active.ipp')).read_text(encoding='ascii')
    assert field(active, 'job-state', 'enum') == 'processing', active
    count = int(field(active, 'number-of-documents', 'integer'))
    assert count == len(sources), (name, count, len(sources), state)
    data = (Path('capture') / (job + '.zjs')).read_bytes()
    try:
        check_job(data)
    except ValueError as error:
        verdict = str(error)
    else:
        verdict = 'validated'
    documents = summarize(data)
    print(f'{name}: {state}, IPP documents={count}, ZJS documents={len(documents)}, '
          f'lab65 validation={verdict}', flush=True)
    for pages in documents:
        print(pages, flush=True)
    return state, documents, verdict


def submit_documents(name, sources, copies=1, collated=True):
    handling = ''
    if collated is not None:
        keyword = 'collated' if collated else 'uncollated'
        handling = f'\nATTR keyword multiple-document-handling separate-documents-{keyword}-copies'
    created = request('Create-Job', f'''ATTR name job-name {name}
GROUP job-attributes-tag
ATTR keyword media iso_a4_210x297mm
ATTR integer copies {copies}{handling}''')
    job = field(created, 'job-id', 'integer')
    for index, (filename, mime_type) in enumerate(sources, start=1):
        last = 'true' if index == len(sources) else 'false'
        request('Send-Document', f'''ATTR integer job-id {job}
ATTR boolean last-document {last}
ATTR mimetype document-format {mime_type}
FILE {filename}''')
    return job, wait_for_job(name, job)


def wait_for_job(name, job):
    deadline = time.monotonic() + int(os.environ.get('M1136_MULTIDOC_SETTLE_SECONDS', '30'))
    while time.monotonic() < deadline:
        response = request('Get-Job-Attributes', f'''ATTR integer job-id {job}
ATTR keyword requested-attributes job-state''')
        state = field(response, 'job-state', 'enum')
        if state in ('completed', 'aborted', 'canceled', 'processing-stopped', 'pending-held'):
            break
        time.sleep(0.1)
    else:
        raise RuntimeError(f'{name} did not settle')
    return state


def summarize(data):
    # Each capture consists of complete filter outputs. Use ZJS lengths so
    # patterns inside compressed payloads cannot be mistaken for boundaries.
    prefix = PROLOGUE + zjs.MAGIC
    offset = 0
    documents = []
    while offset < len(data):
        begin = offset
        assert data.startswith(prefix, begin)
        offset += len(prefix)
        while offset < len(data):
            size, kind, *_ = zjs.HEADER.unpack_from(data, offset)
            assert size >= zjs.HEADER.size and offset + size <= len(data)
            offset += size
            if kind == zjs.END_DOC:
                break
        fragment = data[begin:offset]
        check_job(fragment)
        chunks = zjs.decode_stream(fragment[len(PROLOGUE):])
        starts = [i for i, chunk in enumerate(chunks) if chunk.kind == zjs.START_PAGE]
        pages = []
        for first, last in zip(starts, [*starts[1:], len(chunks) - 1]):
            copies, = (item.value for item in chunks[first].items if item.identifier == 4)
            image = b''.join(chunk.data for chunk in chunks[first + 1:last]
                             if chunk.kind == zjs.JBIG_HID)
            pages.append((copies, sha256(image).hexdigest()))
        documents.append(pages)
    return documents


def main():
    capability = request('Get-Printer-Attributes',
                         'ATTR keyword requested-attributes multiple-document-jobs-supported')
    assert field(capability, 'multiple-document-jobs-supported', 'boolean') == 'true'
    pdf('a.pdf', [(*A4, [(54, 170, 24, 20)]), (*A4, [(84, 320, 28, 14)])])
    pdf('b.pdf', [(*A4, [(126, 170, 24, 20)])])
    Path('bad.pdf').write_bytes(b'%PDF-1.4\nMalformed PDF input\n%%EOF\n')
    state, first, verdict = submit('one-control', ('a.pdf',))
    assert (state, verdict) == ('completed', 'validated')
    state, second, verdict = submit('second-control', ('b.pdf',))
    assert (state, verdict) == ('completed', 'validated')
    a, = first
    b, = second
    assert len(a) == 2 and len(b) == 1 and len(set(a + b)) == 3
    invalid = 'Invalid chunk extent'
    assert submit('two-one-copy', ('a.pdf', 'b.pdf')) == ('completed', [a, b], invalid)
    assert submit('two-collated', ('a.pdf', 'b.pdf'), 2) == ('completed', [a * 2, b * 2], invalid)
    assert submit('two-uncollated', ('a.pdf', 'b.pdf'), 2, collated=False) == (
        'completed', [[page for page in a for _ in range(2)], b * 2], invalid)
    assert submit('failed-first', ('bad.pdf', 'b.pdf')) == ('processing-stopped', [b], 'validated')
    assert submit('failed-last', ('a.pdf', 'bad.pdf')) == ('processing-stopped', [a], 'validated')


if __name__ == '__main__':
    main()
