"""Framing tests on in-memory synthetic HTTP response streams only."""
from io import BytesIO
import unittest

from driver_reimplementation import print_maintenance_http as http
from driver_reimplementation import print_maintenance_ipp as ipp
from tools.test_print_maintenance_ipp import fixture, global_jobs
from tools.test_print_maintenance_scanner import xml


def wire(body, media=b'text/xml', length=False):
    fields = [b'HTTP/1.1 200 OK', b'content-type: '+media, b'Connection: close']
    if length:
        fields.append(b'Content-Length: '+str(len(body)).encode())
    return b'\r\n'.join(fields)+b'\r\n\r\n'+body


def scan(data):
    return http.read_scanner_report(BytesIO(data).read)


class StatusFraming(unittest.TestCase):
    def test_fragmented_close_delimited_scan(self):
        stream = BytesIO(wire(xml(jobs=('Completed','Pending'))))
        result = http.read_scanner_report(lambda n:stream.read(min(7,n)))
        self.assertEqual(result['classification'],'reported-busy')
        self.assertEqual((result['terminal_jobs'],result['nonterminal_jobs']),(1,1))
        self.assertNotIn('private',str(result))

    def test_complete_ipp_set_with_framing(self):
        a,j,b = fixture();g = global_jobs()
        def framed(ex):
            data = wire(ex.response,b'application/ipp',True)
            return http.read_ipp_exchange(ex.request,BytesIO(data).read)
        result = ipp.reduce_queue_status(framed(a),tuple(map(framed,j)),framed(b),framed(g))
        self.assertEqual(result['classification'],'no-work-reported-in-visible-scope')
        self.assertFalse(result['submit_permitted'])

    def test_timeout_or_reset_after_complete_body_is_not_eof(self):
        for err in (TimeoutError,ConnectionResetError):
            stream = BytesIO(wire(xml(),length=True))
            def read(n):
                part = stream.read(n)
                if not part: raise err('private')
                return part
            result = http.read_scanner_report(read)
            self.assertEqual(result['classification'],'unknown');self.assertNotIn('private',str(result))

    def test_every_premature_eof_unknown(self):
        for length in (True,False):
            data = wire(xml(),length=length)
            for end in range(len(data)):
                self.assertEqual(scan(data[:end])['classification'],'unknown')

    def test_no_compression_redirect_or_ambiguous_framing(self):
        data = wire(xml(),length=True)
        for line in (b'Transfer-Encoding: chunked',b'Content-Encoding: gzip',b'Location: /elsewhere',
                     b'CONTENT-TYPE: text/xml',b' Content-Length: 10',b'content-length: 1',
                     b'Server : x',b'Server: x\x00',b'Server: x\nx'):
            bad = data.replace(b'\r\n\r\n',b'\r\n'+line+b'\r\n\r\n',1)
            self.assertEqual(scan(bad)['classification'],'unknown')
        for bad in (data.replace(b'200 OK',b'301 Moved'),data.replace(b'close',b'keep-alive'),data+b'X',data+data):
            self.assertEqual(scan(bad)['classification'],'unknown')

    def test_ipp_needs_length_and_exact_type(self):
        q = ipp.inventory_request()
        for data in (wire(b'ipp',b'application/ipp'),wire(b'ipp',length=True),
                     wire(b'ipp',b'application/ipp',True).replace(b'Length: 3',b'Length: 03')):
            self.assertIsNone(http.read_ipp_exchange(q,BytesIO(data).read))

    def test_length_delimited_ipp_does_not_require_close_header_echo(self):
        data = wire(b'ipp',b'application/ipp',True).replace(b'Connection: close',b'Accept-Encoding: gzip, deflate')
        q = ipp.inventory_request()
        self.assertEqual(http.read_ipp_exchange(q,BytesIO(data).read).response,b'ipp')
        for bad in (data[:-1],data+b'x',data.replace(b'Accept-Encoding:',b'Content-Encoding:'),
                    data.replace(b'Accept-Encoding:',b'Connection: keep-alive\r\nAccept-Encoding:')):
            self.assertIsNone(http.read_ipp_exchange(q,BytesIO(bad).read))
        self.assertEqual(scan(wire(xml()).replace(b'Connection: close\r\n',b''))['classification'],'unknown')

    def test_header_body_and_fragment_limits(self):
        data = wire(xml())
        for bad in (data.replace(b'Connection:',b'Server: '+b'x'*http.MAX_LINE+b'\r\nConnection:'),
                    b'A'*http.MAX_HEADER,data+b' '*(http.MAX_BODY+1)):
            self.assertEqual(scan(bad)['classification'],'unknown')
        # More nonempty reads than the profile permits, although XML is valid.
        stream = BytesIO(data)
        self.assertGreater(len(data),http.MAX_READS)
        self.assertEqual(http.read_scanner_report(lambda n:stream.read(1))['classification'],'unknown')

    def test_reader_contract_failure_not_empty(self):
        for read in (lambda n:None,lambda n:b'x'*(n+1),lambda n:bytearray()):
            self.assertEqual(http.read_scanner_report(read)['classification'],'unknown')

if __name__=='__main__':unittest.main()
