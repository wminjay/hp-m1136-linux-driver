# SPDX-License-Identifier: GPL-2.0-or-later
"""Assert the actual IPP copy order and the complete emitted ZJS stream."""

import hashlib
import mmap
import os
from pathlib import Path
import re
import subprocess
import time

from driver_reimplementation import print_zjs as zjs
from driver_reimplementation.print_job import PROLOGUE
from layout import A4, URI, pdf, verify as verify_pixels


def ipp(name, body):
    test = Path(name + '.test')
    test.write_text('{' + body + '}\n', encoding='ascii')
    return subprocess.run(('ipptool', '-tv', URI, str(test)), check=True,
                          capture_output=True, timeout=15).stdout


def submit(name, source, copies, handling, *, failed=False):
    result = ipp(name, f'''
OPERATION Print-Job
GROUP operation-attributes-tag
ATTR charset attributes-charset utf-8
ATTR language attributes-natural-language en
ATTR uri printer-uri $uri
ATTR name requesting-user-name root
ATTR name job-name {name}
ATTR mimetype document-format application/pdf
ATTR boolean ipp-attribute-fidelity false
GROUP job-attributes-tag
ATTR keyword media iso_a4_210x297mm
ATTR integer copies {copies}
ATTR keyword multiple-document-handling separate-documents-{handling}-copies
FILE {source}
STATUS successful-ok
DISPLAY job-id
''')
    (jid,) = re.findall(rb'^\s+job-id \(integer\) = ([0-9]+)\s*$', result, re.M)
    jid = jid.decode()
    limit = time.monotonic() + int(os.environ.get('M1136_COPY_SETTLE_SECONDS', '45'))
    while time.monotonic() < limit:
        status = ipp(name + '-status', f'''
OPERATION Get-Job-Attributes
GROUP operation-attributes-tag
ATTR charset attributes-charset utf-8
ATTR language attributes-natural-language en
ATTR uri printer-uri $uri
ATTR integer job-id {jid}
ATTR keyword requested-attributes job-state,job-state-reasons
STATUS successful-ok
DISPLAY job-state
DISPLAY job-state-reasons
''')
        (state,) = re.findall(rb'^\s+job-state \(enum\) = (\S+)\s*$', status, re.M)
        if state in (b'completed', b'aborted', b'canceled', b'processing-stopped'):
            break
        time.sleep(0.1)
    else:
        raise RuntimeError(f'No settled job result for {name}. Last reported state: {state!r}')
    capture = Path(f'capture/{jid}.zjs')
    if not capture.exists():
        raise RuntimeError(f'Job {jid} ({name}) settled as {state.decode()} without a backend capture')
    binary = capture.read_bytes()
    if failed:
        lines = Path('scheduler.log').read_text().splitlines()
        assert state in (b'aborted', b'processing-stopped') and not binary and any(
            f'[Job {jid}] CUPS raster page or copy count out of range' in line for line in lines) and any(
            f'[Job {jid}]' in line and 'rastertom1136)' in line and 'stopped with status 1' in line
            for line in lines), (state, len(binary))
        print(f'{name}: accepted then {state.decode()} at the 32-raster-page boundary, zero ZJS bytes', flush=True)
        return None
    assert state == b'completed' and binary.startswith(PROLOGUE), (state, len(binary))
    with Path(f'capture/{jid}.ras').open('rb') as source_file, mmap.mmap(
            source_file.fileno(), 0, access=mmap.ACCESS_READ) as raster:
        pages = verify_pixels(raster, binary)
    print(f'{name}: {len(pages)} exact decoded pages, {len(binary)} ZJS bytes, '
          f'SHA-256 {hashlib.sha256(binary).hexdigest()}', flush=True)
    return pages, binary


def chunks_by_page(binary):
    chunks = zjs.decode_stream(binary[len(PROLOGUE):])
    indexes = [index for index, chunk in enumerate(chunks) if chunk.kind == zjs.START_PAGE]
    assert chunks[-1].kind == zjs.END_DOC
    boundaries = zip(indexes, [*indexes[1:], len(chunks) - 1])
    return chunks[:indexes[0]], [chunks[first:last] for first, last in boundaries], chunks[-1:]


def repeated_bytes(original, requested_order):
    header, pages, footer = chunks_by_page(original)
    return PROLOGUE + zjs.encode_stream(header + tuple(chunk for index in requested_order for chunk in pages[index]) + footer)


def main():
    if not __debug__:
        raise RuntimeError('Copy boundary checks require Python assertions enabled')
    patterns = [(*A4, [(70 + index * 15, 130 + index * 20, 23, 16)]) for index in range(17)]
    pdf('asymmetric-17.pdf', patterns)
    pdf('asymmetric-16.pdf', patterns[:16])
    pages, wire = submit('one-copy-17', 'asymmetric-17.pdf', 1, 'collated')
    assert len(pages) == len({page['sha256'] for page in pages}) == 17
    boundary, boundary_wire = submit('collated-16-by-2', 'asymmetric-16.pdf', 2, 'collated')
    assert boundary == pages[:16] * 2
    assert boundary_wire == repeated_bytes(wire, list(range(16)) * 2)
    failed = os.environ['M1136_COPY_EXPECT_BASELINE'] == '1'
    for name, order in (('collated', list(range(17)) * 2),
                        ('uncollated', [page for page in range(17) for _ in range(2)])):
        result = submit(name + '-17-by-2', 'asymmetric-17.pdf', 2, name, failed=failed)
        if result is not None:
            actual, actual_wire = result
            assert actual == [pages[page] for page in order], f'Unexpected {name} pixels or page order'
            assert actual_wire == repeated_bytes(wire, order), f'Unexpected {name} ZJS page bytes or framing'
    print('Verified IPP copy boundary and independent one-copy controls.', flush=True)


if __name__ == '__main__':
    main()
