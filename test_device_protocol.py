import struct
import unittest
from device_protocol import (parse_pjl_messages, parse_consumables_xml,
                             parse_scan_header, SCAN_MAGIC, MAX_SCAN_PAYLOAD)


def consumable(percentage=None, prefix='d'):
    pct = '' if percentage is None else f'<{prefix}:ConsumablePercentageLevelRemaining>{percentage}</{prefix}:ConsumablePercentageLevelRemaining>'
    # Synthetic fixture, NOT a response captured from the user's printer.
    return (f'<c:ConsumableConfigDyn xmlns:c="urn:synthetic:consumable" xmlns:{prefix}="urn:synthetic:dictionary">'
            f'<c:ConsumableInfo><{prefix}:ConsumableLabelCode>black</{prefix}:ConsumableLabelCode>'
            f'<{prefix}:ConsumableLifeState><{prefix}:ConsumableState>ok</{prefix}:ConsumableState>'
            f'<{prefix}:Brand>sample</{prefix}:Brand></{prefix}:ConsumableLifeState>'
            f'{pct}</c:ConsumableInfo></c:ConsumableConfigDyn>').encode()


class PJLTests(unittest.TestCase):
    def test_both_pagecount_formats(self):
        for body in (b'1234', b'PAGECOUNT = 1234'):
            self.assertEqual(parse_pjl_messages(b'@PJL INFO PAGECOUNT\r\n'+body+b'\r\n\x0c'),
                             [{'kind': 'pagecount', 'value': 1234}])

    def test_status(self):
        r = parse_pjl_messages(b'@PJL INFO STATUS\r\nCODE=10001\r\nONLINE=TRUE\r\nDISPLAY="READY"\r\n\x0c')[0]
        self.assertEqual(r['code'], 10001)
        self.assertIs(r['online'], True)
        self.assertEqual(r['display'], '"READY"')

    def test_unknown_online_is_not_false(self):
        r = parse_pjl_messages(b'@PJL USTATUS DEVICE\nCODE=41000\n\x0c')[0]
        self.assertIsNone(r['online'])

    def test_actual_power_replies(self):
        r = parse_pjl_messages(b'@PJL INQUIRE POWERSAVETIME\r\n15\r\n\x0c@PJL INQUIRE INACTIVEOFFTIME\r\n0\r\n\x0c')
        self.assertEqual([e['value'] for e in r], [15, 0])

    def test_actual_m1136_status_and_pagecount(self):
        # Captured 2026-11-03 through the Pi, not a synthetic response.
        raw = (b'@PJL INFO STATUS\r\nCODE=10407\r\nDISPLAY="> 1 (1-99)     *"\r\nONLINE=TRUE\r\n\x0c'
               b'@PJL INFO PAGECOUNT\r\n5739\r\n\x0c')
        status, count = parse_pjl_messages(raw)
        self.assertEqual(status['code'], 10407)
        self.assertIs(status['online'], True)
        self.assertEqual(status['display'], '\"> 1 (1-99)     *\"')
        self.assertEqual(count, {'kind': 'pagecount', 'value': 5739})

    def test_query_echo_is_not_result(self):
        self.assertEqual(parse_pjl_messages(b'@PJL INFO PAGECOUNT\n\x0c'), [])
        self.assertEqual(parse_pjl_messages(b'@PJL INQUIRE POWERSAVETIME\n\x0c'), [])

    def test_set_echo_is_ignored(self):
        self.assertEqual(parse_pjl_messages(b'@PJL SET POWERSAVETIME=15\n\x0c'), [])

    def test_truncated_reply(self):
        with self.assertRaises(ValueError):
            parse_pjl_messages(b'@PJL INFO PAGECOUNT\n12')

    def test_conflicting_status_fields(self):
        with self.assertRaises(ValueError):
            parse_pjl_messages(b'@PJL INFO STATUS\nCODE=10001\nCODE=41000\n\x0c')

    def test_uel_and_multiple_frames(self):
        d = b'\x1b%-12345X@PJL INFO PAGECOUNT\n123\n\x0c@PJL INQUIRE SERVICEID\n012345\n\x0c\x1b%-12345X'
        self.assertEqual(parse_pjl_messages(d)[1]['value'], '012345')

    def test_size_limit(self):
        with self.assertRaises(ValueError):
            parse_pjl_messages(b'x'*(1024*1024+1))


