import socket
import struct
import threading
import unittest

from m1136_usb_fixture import (
    CAPABILITIES, CONTROL, EWS_GET, EWS_RESPONSE, Fixture, LONG_HEADER, SHORT_HEADER,
    SCAN_GET_SETTINGS, SCAN_PAGE_PREFIX, SCAN_PAGE_SETTINGS, SCAN_PAGE_SUFFIX,
    SCAN_ROW_REMAINDER, SCAN_SETTINGS_REPLY, SCAN_WIA_GRAY_SETTINGS, SCAN_WIA_SETTINGS, scan_frame,
)


class FixtureWireTest(unittest.TestCase):
    def test_wia_gray_rows_are_padded_and_followed_by_release(self):
        fixture = Fixture(None, scan_page=True)
        self.assertTrue(fixture.scan_write(scan_frame(0)))
        self.assertEqual(fixture.scan_read(128), scan_frame(0))
        self.assertTrue(fixture.scan_write(scan_frame(7, outgoing_length=100)))
        self.assertTrue(fixture.scan_write(SCAN_WIA_GRAY_SETTINGS))
        self.assertEqual(fixture.scan_read(128), scan_frame(7))
        self.assertTrue(fixture.scan_write(scan_frame(2)))
        self.assertEqual(fixture.scan_read(128), scan_frame(2))
        header = struct.pack('>6I', 6, 0, 0, 1, 3, 4)
        expected = (scan_frame(9, SCAN_WIA_GRAY_SETTINGS) + scan_frame(10) + scan_frame(11) +
                    scan_frame(5, header + bytes((0, 127, 128, 255))) +
                    scan_frame(5, header + bytes((255, 200, 15, 255))) +
                    scan_frame(14) + scan_frame(13) + scan_frame(12))
        data = b''.join(fixture.scan_read(512) for _ in range(8))
        self.assertEqual(data, expected)
        self.assertTrue(fixture.scan_write(scan_frame(1)))
        self.assertEqual(fixture.scan_read(128), scan_frame(1))

    def test_high_speed_enumeration_and_idle_ews(self):
        self.exercise_peer(CAPABILITIES, LONG_HEADER, "<BBHIH", (0, 0))

    def test_legacy_headers(self):
        self.exercise_peer(0, SHORT_HEADER, "<BBHI", (0,))

    def test_fixed_ews_get_and_response_lifetime(self):
        self.exercise_peer(CAPABILITIES, LONG_HEADER, "<BBHIH", (0, 0), ews_http=True)

    def test_interrupt_start_stop_and_order(self):
        self.exercise_peer(CAPABILITIES, LONG_HEADER, "<BBHIH", (0, 0), ews_interrupt=True)

    def test_held_read_completes_only_on_matching_cancel(self):
        self.exercise_peer(CAPABILITIES, LONG_HEADER, "<BBHIH", (0, 0), hold_first_read=True)

    def test_printer_class_identity_and_status(self):
        self.exercise_peer(CAPABILITIES, LONG_HEADER, "<BBHIH", (0, 0), usb_print=True)

    def test_printer_accepts_exact_chunks_only(self):
        self.exercise_peer(CAPABILITIES, LONG_HEADER, "<BBHIH", (0, 0), print_job=b"abcdef")

    def test_printer_stalls_past_fault_offset(self):
        self.exercise_peer(CAPABILITIES, LONG_HEADER, "<BBHIH", (0, 0),
                           print_job=b"abcdef", print_fail_after=3)

    def test_second_unit_serials(self):
        self.exercise_peer(CAPABILITIES, LONG_HEADER, "<BBHIH", (0, 0),
                           ews_http=True, second_unit=True)

    def test_scanner_settings_reads_are_independent_of_ews(self):
        self.exercise_peer(CAPABILITIES, LONG_HEADER, "<BBHIH", (0, 0),
                           ews_interrupt=True, scan_settings=True)

    def test_scanner_page_sequence_and_release(self):
        self.exercise_peer(CAPABILITIES, LONG_HEADER, "<BBHIH", (0, 0), scan_page=True)

    def exercise_peer(self, capabilities, header, bulk_format, bulk_extra,
                      ews_http=False, ews_interrupt=False, hold_first_read=False, usb_print=False,
                      second_unit=False, scan_settings=False, scan_page=False, print_job=b"",
                      print_fail_after=None):
        server, client = socket.socketpair()
        with server, client:
            errors = []

            def serve():
                try:
                    with server:
                        Fixture(server, ews_http, ews_interrupt, hold_first_read,
                                usb_print=usb_print, second_unit=second_unit,
                                scan_settings=scan_settings, scan_page=scan_page,
                                print_job=print_job, print_fail_after=print_fail_after).run()
                except Exception as error:
                    errors.append(error)

            worker = threading.Thread(target=serve, daemon=True)
            worker.start()
            client.settimeout(2)
            with client.makefile("rb") as wire:
                def receive(layout=header):
                    kind, length, packet_id = layout.unpack(wire.read(layout.size))
                    return kind, packet_id, wire.read(length)

                def send(kind, packet_id, payload=b"", layout=header):
                    client.sendall(layout.pack(kind, len(payload), packet_id) + payload)

                hello = receive(SHORT_HEADER)
                self.assertEqual(hello[:2], (0, 0))
                send(0, 0, struct.pack("<64sI", b"test-peer", capabilities), SHORT_HEADER)
                kind, _, endpoints = receive()
                self.assertEqual(kind, 5)
                self.assertEqual(len(endpoints), 160 if capabilities else 96)
                self.assertEqual((endpoints[2], endpoints[18], endpoints[19]), (2, 2, 3))
                kind, _, interfaces = receive()
                self.assertEqual(kind, 4)
                self.assertEqual(interfaces[4:7], bytes((0, 1, 2)))
                kind, _, device = receive()
                self.assertEqual(kind, 1)
                self.assertEqual(device[:8], bytes.fromhex("02 00 00 00 f0 03 2a 04"))
                self.assertEqual(len(device), 10 if capabilities else 8)
                packet_id = (1 << 32) + 10 if capabilities else 10

                def control(kind, request, value, index, length, status=0):
                    endpoint = kind & 0x80
                    send(100, packet_id, CONTROL.pack(endpoint, request, kind, 0,
                                                       value, index, length))
                    packet_type, reply_id, reply = receive()
                    self.assertEqual((packet_type, reply_id), (100, packet_id))
                    payload = reply[CONTROL.size:]
                    self.assertEqual(CONTROL.unpack_from(reply),
                                     (endpoint, request, kind, status, value, index, len(payload)))
                    return payload

                send(3, 0)
                serial = ("M1136LAB0002" if second_unit else "M1136LAB0001").encode("utf-16le")
                self.assertEqual(control(0x80, 6, 0x0303, 0x0409, 26), b"\x1a\x03" + serial)
                self.assertEqual(control(0x80, 6, 0x0200, 0, 85), bytes.fromhex(
                    "09 02 55 00 03 01 00 c0 31 09 04 00 00 02 07 01 02 04 "
                    "07 05 01 02 00 02 00 07 05 81 02 00 02 00 "
                    "09 04 01 00 03 ff 02 10 06 07 05 02 02 00 02 00 "
                    "07 05 82 02 00 02 00 07 05 83 03 08 00 0c "
                    "09 04 02 00 02 ff ff ff 07 07 05 05 02 00 02 00 "
                    "07 05 85 02 00 02 00"))
                self.assertEqual(control(0xa1, 0, 0, 0, 2, status=4), b"")
                send(6, packet_id, b"\x01")
                self.assertEqual(receive(), (8, packet_id, b"\0\x01"))
                if usb_print or print_job:
                    prefix = control(0xa1, 0, 0, 0, 2)
                    identity = control(0xa1, 0, 0, 0, 1024)
                    self.assertEqual(len(prefix), 2)
                    self.assertEqual(prefix, identity[:2])
                    self.assertEqual(int.from_bytes(prefix, "big"), len(identity))
                    self.assertIn(b"MFG:Hewlett-Packard;", identity[2:])
                    self.assertIn(b"MDL:HP LaserJet Professional M1136 MFP;", identity[2:])
                    self.assertEqual(control(0xa1, 1, 0, 0, 1), b"\x18")
                    self.assertEqual(control(0xa1, 0, 0, 0x100, 2, status=4), b"")
                    self.assertEqual(control(0xa1, 0, 0, 1, 2, status=4), b"")
                    self.assertEqual(control(0xa1, 0, 1, 0, 2, status=4), b"")
                    self.assertEqual(control(0xa1, 1, 0, 1, 1, status=4), b"")
                else:
                    self.assertEqual(control(0xa1, 0, 0, 0, 2, status=4), b"")
                send(15, packet_id, b"\x83")
                self.assertEqual(receive(), (17, packet_id, b"\0\x83"))
                send(101, packet_id, struct.pack(bulk_format, 0x82, 0, 512, *bulk_extra))
                self.assertEqual(receive(), (101, packet_id,
                                             struct.pack(bulk_format, 0x82, 4, 0, *bulk_extra)))
                def bulk(endpoint, length, outgoing=b"", status=0, actual=0, incoming=b""):
                    send(101, packet_id, struct.pack(
                        bulk_format, endpoint, 0, length, *bulk_extra) + outgoing)
                    self.assertEqual(receive(), (101, packet_id, struct.pack(
                        bulk_format, endpoint, status, actual, *bulk_extra) + incoming))

                if print_fail_after is not None:
                    bulk(0x01, 6, print_job, status=4)
                    bulk(0x01, 3, b"abc", actual=3)
                    bulk(0x01, 3, b"def", status=4)
                    bulk(0x01, 3, b"def", status=4)
                    bulk(0x01, 3, b"abc", status=4)
                elif print_job:
                    bulk(0x81, 6, status=4)
                    bulk(0x01, 3, b"def", status=4)
                    bulk(0x01, 3, b"abc", actual=3)
                    bulk(0x01, 3, b"abc", status=4)
                    bulk(0x01, 4, b"defg", status=4)
                    bulk(0x01, 3, b"def", actual=3)
                    bulk(0x01, 6, print_job, status=4)
                else:
                    bulk(0x01, 3, b"abc", status=4)
                if scan_settings:
                    bulk(0x85, 512, status=4)
                    bulk(0x05, 32, SCAN_GET_SETTINGS[:7] + b"\x07" + bytes(24), status=4)
                    bulk(0x05, 32, SCAN_GET_SETTINGS, actual=32)
                    bulk(0x05, 32, SCAN_GET_SETTINGS, status=4)
                    bulk(0x85, 32, actual=32, incoming=SCAN_SETTINGS_REPLY[:32])
                    bulk(0x85, 512, actual=100, incoming=SCAN_SETTINGS_REPLY[32:])
                    bulk(0x85, 512, status=4)
                    self.assertEqual(SCAN_SETTINGS_REPLY[:8], b"ASP\x01\0\0\0\x06")
                    self.assertEqual(struct.unpack_from(">I", SCAN_SETTINGS_REPLY, 20)[0], 100)
                if scan_page:
                    def scan_read(reply):
                        for offset in range(0, len(reply), 127):
                            fragment = reply[offset:offset + 127]
                            bulk(0x85, 512, actual=len(fragment), incoming=fragment)

                    bulk(0x05, 32, scan_frame(2), status=4)
                    for cancel_at, settings in (("start", SCAN_PAGE_SETTINGS), ("image", SCAN_PAGE_SETTINGS),
                                                (None, SCAN_PAGE_SETTINGS), (None, SCAN_WIA_SETTINGS)):
                        bulk(0x05, 32, SCAN_GET_SETTINGS, actual=32)
                        scan_read(SCAN_SETTINGS_REPLY)
                        bulk(0x05, 32, scan_frame(0), actual=32)
                        scan_read(scan_frame(0))
                        bulk(0x05, 32, scan_frame(7, outgoing_length=100), actual=32)
                        bulk(0x05, 100, bytes(100), status=4)
                        bulk(0x05, 100, settings, actual=100)
                        scan_read(scan_frame(7))
                        bulk(0x05, 32, scan_frame(2), actual=32)
                        bulk(0x05, 32, scan_frame(3), status=4)
                        scan_read(scan_frame(2))
                        bulk(0x05, 32, scan_frame(1), status=4)
                        if cancel_at == "start":
                            bulk(0x05, 32, scan_frame(3), actual=32)
                            scan_read(scan_frame(4))
                        else:
                            prefix = scan_frame(9, settings)
                            scan_read(prefix + SCAN_PAGE_PREFIX[len(prefix):])
                            if cancel_at == "image":
                                bulk(0x05, 32, scan_frame(3), actual=32)
                                scan_read(SCAN_ROW_REMAINDER + scan_frame(4))
                            else:
                                scan_read(SCAN_PAGE_SUFFIX)
                        bulk(0x05, 32, scan_frame(1), actual=32)
                        scan_read(scan_frame(1))
                if ews_http or ews_interrupt or hold_first_read:
                    response = (EWS_RESPONSE.replace(b">11360001<", b">11360002<")
                                if second_unit else EWS_RESPONSE)
                    if hold_first_read:
                        bulk(0x02, len(EWS_GET), EWS_GET, actual=len(EWS_GET))
                        held_id = packet_id + 1
                        send(101, held_id, struct.pack(bulk_format, 0x82, 0, 512, *bulk_extra))
                        send(21, held_id + 1)
                        send(7, packet_id)
                        self.assertEqual(receive(), (8, packet_id, b"\0\x01"))
                        send(21, held_id)
                        self.assertEqual(receive(), (101, held_id, struct.pack(
                            bulk_format, 0x82, 1, 0, *bulk_extra)))
                        bulk(0x82, 512, status=4)
                    bulk(0x02, len(EWS_GET), EWS_GET, actual=len(EWS_GET))
                    bulk(0x02, len(EWS_GET), EWS_GET, status=4)
                    bulk(0x82, 64, actual=64, incoming=response[:64])
                    tail = response[64:]
                    bulk(0x82, 512, actual=len(tail), incoming=tail)
                    if ews_interrupt:
                        self.assertEqual(receive(), (103, 0, b"\x83\0\x08\0EWSLAB\0\0"))
                        send(16, packet_id, b"\x83")
                        self.assertEqual(receive(), (17, packet_id, b"\0\x83"))
                        bulk(0x02, len(EWS_GET), EWS_GET, actual=len(EWS_GET))
                        bulk(0x82, 512, actual=len(response), incoming=response)
                        send(15, packet_id, b"\x83")
                        self.assertEqual(receive(), (17, packet_id, b"\0\x83"))
                        bulk(0x02, len(EWS_GET), EWS_GET, actual=len(EWS_GET))
                        bulk(0x82, 512, actual=len(response), incoming=response)
                        self.assertEqual(receive(), (103, 1, b"\x83\0\x08\0EWSLAB\x01\0"))
                    bulk(0x82, 512, status=4)
                    bulk(0x02, len(EWS_GET), EWS_GET, actual=len(EWS_GET))
                    send(3, 0)
                    send(6, packet_id, b"\x01")
                    self.assertEqual(receive(), (8, packet_id, b"\0\x01"))
                    bulk(0x82, 512, status=4)
                    bulk(0x02, 4, b"POST", status=4)
                send(3, 0)
                send(7, packet_id)
                self.assertEqual(receive(), (8, packet_id, b"\0\0"))
            client.shutdown(socket.SHUT_WR)
            worker.join(2)
            self.assertFalse(worker.is_alive())
            self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
