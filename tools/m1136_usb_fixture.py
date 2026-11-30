#!/usr/bin/env python3
"""Expose the M1136 composite descriptors to one QEMU usb-redir connection."""

import argparse
import hashlib
import socket
import struct
from pathlib import Path


DEVICE = bytes.fromhex("12 01 00 02 00 00 00 40 f0 03 2a 04 00 01 01 02 03 01")
QUALIFIER = bytes.fromhex("0a 06 00 02 00 00 00 40 01 00")
STRINGS = {1: "M1136 Lab", 2: "M1136 USB fixture", 3: "M1136LAB0001",
           4: "Print", 6: "EWS", 7: "Scan"}
# Interface class, subclass, protocol, string index, and endpoint descriptors.
INTERFACES = (
    (7, 1, 2, 4, ((0x01, 2, 512, 0), (0x81, 2, 512, 0))),
    (255, 2, 16, 6, ((0x02, 2, 512, 0), (0x82, 2, 512, 0), (0x83, 3, 8, 12))),
    (255, 255, 255, 7, ((0x05, 2, 512, 0), (0x85, 2, 512, 0))),
)
CONTROL = struct.Struct("<BBBBHHH")
SHORT_HEADER = struct.Struct("<III")
LONG_HEADER = struct.Struct("<IIQ")
BCD, MAX_PACKET, LONG_ID, LONG_BULK = (1 << bit for bit in (1, 4, 5, 6))
CAPABILITIES = BCD | MAX_PACKET | LONG_ID | LONG_BULK
STALL = 4
CANCELLED = 1
PRINT_ID = (b"MFG:Hewlett-Packard;MDL:HP LaserJet Professional M1136 MFP;"
            b"CMD:ZJS,HBS,PJL,ACL,HTTP;CLS:PRINTER;"
            b"DES:HP LaserJet Professional M1136 MFP;")
PRINT_ID_REPLY = struct.pack(">H", len(PRINT_ID) + 2) + PRINT_ID
PRINT_PORT_STATUS = b"\x18"  # Selected, no error, paper available.


def scan_frame(operation, payload=b"", *, outgoing_length=0):
    return struct.pack(">8I", 0x41535001, operation, 0, 0, 0,
                       outgoing_length or len(payload), 0, 0) + payload


SCAN_GET_SETTINGS = scan_frame(6)
SCAN_SETTINGS = struct.pack(">25I", 24, 6, 6, 600, *([0] * 11), 2,
                            *([0] * 6), 1169, 850, 1)
SCAN_SETTINGS_REPLY = scan_frame(6, SCAN_SETTINGS)
scan_page_words = list(struct.unpack(">25I", SCAN_SETTINGS))
scan_page_words[3], scan_page_words[15] = 150, 10
scan_page_words[18], scan_page_words[19] = 14, 20
SCAN_PAGE_SETTINGS = struct.pack(">25I", *scan_page_words)
scan_page_words[18], scan_page_words[19] = 2, 2
SCAN_WIA_SETTINGS = struct.pack(">25I", *scan_page_words)
scan_page_words[15], scan_page_words[24] = 6, 0
SCAN_WIA_GRAY_SETTINGS = struct.pack(">25I", *scan_page_words)
SCAN_IMAGE_HEADER = struct.pack(">6I", 10, 0, 0, 1, 3, 4)
# Two padded BRG rows with different channel values.
SCAN_PLANES = bytes((70, 80, 90, 255, 10, 20, 30, 255, 40, 50, 60, 255,
                    71, 81, 91, 255, 11, 21, 31, 255, 41, 51, 61, 255))
