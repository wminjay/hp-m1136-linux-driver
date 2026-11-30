import unittest
from pathlib import Path
from driver_reimplementation.management_protocol import PJL_REQUESTS,PJL_NAMES,CONSUMABLES_REQUEST,pjl_reply,http_reply,consumables_reply
from driver_reimplementation.management_protocol import printer_status_reply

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

    def test_printer_status_matches_only_info_and_preserves_push_order(self):
        device = b'@PJL USTATUS DEVICE\r\nCODE=42000\r\nONLINE=FALSE\r\n\x0c'
        timed = b'@PJL USTATUS TIMED\r\nCODE=10001\r\nONLINE=TRUE\r\n\x0c'
        reply = b'@PJL INFO STATUS\r\nCODE=10407\r\nONLINE=TRUE\r\nDISPLAY="Ready"\r\n\x0c'
        self.assertIsNone(printer_status_reply(device + timed))
        self.assertIsNone(printer_status_reply(device + reply + timed[:-1]))
        parsed = printer_status_reply(device + reply + timed + reply)
        self.assertEqual(parsed, dict(
            status_code=10407, online=True, display='"Ready"', reply_match='header-only', matching_replies=2,
            original_monitor_status=dict(mapped=False, severity=0, mask=0),
            notifications=[dict(source='device', status_code=42000, online=False),
                           dict(source='timed', status_code=10001, online=True)]))
        with self.assertRaisesRegex(ValueError, 'Conflicting matching PJL replies'):
            printer_status_reply(reply + device + reply.replace(b'10407', b'10001'))

    def test_original_monitor_status_overrides_ranges_and_distinguishes_unknown(self):
        for code, mapped, severity, mask in (
            (10001, True, 3, 0), (10023, True, 3, 1024), (10407, False, 0, 0),
            (10999, False, 0, 0), (11000, True, 3, 16), (11999, True, 3, 16),
            (12000, False, 0, 0), (20000, False, 0, 0), (30000, True, 2, 64),
            (30016, True, 2, 2097152), (30999, True, 2, 64), (31000, False, 0, 0),
            (40010, True, 2, 262144), (41000, True, 2, 16), (41999, True, 2, 16),
            (42000, True, 2, 8), (42999, True, 2, 8), (43000, False, 0, 0),
            (50000, True, 2, 2), (50999, True, 2, 2), (51000, False, 0, 0),
        ):
            with self.subTest(code=code):
                data = b'@PJL INFO STATUS\r\nCODE=%d\r\nONLINE=unexpected\r\n\x0c' % code
                parsed = printer_status_reply(data)
                self.assertIsNone(parsed['online'])
                self.assertEqual(parsed['original_monitor_status'], dict(mapped=mapped, severity=severity, mask=mask))

    def test_printer_status_summary_fits_the_management_receipt(self):
        reply = b'@PJL INFO STATUS\r\nCODE=10407\r\nDISPLAY="' + b'\x00' * 5000 + b'"\r\n\x0c'
        with self.assertRaisesRegex(ValueError, 'Printer status summary exceeds'):
            printer_status_reply(reply)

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