class ConsumableTests(unittest.TestCase):
    def test_percentage(self):
        r = parse_consumables_xml(consumable('75'))[0]
        self.assertEqual((r['label'], r['state'], r['percentage_remaining']), ('black', 'ok', 75))
        self.assertIsNone(r['serial_number'])

    def test_missing_and_unknown_are_not_empty(self):
        for value in (None, '-1', '101', 'unknown', ''):
            r = parse_consumables_xml(consumable(value))[0]
            self.assertIsNone(r['percentage_remaining'])
            self.assertEqual(r['percentage_raw'], value if value != '' else None)

    def test_real_zero(self):
        self.assertEqual(parse_consumables_xml(consumable('0'))[0]['percentage_remaining'], 0)

    def test_namespace_prefix_is_not_fixed(self):
        self.assertEqual(parse_consumables_xml(consumable('50', 'different'))[0]['percentage_remaining'], 50)

    def test_invalid_document(self):
        for blob in (b'<Other/>', b'<ConsumableConfigDyn>', b'<!DOCTYPE a [<!ENTITY x "y">]><ConsumableConfigDyn/>'):
            with self.assertRaises(ValueError):
                parse_consumables_xml(blob)


class ScannerTests(unittest.TestCase):
    def test_big_endian_header(self):
        d = struct.pack('>8I', SCAN_MAGIC, 5, 0, 0, 0, 24, 0, 0)
        r = parse_scan_header(d)
        self.assertEqual(d[:4], b'ASP\x01')
        self.assertEqual((r['operation_name'], r['payload_length'], r['status']), ('image-data', 24, 0))

    def test_reject_wrong_byte_order(self):
        with self.assertRaises(ValueError):
            parse_scan_header(struct.pack('<8I', SCAN_MAGIC, 5, 0, 0, 0, 24, 0, 0))

    def test_unknown_operation_and_fields_preserved(self):
        r = parse_scan_header(struct.pack('>8I', SCAN_MAGIC, 999, 10, 20, 3, 0, 30, 40))
        self.assertEqual(r['operation_name'], 'unknown')
        self.assertEqual(r['unknown_words']['offset_0c'], 20)
        self.assertEqual(r['status'], 3)

    def test_reject_wrong_size(self):
        for n in (0, 31, 33):
            with self.assertRaises(ValueError):
                parse_scan_header(bytes(n))

    def test_length_limit(self):
        with self.assertRaises(ValueError):
            parse_scan_header(struct.pack('>8I', SCAN_MAGIC, 5, 0, 0, 0, MAX_SCAN_PAYLOAD+1, 0, 0))


class QueryPlanTests(unittest.TestCase):
    def test_status_query_allowlist(self):
        from query_printer import query_packet
        self.assertEqual(query_packet('STATUS'), b'\x1b%-12345X@PJL INFO STATUS\r\n\x1b%-12345X')
        self.assertEqual(query_packet('PAGECOUNT'), b'\x1b%-12345X@PJL INFO PAGECOUNT\r\n\x1b%-12345X')
        for query in ('RESET', 'SUPPLIES', 'STATUS\r\n@PJL SET LANG=ENGLISH'):
            with self.assertRaises(ValueError):
                query_packet(query)

    def test_match_only_requested_reply(self):
        from query_printer import match_reply
        page = b'@PJL INFO PAGECOUNT\r\n123\r\n\x0c'
        self.assertEqual(match_reply('PAGECOUNT', page), {'value': 123})
        self.assertIsNone(match_reply('STATUS', page))
        self.assertIsNone(match_reply('POWERSAVETIME', page))

    def test_match_needs_complete_frame(self):
        from query_printer import match_reply
        self.assertIsNone(match_reply('PAGECOUNT', b'@PJL INFO PAGECOUNT\n12'))
        self.assertIsNone(match_reply('PAGECOUNT', b'@PJL INFO PAGECOUNT\n\x0c'))
        self.assertEqual(match_reply('PAGECOUNT', b'@PJL INFO PAGECOUNT\n12\n\x0c@PJL INFO STAT'), {'value': 12})

    def test_status_query_does_not_match_unsolicited_status(self):
        from query_printer import match_reply
        self.assertIsNone(match_reply('STATUS', b'@PJL USTATUS DEVICE\nCODE=10001\n\x0c'))
        reply = match_reply('STATUS', b'@PJL INFO STATUS\nCODE=10001\nONLINE=TRUE\n\x0c')
        self.assertEqual(reply['status_code'], 10001)
        self.assertIs(reply['online'], True)


if __name__ == '__main__':
    unittest.main()
