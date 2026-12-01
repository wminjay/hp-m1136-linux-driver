# SPDX-License-Identifier: GPL-2.0-or-later
"""Read the active job's document count from the private CUPS Unix socket."""
from dataclasses import dataclass
import os
from pathlib import Path
import re
import socket
import stat
import struct
import time
from urllib.parse import urlsplit

from . import print_maintenance_http as http, print_maintenance_ipp as ipp, print_zjs as zjs


@dataclass(frozen=True)
class JobTicket:
    document_count: int
    copies: int
    handling: str


_JOB_FIELDS = {b'job-id': ipp.INT, b'job-printer-uri': ipp.URI, b'job-state': ipp.ENUM,
               b'number-of-documents': ipp.INT, b'copies': ipp.INT,
               b'multiple-document-handling': ipp.KEYWORD}
_HANDLING_DEFAULT = b'multiple-document-handling-default'


def _query(resource, operation, selector, fields, request_id):
    attributes = b''.join(ipp._attr(ipp.KEYWORD, b'requested-attributes' if index == 0 else b'', name)
                          for index, name in enumerate(fields))
    body = (ipp._prefix(operation, request_id) + ipp._attr(ipp.URI, b'printer-uri', ipp.HOST + resource.encode('ascii'))
            + selector + attributes + bytes((ipp.END,)))
    return ipp.Query(resource, body)


def _exchange(path, query):
    parent = path.parent.lstat()
    endpoint = path.lstat()
    # CUPS can assign its socket to the service user. Authenticate the
    # listening process and require its path to be in the protected directory.
    if (not stat.S_ISDIR(parent.st_mode) or parent.st_uid or parent.st_mode & 0o022 or
            not stat.S_ISSOCK(endpoint.st_mode)):
        raise ValueError('Unexpected private CUPS socket')

    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as stream:
        deadline = time.monotonic() + 5
        stream.settimeout(5)
        stream.connect(os.fspath(path))
        pid, uid, _ = struct.unpack('3i', stream.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        if uid != 0 or pid <= 1 or not os.path.samestat(endpoint, path.lstat()):
            raise ValueError('Unexpected private CUPS peer')
        header = (f'POST {query.resource} HTTP/1.1\r\nHost: localhost:631\r\nContent-Type: application/ipp\r\n'
                  f'Connection: close\r\nContent-Length: {len(query.body)}\r\n\r\n').encode('ascii')
        stream.sendall(header + query.body)

        def receive(size):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError('CUPS job attributes timed out')
            stream.settimeout(remaining)
            return stream.recv(size)

        response = http.read_ipp_exchange(query, receive)
    if response is None or not os.path.samestat(endpoint, path.lstat()):
        raise ValueError('Incomplete private CUPS job attributes')
    return response


def read_job_ticket(path: Path, queue: str, job_id: str, copies: str) -> JobTicket:
    if (not re.fullmatch(r'[A-Za-z0-9_-]{1,127}', queue) or not re.fullmatch(r'[0-9]{1,10}', job_id)
            or not 0 < int(job_id) <= 0x7fffffff or not re.fullmatch(r'[1-9][0-9]{0,2}', copies)):
        raise ValueError('Unexpected CUPS job identity or copies')
    requested_copies = int(copies)
    resource = f'/printers/{queue}'
    query = _query(resource, 0x0009, ipp._attr(ipp.INT, b'job-id', struct.pack('>I', int(job_id))), _JOB_FIELDS, 1)
    groups = ipp._groups(_exchange(path, query), query, ipp.JOB, 1, shape=_JOB_FIELDS,
                         optional=(b'copies', b'multiple-document-handling'))
    if len(groups) != 1:
        raise ValueError('Expected one active CUPS job')
    fields = groups[0]
    target = urlsplit(fields[b'job-printer-uri'])
    if (target.scheme not in (b'ipp', b'ipps') or target.path != resource.encode('ascii') or
            ipp._number(fields[b'job-id']) != int(job_id) or ipp._number(fields[b'job-state']) != 5 or
            (b'copies' in fields and ipp._number(fields[b'copies']) != requested_copies)):
        raise ValueError('CUPS job identity, state or copies changed')
    count = ipp._number(fields[b'number-of-documents'])
    if not 1 <= count <= zjs.MAX_CHUNKS:
        raise ValueError('CUPS document count outside supported stream budget')

    handling = fields.get(b'multiple-document-handling')
    if handling is None and count > 1 and requested_copies > 1:
        query = _query(resource, 0x000b, b'', (_HANDLING_DEFAULT,), 2)
        groups = ipp._groups(_exchange(path, query), query, ipp.PRINTER, 1,
                             shape={_HANDLING_DEFAULT: ipp.KEYWORD})
        if len(groups) != 1:
            raise ValueError('Expected one CUPS document-handling default')
        handling = groups[0][_HANDLING_DEFAULT]
    if handling is None:
        handling = b'separate-documents-uncollated-copies'
    return JobTicket(count, requested_copies, handling.decode('ascii'))
