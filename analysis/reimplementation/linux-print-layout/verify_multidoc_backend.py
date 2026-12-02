# SPDX-License-Identifier: GPL-2.0-or-later
"""Check atomic IPP multi-document admission with the real backend and fake USB."""
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import time

from driver_reimplementation import print_zjs as zjs
from driver_reimplementation.print_cups_usb import check_job
from driver_reimplementation.print_job import PROLOGUE
from layout import A4, pdf, verify
from verify_multidoc import field, request, submit_documents, wait_for_job


CAPTURE = Path('capture')
PDF = 'application/pdf'
RAW = 'application/vnd.cups-raw'


def using_private_renderer():
    wrapper = Path('usr/lib/m1136-independent/cups/filter/gstoraster').resolve()
    return Path('serverbin/filter/gstoraster').resolve() == wrapper


def captured_raster(job):
    raster = (CAPTURE / f'{job}.ras').read_bytes()
    if using_private_renderer():
        token = Path('render-token').read_bytes()
        assert raster.endswith(token)
        raster = raster[:-len(token)]
    return raster


def pages(data):
    """Use the independent JBIG-KIT decoder, including page framing and copies."""
    check_job(data)
    chunks = zjs.decode_stream(data[len(PROLOGUE):])
    images = []
    for start, head in enumerate(chunks):
        if head.kind != zjs.START_PAGE:
            continue
        copies, = (item.value for item in head.items if item.identifier == 4)
        end = start + 2
        while chunks[end].kind == zjs.JBIG_HID:
            end += 1
        encoded = chunks[start + 1].data + b''.join(
            chunk.data for chunk in chunks[start + 2:end]).rstrip(b'\0')
        bitmap = subprocess.run(('./decode-jbig',), input=encoded, check=True,
                                capture_output=True, timeout=10).stdout
        images.append((copies, sha256(bitmap).hexdigest()))
    return images


def run(name, documents, *, copies=1, collated=True, success, print_job=False, invoked=True):
    if print_job:
        (filename, mime_type), = documents
        copy_options = ''
        if copies != 1 or not collated:
            order = 'collated' if collated else 'uncollated'
            copy_options = (f'ATTR integer copies {copies}\n'
                            f'ATTR keyword multiple-document-handling separate-documents-{order}-copies\n')
        response = request('Print-Job', f'''ATTR name job-name {name}
ATTR mimetype document-format {mime_type}
GROUP job-attributes-tag
ATTR keyword media iso_a4_210x297mm
{copy_options}FILE {filename}''')
        job = field(response, 'job-id', 'integer')
        state = wait_for_job(name, job)
    else:
        job, state = submit_documents(name, documents, copies, collated)
    events_path = CAPTURE / f'{job}.usb-events'
    events = events_path.read_text(encoding='ascii').splitlines() if events_path.exists() else []
    attempts = [event for event in events if not event.startswith(('backend ', 'return '))]
    captured = CAPTURE / f'{job}.usb-zjs'
    pending = Path('backend-state/device.pending')
    marker = Path(f'backend-state/M1136.{job}.attempt')
    print(f'{name}: job {job} {state} {events}', flush=True)
    assert Path('lease/device.lock').read_bytes() == b'' and not pending.exists(), (name, events)
    if not success:
        assert state in ('aborted', 'canceled', 'processing-stopped'), (name, state, events)
        assert not attempts and not captured.exists() and not marker.exists(), (name, events)
        if invoked or events:
            assert len(events) == 2 and events[0].startswith('backend ') and events[1] == 'return 5', events
        return None, job
    assert state == 'completed', (name, state, events)
    assert events[0].startswith('backend ') and events[-1] == 'return 0', events
    data = captured.read_bytes()
    writes = [f'write {min(len(data) - pos, 65536)}' for pos in range(0, len(data), 65536)]
    assert attempts == ['open', 'claim', *writes, 'close'], (name, events)
    assert len(events) == 2 + len(attempts), events
    assert marker.read_text(encoding='ascii') == f'{len(data)} {sha256(data).hexdigest()}\n'
    print(f'{name}: one transfer, {len(data)} bytes, SHA-256 {sha256(data).hexdigest()}', flush=True)
    return data, job


def cancel_waiting_backend():
    name = 'cancel-waiting-backend'
    pdf('cancel.pdf', [(*A4, [(54, 170, 24, 20)])])
    response = request('Print-Job', f'''ATTR name job-name {name}
ATTR mimetype document-format {PDF}
GROUP job-attributes-tag
ATTR keyword media iso_a4_210x297mm
FILE cancel.pdf''')
    job = field(response, 'job-id', 'integer')
    gate = CAPTURE / f'{job}.producer-open'
    probe = CAPTURE / f'{job}.producer-probe'
    probed = CAPTURE / f'{job}.producer-probed'
    release = CAPTURE / f'{job}.producer-release'
    events = CAPTURE / f'{job}.usb-events'

    def read_events():
        return events.read_text().splitlines() if events.exists() else []

    try:
        deadline = time.monotonic() + int(os.getenv('M1136_MULTIDOC_SETTLE_SECONDS', '30'))
        while not (gate.exists() and gate.read_text().strip() and read_events()):
            assert time.monotonic() < deadline, 'producer or backend did not start'
            time.sleep(.05)
        producer, pipe = gate.read_text().split()
        assert producer.isdecimal() and pipe.startswith('pipe:['), (producer, pipe)
        before = read_events()
        assert len(before) == 1 and before[0].startswith('backend '), before
        request('Cancel-Job', f'ATTR integer job-id {job}')
        deadline = time.monotonic() + 5
        while read_events() == before:
            assert time.monotonic() < deadline, 'backend did not exit while the producer remained open'
            time.sleep(.05)
        assert read_events() == [*before, 'return 5']
        probe.touch()
        deadline = time.monotonic() + 3
        while not (probed.exists() and probed.read_text().strip()):
            assert time.monotonic() < deadline, 'producer pipe closed before cancellation completed'
            time.sleep(.05)
        assert probed.read_text().split() == [producer, pipe]
        assert wait_for_job(name, job) == 'canceled'
        assert not (CAPTURE / f'{job}.usb-zjs').exists()
        assert not Path(f'backend-state/M1136.{job}.attempt').exists()
        assert not Path('backend-state/device.pending').exists()
        assert Path('lease/device.lock').read_bytes() == b''
        print('Cancel-Job: backend returned 5 with the producer pipe still open, no USB attempts', flush=True)
    finally:
        release.touch()
    run('after-cancel-control', (('cancel.pdf', PDF),), success=True, print_job=True)


