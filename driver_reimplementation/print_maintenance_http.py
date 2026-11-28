# SPDX-License-Identifier: GPL-2.0-or-later
"""Narrow one-response HTTP/1.1 framing for maintenance status DATA.

No connector or sender. `read(n)` must be a bounded blocking binary read of the
same stream, with b'' only on orderly EOF (never an idle timeout or short read).
The caller owns stream closure and any time policy. Do not log headers/bodies,
serialize IPP Exchange, retry, or use which profile parses as peer identity.
"""
import re

from .print_maintenance_ipp import Exchange, MAX_BODY
from .print_maintenance_scanner import reduce_scanner_status

MAX_HEADER = 8192
MAX_LINE = 2048
MAX_FIELDS = 32
MAX_READS = 256
CHUNK = 2048
# Other extensions, redirects, authentication, upgrades and compression are
# outside these fixed profiles. Allowed descriptive fields are never returned.
FIELDS = {b'content-type', b'content-length', b'connection', b'date', b'server',
          b'content-language', b'cache-control', b'last-modified', b'x-frame-options',
          b'content-security-policy'}


class _Incomplete(ValueError):
    pass


def _need(ok):
    if not ok:
        raise _Incomplete('incomplete or unsupported status response')


def _headers(raw, media):
    lines = raw.split(b'\r\n')
    _need(1 < len(lines) <= MAX_FIELDS+1 and lines[0] == b'HTTP/1.1 200 OK')
    values = {}
    for line in lines[1:]:
        _need(len(line) <= MAX_LINE)
        name, sep, value = line.partition(b':')
        name = name.lower()
        # Accept-Encoding advertises encodings the server accepts in a request;
        # it is NOT Content-Encoding or Transfer-Encoding of this response.
        permitted = name in FIELDS or (media == b'application/ipp' and name == b'accept-encoding')
        _need(sep and permitted and name not in values and
              re.fullmatch(rb'[\x20-\x7e]+', value))
        values[name] = value.strip(b' ')
    _need(values.get(b'content-type', b'').lower() == media)
    connection = values.get(b'connection', b'').lower()
    # For length-delimited IPP the caller requested close and the receiver must
    # actually read orderly EOF. A server need not echo the request header.
    _need(connection == b'close' or (media == b'application/ipp' and b'connection' not in values))
    size = values.get(b'content-length')
    if size is None:
        # AirSane Response::send removes Length and emits Connection: close.
        _need(media == b'text/xml')
        return None
    _need(re.fullmatch(rb'[1-9][0-9]{0,4}', size) and int(size) <= MAX_BODY)
    return int(size)


def _receive(read, media):
    calls = 0

    def pull(n):
        nonlocal calls
        _need(calls < MAX_READS)
        calls += 1
        part = read(n)
        _need(type(part) is bytes and len(part) <= n)
        return part

    header = bytearray()
    while True:
        part = pull(min(CHUNK, MAX_HEADER+1-len(header)))
        _need(part)
        header.extend(part)
        end = header.find(b'\r\n\r\n')
        if end >= 0:
            _need(end+4 <= MAX_HEADER)
            size = _headers(bytes(header[:end]), media)
            body = header[end+4:]
            break
        _need(len(header) < MAX_HEADER)
    limit = MAX_BODY if size is None else size
    while True:
        _need(len(body) <= limit)
        # A full body still requires EOF; one extra byte is not another reply.
        part = pull(min(CHUNK, limit+1-len(body)))
        if not part:
            _need(body and (size is None or len(body) == size))
            return bytes(body)
        body.extend(part)


def read_ipp_exchange(query, read):
    """Ephemeral Exchange or None. `query` must be bound independently to the stream."""
    try:
        return Exchange(query, 200, 'application/ipp', _receive(read, b'application/ipp'))
    except (ValueError, OSError):
        return None


def read_scanner_report(read):
    """Framing failure and invalid XML both return unknown; only aggregates leave."""
    try:
        body = _receive(read, b'text/xml')
    except (ValueError, OSError):
        body = b''
    return reduce_scanner_status(body)