SCAN_NEXT_ROW = scan_frame(5, SCAN_IMAGE_HEADER + SCAN_PLANES[12:])
SCAN_ROW_SPLIT = 36  # The next image header and four bytes of its payload.
SCAN_PAGE_PREFIX = b"".join((
    scan_frame(9, SCAN_PAGE_SETTINGS), scan_frame(10), scan_frame(11),
    scan_frame(5, SCAN_IMAGE_HEADER + SCAN_PLANES[:5]),
    scan_frame(5, SCAN_IMAGE_HEADER + SCAN_PLANES[5:12]),
    SCAN_NEXT_ROW[:SCAN_ROW_SPLIT],
))
SCAN_ROW_REMAINDER = SCAN_NEXT_ROW[SCAN_ROW_SPLIT:]
SCAN_DONE = scan_frame(14) + scan_frame(13) + scan_frame(12)
SCAN_PAGE_SUFFIX = SCAN_ROW_REMAINDER + SCAN_DONE
SCAN_GRAY_HEADER = struct.pack(">6I", 6, 0, 0, 1, 3, 4)
SCAN_GRAY_NEXT_ROW = scan_frame(5, SCAN_GRAY_HEADER + bytes((255, 200, 15, 255)))
SCAN_GRAY_PREFIX = (scan_frame(10) + scan_frame(11) +
                    scan_frame(5, SCAN_GRAY_HEADER + bytes((0, 127, 128, 255))) +
                    SCAN_GRAY_NEXT_ROW[:SCAN_ROW_SPLIT])
SCAN_GRAY_REMAINDER = SCAN_GRAY_NEXT_ROW[SCAN_ROW_SPLIT:]
EWS_GET = (b"GET /DevMgmt/ConsumableConfigDyn.xml HTTP/1.1\r\nCONTENT-LENGTH: 0\r\n"
           b"USER-AGENT:hp Proxy/3.0\r\nHOST:localhost:3910\r\n\r\n")
EWS_BODY = (
    b'<ConsumableInfo xmlns="http://www.hp.com/schemas/imaging/con/ledm/'
    b'consumableconfigdyn/2007/11/19"><SerialNumber '
    b'xmlns="http://www.hp.com/schemas/imaging/con/dictionaries/1.0/">'
    b'11360001</SerialNumber></ConsumableInfo>'
)
EWS_RESPONSE = (b"HTTP/1.1 200 OK\r\nContent-Type: text/xml\r\nContent-Length: "
                + str(len(EWS_BODY)).encode("ascii") + b"\r\n\r\n" + EWS_BODY)


def configuration(descriptor_type):
    body = bytearray()
    for number, (cls, subclass, protocol, name, endpoints) in enumerate(INTERFACES):
        body += bytes((9, 4, number, 0, len(endpoints), cls, subclass, protocol, name))
        for address, kind, size, interval in endpoints:
            if descriptor_type == 7:
                # USB 2.0 full-speed bulk uses 64-byte packets. The high-speed
                # interrupt interval of 12 corresponds to 256 ms, capped at 255.
                size, interval = (64, 0) if kind == 2 else (size, 255)
            body += struct.pack("<BBBBHB", 7, 5, address, kind, size, interval)
    return struct.pack("<BBHBBBBB", 9, descriptor_type, 9 + len(body),
                       len(INTERFACES), 1, 0, 0xc0, 49) + body


def descriptor(value, language, serial=STRINGS[3]):
    kind, index = divmod(value, 256)
    if kind == 3:
        if index == 0 and language == 0:
            return bytes.fromhex("04 03 09 04")
        if language == 0x0409 and index in STRINGS:
            data = (serial if index == 3 else STRINGS[index]).encode("utf-16le")
            return bytes((len(data) + 2, 3)) + data
    if index == 0 and language == 0:
        if kind in (2, 7):
            return configuration(kind)
        return {1: DEVICE, 6: QUALIFIER}.get(kind)
    return None


def interface_info():
    columns = zip(*((number, *interface[:3])
                    for number, interface in enumerate(INTERFACES)))
    return struct.pack("<I", len(INTERFACES)) + b"".join(
        bytes(column).ljust(32, b"\0") for column in columns)


