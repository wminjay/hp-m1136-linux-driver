# SPDX-License-Identifier: GPL-2.0-or-later
"""Check gzip member integrity through the real private IPP-to-backend path."""
import gzip
from hashlib import sha256
from pathlib import Path
import zlib

from layout import A4, URI, pdf, verify
from raw_ipp import send_gzip
from verify_multidoc import field, request, wait_for_job
from verify_multidoc_backend import CAPTURE, captured_raster, run


def submit(operation, name, source):
    if operation == 'Print-Job':
        job = send_gzip(URI, source, name=name)
    else:
        created = request('Create-Job', f'''ATTR name job-name {name}
GROUP job-attributes-tag
ATTR keyword media iso_a4_210x297mm''')
        job = field(created, 'job-id', 'integer')
        send_gzip(URI, source, job=job)
    state = wait_for_job(name, job)
    log = '\n'.join(line for line in Path('scheduler.log').read_text().splitlines()
                    if f'[Job {job}]' in line)
    assert 'Started filter /tmp/m1136-layout/serverbin/filter/gziptoany' in log, log
    events = CAPTURE / f'{job}.usb-events'
    marker = Path(f'backend-state/M1136.{job}.attempt')
    wire = CAPTURE / f'{job}.usb-zjs'
    assert Path('lease/device.lock').read_bytes() == b'' and not Path('backend-state/device.pending').exists()
    return job, state, log, events.read_text().splitlines() if events.exists() else [], marker, wire


def rejected(operation, name, source, diagnostic):
    _, state, log, events, marker, wire = submit(operation, name, source)
    assert state in ('aborted', 'canceled', 'processing-stopped'), log
    assert diagnostic in log, log
    assert not wire.exists() and not marker.exists(), (name, events)
    if events:
        assert events[0].startswith('backend ') and events[1:] == ['return 5'], events
    print(f'{name}: {state}, zero USB attempts', flush=True)


def large_member():
    # Incompressible input is not necessary to exercise the decoded-byte
    # budget. Produce a valid member with constant memory on an ARMv6 Pi.
    encoder = zlib.compressobj(wbits=16 + zlib.MAX_WBITS)
    block = bytes(64 * 1024)
    parts = [encoder.compress(block) for _ in range(2048)]
    parts.append(encoder.flush())
    return b''.join(parts)


def main():
    response = request('Get-Printer-Attributes', 'ATTR keyword requested-attributes compression-supported')
    assert 'gzip' in field(response, 'compression-supported', '1setOf keyword').split(',')
    pdf('marks.pdf', [(*A4, ((70, 700, 18, 18), (430, 145, 55, 25)))])
    original = Path('marks.pdf').read_bytes()
    expected, control = run('plain-control', (('marks.pdf', 'application/pdf'),),
                            success=True, print_job=True)
    control_raster = captured_raster(control)
    assert len(verify(control_raster, expected)) == 1
    one = gzip.compress(original, mtime=0)
    two = gzip.compress(original[:3], mtime=0) + gzip.compress(original[3:], mtime=0)
    assert gzip.decompress(two) == original
    later = gzip.compress(b'\n', mtime=0)
    bad_crc = later[:-8] + bytes([later[-8] ^ 1]) + later[-7:]
    for operation in ('Print-Job', 'Send-Document'):
        for case, source in (('one-member', one), ('two-members', two)):
            name = f'{operation}-{case}'
            job, state, log, events, marker, wire = submit(operation, name, source)
            assert state == 'completed', log
            assert events[0].startswith('backend ') and events[1:] == [
                'open', 'claim', f'write {len(expected)}', 'close', 'return 0'], events
            assert marker.read_text() == f'{len(expected)} {sha256(expected).hexdigest()}\n'
            assert wire.read_bytes() == expected and captured_raster(job) == control_raster
            print(f'{name}: one transfer, exact plain raster and ZJS SHA-256 {sha256(expected).hexdigest()}',
                  flush=True)
        # Each malformed case starts with a full printable PDF. A decoder
        # that stops at the first gzip member could incorrectly print it.
        for case, suffix in (('later-header', later[:3]), ('later-trailer', later[:-4]),
                             ('later-crc', bad_crc), ('trailing-bytes', b'not a gzip member')):
            rejected(operation, f'{operation}-{case}', one + suffix, 'Cannot decode complete CUPS gzip document')
    # Both otherwise-valid streams start with the complete printable PDF.
    rejected('Print-Job', 'Print-Job-decoded-limit', one + large_member(),
             'CUPS gzip decoded byte limit exceeded')
    rejected('Send-Document', 'Send-Document-member-limit', one + gzip.compress(b'', mtime=0) * 4096,
             'CUPS gzip member limit exceeded')


if __name__ == '__main__':
    main()
