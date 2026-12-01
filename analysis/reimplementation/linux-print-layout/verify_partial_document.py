# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise a Ghostscript failure after one complete page of a two-page PDF."""
import gzip
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import time

from layout import A4, URI, pdf, verify
from raw_ipp import send_gzip
from verify_multidoc import field, request, wait_for_job
from verify_multidoc_backend import captured_raster, pages, run, using_private_renderer


CAPTURE = Path('capture')


def print_job(name, filename, mime_type='application/pdf', compression='none'):
    if compression == 'gzip':
        job = send_gzip(URI, Path(filename).read_bytes(), name=name, mime=mime_type)
    else:
        reply = request('Print-Job', f'''ATTR name job-name {name}
ATTR mimetype document-format {mime_type}
GROUP job-attributes-tag
ATTR keyword media iso_a4_210x297mm
FILE {filename}''')
        job = field(reply, 'job-id', 'integer')
    state = wait_for_job(name, job)
    logs = '\n'.join(line for line in Path('scheduler.log').read_text().splitlines()
                     if f'[Job {job}]' in line)
    return job, state, logs


def children(pid):
    path = Path(f'/proc/{pid}/task/{pid}/children')
    return [int(value) for value in path.read_text().split()] if path.exists() else []


def running(pid):
    path = Path(f'/proc/{pid}/stat')
    return path.exists() and path.read_text().rsplit(') ', 1)[1].split()[0] != 'Z'


def cancel_renderer():
    env = dict(os.environ, CONTENT_TYPE='application/vnd.cups-pdf',
               PPD=str(Path('config/ppd/M1136.ppd').resolve()))
    command = ('serverbin/filter/gstoraster', '123', 'root', 'cancel-probe', '1', 'PageSize=A4', 'two.pdf')
    with open('canceled.ras', 'wb') as output, open('canceled.log', 'wb') as error:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=output, stderr=error, env=env)
        try:
            deadline = time.monotonic() + 5
            descendants = []
            while process.poll() is None and time.monotonic() < deadline:
                helper = children(process.pid)
                if helper:
                    ghostscript = children(helper[0])
                    if ghostscript:
                        descendants = helper + ghostscript
                        break
                time.sleep(0.005)
            assert len(descendants) == 2, descendants
            process.terminate()
            assert process.wait(timeout=5) == 1
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
    deadline = time.monotonic() + 2
    while any(map(running, descendants)) and time.monotonic() < deadline:
        time.sleep(0.005)
    assert not any(map(running, descendants)), descendants
    assert not Path('canceled.ras').read_bytes().endswith(Path('render-token').read_bytes())
    print('PASS TERM: renderer and Ghostscript stopped; no success receipt')


def main():
    # Same valid PDF for both submissions. The second page does substantially
    # more work so RLIMIT_CPU strikes between complete raster page writes.
    pdf('two.pdf', [(*A4, [(54, 170, 24, 20)]),
                    (*A4, [(126, 170, 24, 20)] * 1_000_000)])
    control, control_job = run('renderer-control', (('two.pdf', 'application/pdf'),),
                               success=True, print_job=True)
    full = captured_raster(control_job)
    control_pages = pages(control)
    assert len(control_pages) == 2 and len(set(control_pages)) == 2
    assert len(verify(full, control)) == 2

    job, state, logs = print_job('renderer-interrupted', 'two.pdf')
    partial = (CAPTURE / f'{job}.ras').read_bytes()
    assert len(partial) == 4_098_000, ('rerun with a suitable CPU limit', len(partial))
    assert partial == full[:len(partial)] and len(partial) < len(full)
    assert 'gstoraster) stopped with status 1.' in logs, logs
    events = (CAPTURE / f'{job}.usb-events').read_text().splitlines()
    wire_path = CAPTURE / f'{job}.usb-zjs'
    marker = Path(f'backend-state/M1136.{job}.attempt')
    assert Path('lease/device.lock').read_bytes() == b'' and not Path('backend-state/device.pending').exists()
    if os.environ.get('M1136_LAYOUT_EXPECT_PARTIAL') == '1':
        assert state == 'processing-stopped', (state, logs)
        wire = wire_path.read_bytes()
        assert pages(wire) == control_pages[:1] and len(verify(partial, wire)) == 1
        assert events[1:] == ['open', 'claim', f'write {len(wire)}', 'close', 'return 0']
        assert marker.read_text() == f'{len(wire)} {sha256(wire).hexdigest()}\n'
        print(f'KNOWN FAILURE {state}: one complete raster page transferred, SHA-256 {sha256(wire).hexdigest()}')
    else:
        assert state in ('aborted', 'canceled', 'processing-stopped'), (state, logs)
        assert not wire_path.exists() and not marker.exists(), events
        assert events[-1:] == ['return 5'] and len(events) == 2, events
        assert 'missing renderer success receipt' in logs, logs
        print(f'PASS {state}: renderer failed after one complete raster page, zero USB transactions')

    Path('direct.ras').write_bytes(full)
    Path('direct.ras.gz').write_bytes(gzip.compress(full, mtime=0))
    for name, filename, compression in (('direct-raster', 'direct.ras', 'none'),
                                         ('gzip-direct-raster', 'direct.ras.gz', 'gzip')):
        job, state, logs = print_job(name, filename, 'application/vnd.cups-raster', compression)
        assert state == 'completed', logs
        assert 'Started filter /tmp/m1136-layout/serverbin/filter/gstoraster' not in logs, logs
        assert ('Started filter /tmp/m1136-layout/serverbin/filter/gziptoany' in logs) == (compression == 'gzip')
        wire = (CAPTURE / f'{job}.usb-zjs').read_bytes()
        assert wire == control, (name, sha256(wire).hexdigest())
        print(f'PASS {name}: one complete direct raster, identical ZJS output')

    for name, mime in (('pwg', 'image/pwg-raster'), ('urf', 'image/urf')):
        filename = f'rendered.{name}'
        subprocess.run(('./make-quality-raster', name, filename), check=True, timeout=15)
        job, state, logs = print_job(name, filename, mime)
        assert state == 'completed', logs
        assert 'Started filter /tmp/m1136-layout/serverbin/filter/gstoraster' in logs, logs
        wire = (CAPTURE / f'{job}.usb-zjs').read_bytes()
        assert len(pages(wire)) == 1
        print(f'PASS {name}: one complete raster rendered through Ghostscript')
    if using_private_renderer():
        cancel_renderer()


if __name__ == '__main__':
    main()
