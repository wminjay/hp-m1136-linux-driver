import unittest
from pathlib import Path
from query_consumables import REQUEST, parse_http_response


class USBHTTPTests(unittest.TestCase):
    def test_actual_m1136_chunked_reply(self):
        from device_protocol import parse_consumables_xml
        fixture = Path(__file__).resolve().parent / 'analysis/focused/fixtures/captured-consumables-http.bin'
        raw = fixture.read_bytes()
        r = parse_http_response(raw)
        self.assertEqual(r['status'], 200)
        consumables = parse_consumables_xml(r['body'])
        self.assertEqual(len(consumables), 1)
        self.assertEqual(consumables[0]['label'], 'K')
        self.assertEqual(consumables[0]['state'], 'ok')
        self.assertEqual(consumables[0]['brand'], 'clone')
        self.assertEqual(consumables[0]['product_number'], 'CC388A')
        self.assertEqual(consumables[0]['percentage_remaining'], 60)

    def test_actual_reply_truncations_are_incomplete(self):
        fixture = Path(__file__).resolve().parent / 'analysis/focused/fixtures/captured-consumables-http.bin'
        raw = fixture.read_bytes()
        for length in (0, 100, 1000, 2000, len(raw)-1, len(raw)-2, len(raw)-4):
            self.assertIsNone(parse_http_response(raw[:length]))

    def test_fixed_read_only_request(self):
        self.assertTrue(REQUEST.startswith(b'GET /DevMgmt/ConsumableConfigDyn.xml HTTP/1.1\r\n'))
        self.assertTrue(REQUEST.endswith(b'\r\n\r\n'))
        self.assertIn(b'Content-Length: 0\r\n', REQUEST)
        self.assertNotIn(b'POST ', REQUEST)
        self.assertNotIn(b'PUT ', REQUEST)

    def test_content_length(self):
        r = parse_http_response(b'HTTP/1.1 200 OK\r\nContent-Length: 4\r\n\r\ntest')
        self.assertEqual((r['status'], r['body']), (200, b'test'))

    def test_partial_headers_and_body(self):
        for raw in (b'HTTP/1.1 200 OK\r\n', b'HTTP/1.1 200 OK\r\nContent-Length: 4\r\n\r\ntes'):
            self.assertIsNone(parse_http_response(raw))

    def test_chunked(self):
        raw = b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n4\r\ntest\r\n0\r\n\r\n'
        self.assertEqual(parse_http_response(raw)['body'], b'test')
        self.assertIsNone(parse_http_response(raw[:-4]))

    def test_unsupported_resource_is_not_followed(self):
        r = parse_http_response(b'HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n')
        self.assertEqual(r['status'], 404)
        self.assertEqual(r['body'], b'')

    def test_reject_no_explicit_framing(self):
        with self.assertRaises(ValueError):
            parse_http_response(b'HTTP/1.0 200 OK\r\n\r\ntest')

    def test_reject_ambiguous_framing(self):
        for headers in (b'Content-Length: 2\r\nContent-Length: 3\r\n',
                        b'Content-Length: 4\r\nTransfer-Encoding: chunked\r\n'):
            with self.assertRaises(ValueError):
                parse_http_response(b'HTTP/1.1 200 OK\r\n'+headers+b'\r\n')

    def test_size_limits(self):
        for data in (b'x'*65537, b'HTTP/1.1 200 OK\r\nContent-Length: 999999\r\n\r\n'):
            with self.assertRaises(ValueError):
                parse_http_response(data)


if __name__ == '__main__':
    unittest.main()
