# SPDX-License-Identifier: GPL-2.0-or-later
"""Send exact gzip fixture bytes over loopback without libcups file decoding."""
from http.client import HTTPConnection
import struct
from urllib.parse import urlsplit


HEADER = struct.Struct('!BBHI')
TAG = {'charset': 0x47, 'language': 0x48, 'uri': 0x45, 'name': 0x42,
       'mimetype': 0x49, 'keyword': 0x44, 'integer': 0x21, 'boolean': 0x22}


def attribute(kind, name, value):
    name = name.encode('ascii')
    if kind == 'integer':
        data = struct.pack('!I', int(value))
    elif kind == 'boolean':
        data = bytes([value])
    else:
        data = value.encode('ascii')
    return bytes([TAG[kind]]) + struct.pack('!H', len(name)) + name + struct.pack('!H', len(data)) + data


def response_job(payload):
    _, _, status, request_id = HEADER.unpack_from(payload)
    assert status <= 0xff and request_id == 1, (status, payload)
    offset = HEADER.size
    job = None
    while offset < len(payload):
        tag = payload[offset]
        offset += 1
        if tag == 0x03:
            return job
        if tag < 0x10:
            continue
        name_length, = struct.unpack_from('!H', payload, offset)
        offset += 2
        name = payload[offset:offset + name_length]
        offset += name_length
        value_length, = struct.unpack_from('!H', payload, offset)
        offset += 2
        value = payload[offset:offset + value_length]
        offset += value_length
        if tag == TAG['integer'] and name == b'job-id':
            assert job is None
            job, = struct.unpack('!I', value)
    raise ValueError('Incomplete IPP response')


def send_gzip(uri, document, *, name=None, job=None, last=True, mime='application/pdf'):
    """Submit precompressed bytes as Print-Job or append them to a Create-Job."""
    target = urlsplit(uri)
    assert target.scheme == 'ipp' and target.hostname == '127.0.0.1'
    assert (name is None) != (job is None)
    operation = 0x0002 if job is None else 0x0006
    packet = bytearray(HEADER.pack(2, 0, operation, 1) + b'\x01')
    for fields in (
        ('charset', 'attributes-charset', 'utf-8'),
        ('language', 'attributes-natural-language', 'en'),
        ('uri', 'printer-uri', uri),
        ('name', 'requesting-user-name', 'root'),
        ('mimetype', 'document-format', mime),
        ('keyword', 'compression', 'gzip'),
    ):
        packet.extend(attribute(*fields))
    if job is None:
        packet.extend(attribute('name', 'job-name', name) + b'\x02')
        packet.extend(attribute('keyword', 'media', 'iso_a4_210x297mm'))
    else:
        packet.extend(attribute('integer', 'job-id', job))
        packet.extend(attribute('boolean', 'last-document', last))
    packet.extend(b'\x03')
    packet.extend(document)
    connection = HTTPConnection(target.hostname, target.port, timeout=15)
    try:
        connection.request('POST', target.path, body=packet, headers={'Content-Type': 'application/ipp'})
        response = connection.getresponse()
        payload = response.read()
        assert response.status == 200, (response.status, payload)
        assigned = response_job(payload)
    finally:
        connection.close()
    if job is None:
        assert assigned is not None and 0 < assigned <= 0x7fffffff, payload
        return str(assigned)
    assert assigned is None or assigned == int(job), payload
    return str(job)
