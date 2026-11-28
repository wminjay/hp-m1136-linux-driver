#!/usr/bin/env python3
"""One-shot fixed GET of the M1136 USB EWS consumable resource.

Dry-run by default. No arbitrary URLs, POST/PUT, redirects, authentication
changes, scanner access or USB resets. Uses the descriptor-confirmed
HP-MARVELL-EWS channel. Pauses only an idle queue and restores it afterward.
"""
from __future__ import annotations
import argparse
import datetime
import http.client
import io
import json
import os
import signal
import time

from query_printer import QUEUE, URI, command
from device_protocol import parse_consumables_xml

MAX_RESPONSE = 65536
RESOURCE = '/DevMgmt/ConsumableConfigDyn.xml'
REQUEST = (f'GET {RESOURCE} HTTP/1.1\r\n'
           'Host: localhost:3910\r\n'
           'Content-Length: 0\r\n'
           'User-Agent: m1136-readonly-research/1.0\r\n'
           'Connection: close\r\n\r\n').encode('ascii')


class MemorySocket:
    def __init__(self, data: bytes):
        self.data = data

    def makefile(self, *args, **kwargs):
        return io.BytesIO(self.data)


def chunked_body_complete(body: bytes) -> bool:
    """Strictly require the final trailer terminator (HTTPResponse tolerates EOF)."""
    pos = 0
    while True:
        line_end = body.find(b'\r\n', pos)
        if line_end < 0:
            return False
        size_text = body[pos:line_end].split(b';', 1)[0]
        if not size_text or len(size_text) > 8 or any(c not in b'0123456789abcdefABCDEF' for c in size_text):
            raise ValueError('Invalid HTTP chunk size')
        size = int(size_text, 16)
        if size > MAX_RESPONSE:
            raise ValueError('HTTP chunk exceeds size limit')
        pos = line_end + 2
        if size == 0:
            while True:
                trailer_end = body.find(b'\r\n', pos)
                if trailer_end < 0:
                    return False
                if trailer_end == pos:
                    return True
                if b':' not in body[pos:trailer_end]:
                    raise ValueError('Invalid HTTP trailer')
                pos = trailer_end + 2
        if len(body) < pos + size + 2:
            return False
        if body[pos+size:pos+size+2] != b'\r\n':
            raise ValueError('Invalid HTTP chunk terminator')
        pos += size + 2


