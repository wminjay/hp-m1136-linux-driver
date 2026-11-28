import unittest
from pathlib import Path
from driver_reimplementation.management_protocol import PJL_REQUESTS,PJL_NAMES,CONSUMABLES_REQUEST,pjl_reply,http_reply,consumables_reply

ROOT=Path(__file__).resolve().parent


class Protocol(unittest.TestCase):
    def test_five_fixed_read_requests_match_previously_audited_packets(self):
        from query_printer import query_packet
        from query_consumables import REQUEST
        self.assertEqual(PJL_REQUESTS,{name:query_packet(name) for name in PJL_NAMES})
        self.assertEqual(CONSUMABLES_REQUEST,REQUEST)

    def test_actual_http_xml_fixture_and_truncations(self):
        raw=(ROOT/'analysis/focused/fixtures/captured-consumables-http.bin').read_bytes()
        reply=consumables_reply(raw);self.assertEqual(reply['consumables'][0]['percentage_remaining'],60)
        self.assertNotIn('serial_number',reply['consumables'][0])
        for size in (0,100,1000,len(raw)-4,len(raw)-1):self.assertIsNone(http_reply(raw[:size]))
        with self.assertRaises(ValueError):http_reply(raw+b'X')

    def test_pjl_complete_matching_and_conflicting_reply_rules(self):
        raw=b'@PJL INQUIRE POWERSAVETIME\r\n15\r\n\x0c'
        self.assertIsNone(pjl_reply('POWERSAVETIME',raw[:-1]))
        self.assertEqual(pjl_reply('POWERSAVETIME',raw),dict(value=15))
        self.assertIsNone(pjl_reply('INACTIVEOFFTIME',raw))
        with self.assertRaises(ValueError):pjl_reply('POWERSAVETIME',raw+raw.replace(b'15',b'30'))
        with self.assertRaises(ValueError):pjl_reply('POWERSAVETIME',raw+b'other')

    def test_status_push_is_not_the_requested_status(self):
        push=b'@PJL USTATUS DEVICE\r\nCODE=10001\r\nONLINE=TRUE\r\n\x0c'
        self.assertIsNone(pjl_reply('STATUS',push))
        reply=b'@PJL INFO STATUS\r\nCODE=10407\r\nONLINE=TRUE\r\n\x0c'
        self.assertEqual(pjl_reply('STATUS',push+reply)['status_code'],10407)
        actual=(ROOT/'analysis/reimplementation/management-usb/execution/20261126-102913-c8bb9b/artifacts/POWERSAVETIME.response').read_bytes()
        self.assertIsNone(pjl_reply('POWERSAVETIME',actual))
        power=b'@PJL INQUIRE POWERSAVETIME\r\n15\r\n\x0c'
        self.assertIsNone(pjl_reply('POWERSAVETIME',actual+power[:12]))
        self.assertEqual(pjl_reply('POWERSAVETIME',actual+power),dict(value=15))
        localized=actual.replace(b'USTATUS DEVICE',b'INFO STATUS')
        self.assertEqual(pjl_reply('STATUS',localized)['display'],'"文档"')
        with self.assertRaises(UnicodeDecodeError):pjl_reply('STATUS',localized.replace('文档'.encode(),b'\xff'))

    def test_http_content_length_and_strict_framing(self):
        self.assertEqual(http_reply(b'HTTP/1.1 200 OK\r\nContent-Length: 4\r\n\r\ntest')['body'],b'test')
        for header in (b'Content-Length: 4\r\nContent-Length: 4\r\n',b'Transfer-Encoding: chunked\r\nContent-Length: 4\r\n',
                       b'Transfer-Encoding: gzip\r\n',b'Content-Encoding: gzip\r\nContent-Length: 4\r\n',b''):
            with self.assertRaises(ValueError):http_reply(b'HTTP/1.1 200 OK\r\n'+header+b'\r\ntest')

    def test_non200_does_not_follow_resource_or_redirect(self):
        with self.assertRaises(ValueError):consumables_reply(b'HTTP/1.1 302 Found\r\nLocation: /other\r\nContent-Length: 0\r\n\r\n')

    def test_chunked_no_timeout_completion_or_bad_terminator(self):
        raw=b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n4\r\ntest\r\n0\r\n\r\n'
        self.assertEqual(http_reply(raw)['body'],b'test')
        self.assertIsNone(http_reply(raw[:-2]))
        with self.assertRaises(ValueError):http_reply(raw.replace(b'test\r\n',b'testxx'))


if __name__=='__main__':unittest.main()