def endpoint_info(include_sizes):
    kinds, intervals, interfaces, sizes = [255] * 32, [0] * 32, [0] * 32, [0] * 32
    kinds[0] = kinds[16] = 0
    sizes[0] = sizes[16] = 64
    for number, interface in enumerate(INTERFACES):
        for address, kind, size, interval in interface[4]:
            index = (address & 15) + (16 if address & 128 else 0)
            kinds[index], intervals[index], interfaces[index], sizes[index] = (
                kind, interval, number, size)
    data = bytes(kinds + intervals + interfaces)
    return data + struct.pack("<32H", *sizes) if include_sizes else data


class Fixture:
    def __init__(self, connection, ews_http=False, ews_interrupt=False, hold_first_read=False,
                 *, usb_print=False, second_unit=False, scan_settings=False, scan_page=False,
                 print_job=b"", print_fail_after=None):
        self.connection = connection
        self.header = SHORT_HEADER
        self.capabilities = 0
        self.ews_http = ews_http or ews_interrupt or hold_first_read
        self.ews_interrupt = ews_interrupt
        self.hold_first_read = hold_first_read
        self.usb_print = usb_print or bool(print_job)
        self.print_job = print_job
        self.print_received = 0
        self.print_limit = len(print_job) if print_fail_after is None else print_fail_after
        self.scan_settings = scan_settings or scan_page
        self.scan_page = scan_page
        self.serial = "M1136LAB0002" if second_unit else STRINGS[3]
        self.ews_response = (EWS_RESPONSE.replace(b"11360001", b"11360002")
                             if second_unit else EWS_RESPONSE)
        self.configure(0)

    def configure(self, value):
        self.config = value
        self.ews_pending = b""
        self.scan_pending = b""
        self.scan_phase = "idle"
        self.scan_selection = SCAN_PAGE_SETTINGS
        self.held_read = None
        self.interrupt_receiving = False
        self.interrupt_id = 0

    def send(self, kind, packet_id, data=b""):
        self.connection.sendall(self.header.pack(kind, len(data), packet_id) + data)

    def receive(self, stream):
        raw = stream.read(self.header.size)
        if not raw:
            return None
        if len(raw) != self.header.size:
            raise ValueError("truncated usbredir header")
        kind, length, packet_id = self.header.unpack(raw)
        if length > 1024 * 1024:
            raise ValueError("usbredir message exceeds fixture limit")
        payload = stream.read(length)
        if len(payload) != length:
            raise ValueError("truncated usbredir message")
        return kind, packet_id, payload

    def run(self):
        self.send(0, 0, struct.pack("<64sI", b"M1136 USB fixture", CAPABILITIES))
        with self.connection.makefile("rb") as stream:
            hello = self.receive(stream)
            if hello is None or hello[:2] != (0, 0) or len(hello[2]) < 64 or len(hello[2]) % 4:
                raise ValueError("expected usbredir hello")
            if len(hello[2]) >= 68:
                self.capabilities = CAPABILITIES & struct.unpack_from("<I", hello[2], 64)[0]
            if self.capabilities & LONG_ID:
                self.header = LONG_HEADER
            self.send(5, 0, endpoint_info(self.capabilities & MAX_PACKET))
            self.send(4, 0, interface_info())
            connect = struct.pack("<BBBBHH", 2, 0, 0, 0, 0x03f0, 0x042a)
            if self.capabilities & BCD:
                connect += DEVICE[12:14]
            self.send(1, 0, connect)
            print("connected 03f0:042a at high speed", flush=True)
            while (packet := self.receive(stream)) is not None:
                self.dispatch(*packet)

    def control(self, packet_id, data):
        endpoint, request, kind, _, value, index, length = CONTROL.unpack_from(data)
        expected_data = 0 if kind & 128 else length
        if endpoint not in (0, 128) or bool(endpoint & 128) != bool(kind & 128):
            raise ValueError("invalid control endpoint")
        if len(data) != CONTROL.size + expected_data:
            raise ValueError("invalid control payload length")
        reply = None
        if kind == 0x80 and request == 6:
            reply = descriptor(value, index, self.serial)
        elif kind == 0x80 and request == 0 and value == index == 0:
            reply = b"\x01\0"
        elif kind == 0x80 and request == 8 and value == index == 0:
            reply = bytes((self.config,))
        elif kind == 0x81 and request in (0, 10) and value == 0:
            if self.config and index < len(INTERFACES):
                reply = b"\0\0" if request == 0 else b"\0"
        elif kind == 0x82 and request == 0 and value == 0:
            if index in (0, 128) or self.has_endpoint(index):
                reply = b"\0\0"
        elif kind == 2 and request == 1 and value == length == 0:
            if self.has_endpoint(index):
                reply = b""
        elif self.usb_print and self.config and kind == 0xa1 and value == index == 0:
            # GET_DEVICE_ID encodes the interface and alternate setting in wIndex.
            # GET_PORT_STATUS uses the interface number directly. Both are zero here.
            reply = {0: PRINT_ID_REPLY, 1: PRINT_PORT_STATUS}.get(request)
        status = STALL if reply is None else 0
        reply = (reply or b"")[:length]
        print(f"control {kind:02x}/{request:02x} {value:04x}:{index:04x} "
              f"length={length} status={status} returned={len(reply)}", flush=True)
        self.send(100, packet_id, CONTROL.pack(
            endpoint, request, kind, status, value, index, len(reply)) + reply)

    def has_endpoint(self, index):
        return self.config and any(
            endpoint[0] == index for interface in INTERFACES for endpoint in interface[4])

    def dispatch(self, kind, packet_id, data):
        if kind == 100:
            self.control(packet_id, data)
        elif kind in (101, 103):
            self.transfer(kind, packet_id, data)
        elif kind == 3 and not data:
            self.configure(0)
            print("reset", flush=True)
        elif kind in (6, 7) and len(data) == (kind == 6):
            status = 0
            if kind == 6:
                if data[0] in (0, 1):
                    self.configure(data[0])
                else:
                    status = STALL
                print(f"set configuration {data[0]} status={status}", flush=True)
            self.send(8, packet_id, bytes((status, self.config)))
        elif (kind, len(data)) in ((9, 2), (10, 1)):
            valid = self.config and data[0] < len(INTERFACES) and data[1:] in (b"", b"\0")
            self.send(11, packet_id, bytes((0 if valid else STALL, data[0], 0)))
        elif kind in (15, 16) and len(data) == 1:
            valid = self.config and data[0] == 0x83
            status = 0 if valid else STALL
            action = "start" if kind == 15 else "stop"
            if valid:
                self.interrupt_receiving = kind == 15
            print(f"{action} interrupt {data[0]:02x} status={status}", flush=True)
            self.send(17, packet_id, bytes((status, data[0])))
        elif kind == 21 and not data:
            if self.held_read and self.held_read[0] == packet_id:
                _, reply = self.held_read
                self.held_read = None
                self.ews_pending = b""
                self.send(101, packet_id, reply)
                print(f"EWS bulk 82 cancelled id={packet_id}", flush=True)
        else:
            raise ValueError(f"unexpected usbredir type {kind} with {len(data)} bytes")

    def scan_write(self, outgoing):
        if self.scan_pending:
            return False
        if self.scan_phase == "idle" and outgoing == SCAN_GET_SETTINGS:
            self.scan_pending = SCAN_SETTINGS_REPLY
            return True
        if not self.scan_page:
            return False
        if self.scan_phase == "idle" and outgoing == scan_frame(0):
            self.scan_phase, self.scan_pending = "locked", scan_frame(0)
        elif self.scan_phase == "locked" and outgoing == scan_frame(7, outgoing_length=100):
            self.scan_phase = "waiting for settings"
        elif self.scan_phase == "waiting for settings" and outgoing in (
                SCAN_PAGE_SETTINGS, SCAN_WIA_SETTINGS, SCAN_WIA_GRAY_SETTINGS):
            self.scan_selection = outgoing
            self.scan_phase, self.scan_pending = "ready", scan_frame(7)
        elif self.scan_phase == "ready" and outgoing == scan_frame(2):
            self.scan_phase, self.scan_pending = "started", scan_frame(2)
        elif self.scan_phase == "started" and outgoing == scan_frame(3):
            self.scan_phase, self.scan_pending = "finished", scan_frame(4)
        elif self.scan_phase == "image prefix" and outgoing == scan_frame(3):
            # Finish the in-flight frame before reporting ABORT on the same stream.
            self.scan_phase, self.scan_pending = "finished", self.scan_row_remainder() + scan_frame(4)
        elif self.scan_phase == "finished" and outgoing == scan_frame(1):
            self.scan_phase, self.scan_pending = "idle", scan_frame(1)
        else:
            return False
        return True

    def scan_read(self, length):
        if self.scan_phase == "started" and not self.scan_pending:
            settings = scan_frame(9, self.scan_selection)
            self.scan_phase = "image prefix"
            prefix = (SCAN_GRAY_PREFIX if self.scan_selection == SCAN_WIA_GRAY_SETTINGS
                      else SCAN_PAGE_PREFIX[len(settings):])
            self.scan_pending = settings + prefix
        elif self.scan_phase == "image prefix" and not self.scan_pending:
            self.scan_phase, self.scan_pending = "finished", self.scan_row_remainder() + SCAN_DONE
        limit = min(length, 127) if self.scan_page else length
        incoming, self.scan_pending = self.scan_pending[:limit], self.scan_pending[limit:]
        return incoming

    def scan_row_remainder(self):
        return SCAN_GRAY_REMAINDER if self.scan_selection == SCAN_WIA_GRAY_SETTINGS else SCAN_ROW_REMAINDER

    def transfer(self, kind, packet_id, data):
        layout = "<BBH"
        if kind == 101:
            layout = "<BBHIH" if self.capabilities & LONG_BULK else "<BBHI"
        if len(data) < struct.calcsize(layout):
            raise ValueError("truncated transfer header")
        endpoint, _, length, *extra = struct.unpack_from(layout, data)
        if len(extra) == 2:
            length |= extra[1] << 16
            extra[1] = 0
        outgoing = data[struct.calcsize(layout):]
        if len(outgoing) != (0 if endpoint & 128 else length):
            raise ValueError("invalid transfer payload length")
        status = STALL
        completed = 0
        incoming = b""
        if self.print_job and self.config and kind == 101 and endpoint == 0x01 and not any(extra):
            end = self.print_received + length
            if end <= self.print_limit and outgoing == self.print_job[self.print_received:end]:
                status, completed = 0, length
                self.print_received = end
                if length and end == len(self.print_job):
                    print(f"PRINT job complete bytes={end} "
                          f"sha256={hashlib.sha256(self.print_job).hexdigest()}", flush=True)
            print(f"PRINT bulk 01 requested={length} completed={completed} status={status}", flush=True)
        if self.ews_http and self.config and kind == 101 and not any(extra):
            if endpoint == 0x02 and outgoing == EWS_GET and not self.ews_pending:
                self.ews_pending = self.ews_response
                status, completed = 0, length
            elif endpoint == 0x82 and length and self.ews_pending:
                if self.hold_first_read:
                    self.hold_first_read = False
                    self.held_read = (packet_id, struct.pack(layout, endpoint, CANCELLED, 0, *extra))
                    print(f"EWS bulk 82 held id={packet_id} requested={length}", flush=True)
                    return
                if self.held_read is None:
                    incoming, self.ews_pending = self.ews_pending[:length], self.ews_pending[length:]
                    status, completed = 0, len(incoming)
            if endpoint in (0x02, 0x82):
                print(f"EWS bulk {endpoint:02x} requested={length} "
                      f"completed={completed} status={status}", flush=True)
        if self.scan_settings and self.config and kind == 101 and not any(extra):
            if endpoint == 0x05 and self.scan_write(outgoing):
                status, completed = 0, length
                if length == 32:
                    operation = struct.unpack_from(">I", outgoing, 4)[0]
                    print(f"SCAN ASP command {operation}", flush=True)
            elif endpoint == 0x85 and length:
                incoming = self.scan_read(length)
                if incoming:
                    status, completed = 0, len(incoming)
            if endpoint in (0x05, 0x85):
                print(f"SCAN bulk {endpoint:02x} requested={length} "
                      f"completed={completed} status={status}", flush=True)
        self.send(kind, packet_id, struct.pack(layout, endpoint, status, completed, *extra) + incoming)
        if endpoint == 0x82 and incoming and not self.ews_pending and self.ews_interrupt and self.interrupt_receiving:
            payload = struct.pack("<6sH", b"EWSLAB", self.interrupt_id & 0xffff)
            self.send(103, self.interrupt_id, struct.pack("<BBH", 0x83, 0, len(payload)) + payload)
            print(f"EWS interrupt 83 id={self.interrupt_id} bytes={len(payload)}", flush=True)
            self.interrupt_id += 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--socket", type=Path, required=True, help="new local Unix socket")
    parser.add_argument("--ews-http", action="store_true", help="serve the fixed synthetic EWS GET")
    parser.add_argument("--ews-interrupt", action="store_true",
                        help="serve the synthetic GET and issue an interrupt after each reply")
    parser.add_argument("--hold-first-read", action="store_true",
                        help="withhold the first EWS bulk reply until cancellation")
    parser.add_argument("--usb-print", action="store_true",
                        help="serve the printer class device ID and ready status")
    parser.add_argument("--print-job", type=Path, help="accept one exact synthetic job on bulk OUT 01")
    parser.add_argument("--print-fail-after", type=int, metavar="BYTES",
                        help="stall print writes past this offset of the expected job")
    parser.add_argument("--second-unit", action="store_true",
                        help="use distinct synthetic USB and consumable serial numbers")
    parser.add_argument("--scan-settings", action="store_true",
                        help="serve one fixed read-only ASP settings request at a time")
    parser.add_argument("--scan-page", action="store_true",
                        help="serve a fixed 3 by 2 RGB ASP acquisition and release")
    args = parser.parse_args()
    print_job = b""
    if args.print_job is not None:
        with args.print_job.open("rb") as source:
            print_job = source.read(16 * 1024 * 1024 + 1)
        if not 0 < len(print_job) <= 16 * 1024 * 1024:
            parser.error("--print-job requires a job of 1 to 16777216 bytes")
    if args.print_fail_after is not None and not 0 <= args.print_fail_after < len(print_job):
        parser.error("--print-fail-after requires an offset smaller than the expected job")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(args.socket))
        try:
            args.socket.chmod(0o600)
            listener.listen(1)
            print(f"listening on {args.socket}", flush=True)
            connection, _ = listener.accept()
            with connection:
                try:
                    Fixture(connection, args.ews_http, args.ews_interrupt, args.hold_first_read,
                            usb_print=args.usb_print, second_unit=args.second_unit,
                            scan_settings=args.scan_settings, scan_page=args.scan_page,
                            print_job=print_job, print_fail_after=args.print_fail_after).run()
                except (BrokenPipeError, ConnectionResetError):
                    # QEMU can close its socket while a stop acknowledgement
                    # is in flight during surprise removal.
                    print("usbredir peer disconnected", flush=True)
        finally:
            args.socket.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
