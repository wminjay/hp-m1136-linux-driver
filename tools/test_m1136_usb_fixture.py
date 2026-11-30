import socket
import struct
import threading
import unittest

from m1136_usb_fixture import CAPABILITIES, CONTROL, Fixture, LONG_HEADER, SHORT_HEADER


class FixtureWireTest(unittest.TestCase):
    def test_high_speed_enumeration_and_idle_ews(self):
        self.exercise_peer(CAPABILITIES, LONG_HEADER, "<BBHIH", (0, 0))

    def test_legacy_headers(self):
        self.exercise_peer(0, SHORT_HEADER, "<BBHI", (0,))

    def exercise_peer(self, capabilities, header, bulk_format, bulk_extra):
        server, client = socket.socketpair()
        with server, client:
            errors = []

            def serve():
                try:
                    with server:
                        Fixture(server).run()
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
                send(3, 0)
                send(100, packet_id, CONTROL.pack(128, 6, 128, 0, 0x0200, 0, 85))
                kind, reply_id, packet = receive()
                self.assertEqual((kind, reply_id), (100, packet_id))
                self.assertEqual(packet[CONTROL.size:], bytes.fromhex(
                    "09 02 55 00 03 01 00 c0 31 09 04 00 00 02 07 01 02 04 "
                    "07 05 01 02 00 02 00 07 05 81 02 00 02 00 "
                    "09 04 01 00 03 ff 02 10 06 07 05 02 02 00 02 00 "
                    "07 05 82 02 00 02 00 07 05 83 03 08 00 0c "
                    "09 04 02 00 02 ff ff ff 07 07 05 05 02 00 02 00 "
                    "07 05 85 02 00 02 00"))
                send(6, packet_id, b"\x01")
                self.assertEqual(receive(), (8, packet_id, b"\0\x01"))
                send(15, packet_id, b"\x83")
                self.assertEqual(receive(), (17, packet_id, b"\0\x83"))
                send(101, packet_id, struct.pack(bulk_format, 0x82, 0, 512, *bulk_extra))
                self.assertEqual(receive(), (101, packet_id,
                                             struct.pack(bulk_format, 0x82, 4, 0, *bulk_extra)))
                send(3, 0)
                send(7, packet_id)
                self.assertEqual(receive(), (8, packet_id, b"\0\0"))
            client.shutdown(socket.SHUT_WR)
            worker.join(2)
            self.assertFalse(worker.is_alive())
            self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
