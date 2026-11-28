import unittest
from m1136_power_protocol import query_body, settings_body, parse_query_reply


class ProtocolTests(unittest.TestCase):
    def test_query_has_no_set(self):
        self.assertEqual(query_body(), b'@PJL INQUIRE POWERSAVETIME\n@PJL INQUIRE INACTIVEOFFTIME\n')
        self.assertNotIn(b'SET ', query_body())

    def test_never_mapping(self):
        self.assertEqual(settings_body(15, 0), b'@PJL SET POWERSAVETIME=15\n@PJL SET INACTIVEOFFTIME=0\n')

    def test_four_hours_mapping(self):
        self.assertIn(b'INACTIVEOFFTIME=240\n', settings_body(15, 240))

    def test_invalid_values(self):
        for value in [-1, 0, 2, 1440, True, '15\n@PJL RESET']:
            with self.assertRaises(ValueError):
                settings_body(value, 0)
        for value in [-1, 15, 2147483647, False, '0\n@PJL RESET']:
            with self.assertRaises(ValueError):
                settings_body(15, value)

    def test_synthetic_crlf_response(self):
        reply = b'\x1b%-12345X@PJL INQUIRE POWERSAVETIME\r\n15\r\n\x0c@PJL INQUIRE INACTIVEOFFTIME\r\n0\r\n\x0c'
        self.assertEqual(parse_query_reply(reply), {'POWERSAVETIME': 15, 'INACTIVEOFFTIME': 0})

    def test_synthetic_one_line_response(self):
        self.assertEqual(parse_query_reply(b'@PJL INQUIRE INACTIVEOFFTIME 240\n'), {'INACTIVEOFFTIME': 240})

    def test_echo_not_confirmation(self):
        self.assertEqual(parse_query_reply(query_body()), {})
        self.assertEqual(parse_query_reply(settings_body(15, 0)), {})

    def test_actual_m1136_20140317_replies(self):
        # Exact bytes observed in the 2026-11-02 query-only hardware test.
        sleep = bytes.fromhex('40504a4c20494e515549524520504f5745525341564554494d450d0a31350d0a0c')
        off = bytes.fromhex('40504a4c20494e515549524520494e4143544956454f464654494d450d0a300d0a0c')
        self.assertEqual(parse_query_reply(sleep + off), {'POWERSAVETIME': 15, 'INACTIVEOFFTIME': 0})

    def test_query_transport_is_strictly_allowlisted(self):
        from query_printer import query_packet
        self.assertEqual(query_packet('POWERSAVETIME'), b'\x1b%-12345X@PJL INQUIRE POWERSAVETIME\r\n\x1b%-12345X')
        with self.assertRaises(ValueError):
            query_packet('POWERSAVETIME\r\n@PJL SET INACTIVEOFFTIME=240')

    def test_conflicting_response(self):
        with self.assertRaises(ValueError):
            parse_query_reply(b'@PJL INQUIRE INACTIVEOFFTIME 0\n@PJL INQUIRE INACTIVEOFFTIME 240\n')


if __name__ == '__main__':
    unittest.main()
