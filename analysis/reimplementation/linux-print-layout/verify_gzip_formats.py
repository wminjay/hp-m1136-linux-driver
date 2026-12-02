# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify exact gzip submissions for non-PDF formats on an isolated CUPS queue."""
import gzip
from hashlib import sha256
from pathlib import Path

from layout import URI
from raw_ipp import send_gzip
from verify_multidoc import field, request, wait_for_job
from verify_multidoc_backend import CAPTURE, pages, run
from verify_multidoc_formats import make_png


RAW = 'application/vnd.cups-raw'


def submit(name, data, mime, *, send=False, expected=None):
    if send:
        response = request('Create-Job', f'''ATTR name job-name {name}
GROUP job-attributes-tag
ATTR keyword media iso_a4_210x297mm''')
        job = field(response, 'job-id', 'integer')
        send_gzip(URI, data, job=job, mime=mime)
    else:
        job = send_gzip(URI, data, name=name, mime=mime)
    return check(name, job, expected)


def check(name, job, expected, *, gzip_filters=1):
    state = wait_for_job(name, job)
    log = '\n'.join(line for line in Path('scheduler.log').read_text().splitlines()
                    if f'[Job {job}]' in line)
    trace = CAPTURE / f'{job}.usb-events'
    events = trace.read_text().splitlines() if trace.exists() else []
    wire = CAPTURE / f'{job}.usb-zjs'
    attempt = Path(f'backend-state/M1136.{job}.attempt')
    assert Path('lease/device.lock').read_bytes() == b''
    assert not Path('backend-state/device.pending').exists()
    starts = sum('Started filter /tmp/m1136-layout/serverbin/filter/gziptoany' in line
                 for line in log.splitlines())
    assert starts == gzip_filters, (name, log)
    if expected is None:
        assert state in ('aborted', 'canceled', 'processing-stopped'), (name, state, log)
        assert 'Cannot decode complete CUPS gzip document' in log, (name, log)
        assert not wire.exists() and not attempt.exists(), (name, events)
        if events:
            assert events[0].startswith('backend ') and events[1:] == ['return 5'], (name, events)
        print(f'{name}: {state}, zero USB attempts', flush=True)
        return
    assert state == 'completed', (name, state, log)
    assert events and events[0].startswith('backend ') and events[1:] == [
        'open', 'claim', f'write {len(expected)}', 'close', 'return 0'], (name, events)
    assert wire.read_bytes() == expected, (name, sha256(wire.read_bytes()).hexdigest())
    digest = sha256(expected).hexdigest()
    assert attempt.read_text() == f'{len(expected)} {digest}\n', (name, events)
    print(f'{name}: one exact {len(expected)}-byte USB write, SHA-256 {digest}', flush=True)


def check_mixed(png, text):
    control, _ = run('plain-mixed', (('fixture.png', 'image/png'), ('fixture.txt', 'text/plain')),
                     success=True)
    assert pages(control) == pages(png) + pages(text)
    inputs = tuple(gzip.compress(Path(path).read_bytes(), mtime=0)
                   for path in ('fixture.png', 'fixture.txt'))
    short_member = gzip.compress(b'\n', mtime=0)[:-4]
    for failed_position in (None, 0, 1):
        label = 'good' if failed_position is None else f'bad-{failed_position + 1}'
        name = f'gzip-mixed-{label}'
        response = request('Create-Job', f'''ATTR name job-name {name}
GROUP job-attributes-tag
ATTR keyword media iso_a4_210x297mm''')
        job = field(response, 'job-id', 'integer')
        for index, (source, mime) in enumerate(zip(inputs, ('image/png', 'text/plain'))):
            data = source + short_member if index == failed_position else source
            send_gzip(URI, data, job=job, last=index == len(inputs) - 1, mime=mime)
        check(name, job, control if failed_position is None else None, gzip_filters=2)


def main():
    make_png(Path('fixture.png'))
    Path('fixture.txt').write_bytes(b'M1136 gzip text fixture\n\nSecond short line.\n')
    png, _ = run('plain-png', (('fixture.png', 'image/png'),), success=True, print_job=True)
    text, _ = run('plain-text', (('fixture.txt', 'text/plain'),), success=True, print_job=True)
    assert len(pages(png)) == len(pages(text)) == 1 and png != text
    Path('fixture.zjs').write_bytes(png)
    raw, _ = run('plain-raw', (('fixture.zjs', RAW),), success=True, print_job=True)
    assert raw == png
    for name, data, mime, reference in (
        ('png', Path('fixture.png').read_bytes(), 'image/png', png),
        ('text', Path('fixture.txt').read_bytes(), 'text/plain', text),
        ('raw', raw, RAW, raw),
    ):
        single = gzip.compress(data, mtime=0)
        multiple = gzip.compress(data[:3], mtime=0) + gzip.compress(data[3:], mtime=0)
        corrupt = single + gzip.compress(b'\n', mtime=0)[:-4]
        for operation, send in (('Print-Job', False), ('Send-Document', True)):
            prefix = f'{operation}-{name}'
            submit(f'{prefix}-one', single, mime, send=send, expected=reference)
            submit(f'{prefix}-two', multiple, mime, send=send, expected=reference)
            submit(f'{prefix}-bad-tail', corrupt, mime, send=send)
    check_mixed(png, text)


if __name__ == '__main__':
    main()