def main():
    if Path('cancel-test-enabled').exists():
        cancel_waiting_backend()
        return
    capability = request('Get-Printer-Attributes',
                         'ATTR keyword requested-attributes multiple-document-jobs-supported')
    assert field(capability, 'multiple-document-jobs-supported', 'boolean') == 'true'
    pdf('a.pdf', [(*A4, [(54, 170, 24, 20)]), (*A4, [(84, 320, 28, 14)])])
    pdf('b.pdf', [(*A4, [(126, 170, 24, 20)]), (*A4, [(164, 428, 32, 12)])])
    Path('bad.pdf').write_bytes(b'%PDF-1.4\nMalformed PDF input\n%%EOF\n')
    a_doc, b_doc, bad_doc = ('a.pdf', PDF), ('b.pdf', PDF), ('bad.pdf', PDF)
    a, a_job = run('pdf-a-control', (a_doc,), success=True, print_job=True)
    b, b_job = run('pdf-b-control', (b_doc,), success=True)
    # For controls, prove the compressed output independently matches the CUPS raster.
    verify(captured_raster(a_job), a)
    verify(captured_raster(b_job), b)
    a_pages, b_pages = pages(a), pages(b)
    one_copy = a_pages + b_pages
    assert len(a_pages) == len(b_pages) == 2 and len(set(one_copy)) == 4
    assert all(copies == 1 for copies, _ in one_copy)
    collated_order = one_copy * 2
    uncollated_order = [page for page in one_copy for _ in range(2)]
    cases = (
        ('one-collated', (a_doc,), 2, True, a_pages * 2),
        ('one-uncollated', (a_doc,), 2, False, [page for page in a_pages for _ in range(2)]),
        ('two-one-copy', (a_doc, b_doc), 1, True, one_copy),
        ('two-collated', (a_doc, b_doc), 2, True, collated_order),
        ('two-uncollated', (a_doc, b_doc), 2, False, uncollated_order),
    )
    for name, documents, copies, collated, expected in cases:
        data, _ = run(name, documents, copies=copies, collated=collated, success=True)
        actual = pages(data)
        assert actual == expected, (name, actual, expected)
        indices = [one_copy.index(page) for page in actual]
        labels = ['AB'[index // 2] + str(index % 2 + 1) for index in indices]
        print(f'{name}: exact bitmap order {" ".join(labels)}', flush=True)
    for name, documents in (('failed-first', (bad_doc, b_doc)), ('failed-last', (a_doc, bad_doc))):
        run(name, documents, success=False)

    Path('raw-a.zjs').write_bytes(a)
    Path('raw-b.zjs').write_bytes(b)
    raw_a, raw_b = ('raw-a.zjs', RAW), ('raw-b.zjs', RAW)
    raw, _ = run('explicit-raw-control', (raw_a,), success=True)
    assert raw == a
    run('explicit-raw-with-copies', (raw_a,), copies=2, success=False)
    run('two-raw', (raw_a, raw_b), success=False, invoked=False)
    run('raw-then-filtered', (raw_a, b_doc), success=False, invoked=False)
    run('filtered-then-raw', (a_doc, raw_b), success=False)

    queue_default = request('Get-Printer-Attributes',
                            'ATTR keyword requested-attributes multiple-document-handling-default')
    default_handling = field(queue_default, 'multiple-document-handling-default', 'keyword', missing='absent')
    print(f'Queue multiple-document-handling-default: {default_handling}', flush=True)
    default_order = {
        'absent': uncollated_order,
        'separate-documents-collated-copies': collated_order,
        'separate-documents-uncollated-copies': uncollated_order,
    }[default_handling]
    data, _ = run('two-handling-omitted', (a_doc, b_doc), copies=2, collated=None, success=True)
    assert pages(data) == default_order

    configured = 'separate-documents-collated-copies'
    subprocess.run(('lpadmin', '-p', 'M1136', '-o', f'multiple-document-handling-default={configured}'),
                   check=True, timeout=15)
    queue_default = request('Get-Printer-Attributes',
                            'ATTR keyword requested-attributes multiple-document-handling-default')
    assert field(queue_default, 'multiple-document-handling-default', 'keyword') == configured
    data, _ = run('two-handling-queue-default', (a_doc, b_doc), copies=2, collated=None, success=True)
    assert pages(data) == collated_order


if __name__ == '__main__':
    try:
        main()
    except Exception:
        # Keep scheduler diagnostics available when the transient container exits.
        lines = Path('scheduler.log').read_text(encoding='utf-8', errors='replace').splitlines()
        print('\n'.join([line for line in lines if '[Job ' in line or line.startswith('E ')][-100:]))
        raise