def parse_http_response(data: bytes) -> dict | None:
    """Parse bounded, explicitly framed HTTP. None means more bytes are needed."""
    if len(data) > MAX_RESPONSE:
        raise ValueError('USB HTTP response exceeds 64 KiB')
    header_end = data.find(b'\r\n\r\n')
    if header_end < 0:
        if len(data) > 16384:
            raise ValueError('HTTP headers too large')
        return None
    if header_end > 16384:
        raise ValueError('HTTP headers too large')
    response = http.client.HTTPResponse(MemorySocket(data))
    try:
        response.begin()
        lengths = response.headers.get_all('Content-Length', [])
        if len(lengths) > 1 and len(set(lengths)) != 1:
            raise ValueError('Conflicting Content-Length headers')
        if lengths and (not lengths[0].strip().isdigit() or int(lengths[0]) > MAX_RESPONSE):
            raise ValueError('Invalid or oversized Content-Length')
        if response.chunked:
            if lengths:
                raise ValueError('Ambiguous HTTP framing')
            if not chunked_body_complete(data[header_end+4:]):
                return None
            try:
                body = response.read(MAX_RESPONSE + 1)
            except http.client.IncompleteRead:
                return None
            if len(body) > MAX_RESPONSE:
                raise ValueError('HTTP body too large')
        elif response.length is not None:
            length = response.length
            if len(data) - header_end - 4 < length:
                return None
            body = response.read(length)
        else:
            raise ValueError('No explicit HTTP body framing; refusing to infer completion from a timeout')
        return {'status': response.status, 'reason': response.reason,
                'headers': list(response.getheaders()), 'body': body}
    finally:
        response.close()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--execute', action='store_true')
    args = ap.parse_args()
    if not args.execute:
        print(json.dumps({'mode': 'dry-run', 'channel': 'HP-MARVELL-EWS',
                          'request_repr': repr(REQUEST)}, indent=2))
        return 0
    if os.geteuid() != 0:
        raise SystemExit('Run via sudo on the Pi')
    import hpmudext as h
    if command('/usr/bin/lpstat', '-W', 'not-completed', '-o', QUEUE):
        raise SystemExit('Refusing: unfinished print jobs')
    before = command('/usr/bin/lpstat', '-p', QUEUE)
    if ' is idle.' not in before or 'enabled since' not in before:
        raise SystemExit('Refusing: queue is not idle and enabled')
    if URI not in command('/usr/bin/lpstat', '-v', QUEUE):
        raise SystemExit('Unexpected queue URI')

    report = {'started': datetime.datetime.now().astimezone().isoformat(),
              'resource': RESOURCE, 'query_only': True, 'before': before,
              'request_repr': repr(REQUEST), 'request_hex': REQUEST.hex(),
              'reads': [], 'errors': []}
    dd = channel = None
    paused = False
    received = bytearray()
    def stop(signum, frame):
        raise TimeoutError(f'Diagnostic interrupted by signal {signum}')
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGALRM):
        signal.signal(sig, stop)
    signal.alarm(35)
    try:
        paused = True
        command('/usr/sbin/cupsdisable', '-r', 'Brief read-only consumable query', QUEUE)
        if command('/usr/bin/lpstat', '-W', 'not-completed', '-o', QUEUE):
            raise RuntimeError('A print job arrived; aborting query')
        rc, opened = h.open_device(URI, h.HPMUD_RAW_MODE)
        if rc != h.HPMUD_R_OK:
            raise RuntimeError(f'open_device: {rc}')
        dd = opened
        rc, identity = h.get_device_id(dd)
        if isinstance(identity, bytes):
            identity = identity.decode('ascii', errors='replace')
        if rc != h.HPMUD_R_OK or 'MDL:HP LaserJet Professional M1136 MFP;' not in identity:
            raise RuntimeError('Device identity check failed')
        report['identity'] = identity
        rc, opened = h.open_channel(dd, h.HPMUD_S_MARVELL_EWS_CHANNEL)
        if rc != h.HPMUD_R_OK:
            raise RuntimeError(f'open_channel: {rc}')
        channel = opened
        rc, count = h.write_channel(dd, channel, REQUEST)
        report.update(write_rc=rc, bytes_written=count)
        if rc != h.HPMUD_R_OK or count != len(REQUEST):
            raise RuntimeError('Incomplete GET write; not retrying')
        deadline = time.monotonic() + 10
        response = None
        for _ in range(16):
            if time.monotonic() > deadline:
                break
            rc, data = h.read_channel(dd, channel, 4096, 2)
            report['reads'].append({'rc': rc, 'bytes': len(data)})
            received.extend(data)
            if rc not in (h.HPMUD_R_OK, h.HPMUD_R_IO_TIMEOUT):
                raise RuntimeError(f'HTTP read failed: {rc}')
            response = parse_http_response(bytes(received))
            if response is not None:
                break
            if rc == h.HPMUD_R_IO_TIMEOUT:
                break
        if response is None:
            raise RuntimeError('No complete framed HTTP reply within query budget')
        report.update(http_status=response['status'], http_reason=response['reason'],
                      http_headers=response['headers'], body_hex=response['body'].hex(),
                      body_text=response['body'].decode('utf-8', errors='replace'))
        if response['status'] == 200:
            report['consumables'] = parse_consumables_xml(response['body'])
        else:
            report['errors'].append(f"HTTP {response['status']}; no redirects or alternate URLs attempted")
    except Exception as exc:
        report['errors'].append(f'{type(exc).__name__}: {exc}')
    finally:
        signal.alarm(0)
        report['response_hex'] = bytes(received).hex()
        if channel is not None:
            try:
                report['close_channel_rc'] = h.close_channel(dd, channel)
            except Exception as exc:
                report['errors'].append(f'close_channel: {exc}')
        if dd is not None:
            try:
                report['close_device_rc'] = h.close_device(dd)
            except Exception as exc:
                report['errors'].append(f'close_device: {exc}')
        if paused:
            try:
                command('/usr/sbin/cupsenable', QUEUE)
                report['after'] = command('/usr/bin/lpstat', '-p', QUEUE)
            except Exception as exc:
                report['errors'].append(f'QUEUE RESTORE FAILED: {exc}')
        report['finished'] = datetime.datetime.now().astimezone().isoformat()
        print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    return 1 if report['errors'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
