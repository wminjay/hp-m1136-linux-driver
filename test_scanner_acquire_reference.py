"""Compare real native acquisition with the independent Python codecs/models."""
import ctypes as C
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from driver_reimplementation.scanner_settings import ScanJobSettings, ScanRect
from driver_reimplementation.scanner_wire import Frame, WireHeader, ImageDataHeader, MAGIC
from driver_reimplementation.scanner_rows import RowAssembler, RowSpec
from driver_reimplementation.scanner_session import ScanSession, SendResult, Phase

ROOT = Path(__file__).resolve().parent


class Config(C.Structure):
    _fields_ = [(name, C.c_uint32) for name in ('dpi', 'layout', 'top', 'left', 'bottom', 'right',
               'expected_width', 'expected_rows', 'command_ms', 'idle_ms', 'total_ms')]


def frame(op, payload=b'', status=0):
    return Frame(WireHeader((MAGIC, op, 11, 22, status, len(payload), 33, 44)), payload)


def template():
    words = [0xa000+i for i in range(25)]
    words[14] = 0
    words[20:24] = [0, 0, 1500, 850]
    return ScanJobSettings(tuple(words))


def desired(layout):
    return template().with_words({12: 150, 60: 6 if layout == 1 else 10,
           64: 0, 68: 0, 72: 100, 76: 100, 96: 0 if layout == 1 else 1})


def packets(layout, chunks, *,late_start=False):
    setting = desired(layout)
    frames = [frame(0), frame(7)]
    if not late_start:
        frames.append(frame(2))
    frames += [frame(9, setting.to_wire()), frame(10), frame(11)]
    for data in chunks:
        header = ImageDataHeader((6 if layout == 1 else 10, 99, 77, 1, 3, 4))
        frames.append(frame(5, header.to_wire()+data))
    frames += [frame(14), frame(13), frame(12)]
    if late_start:
        frames.append(frame(2))
    return frames+[frame(1)]


def reference(layout, frames, cancel_before=None):
    setting = desired(layout)
    session = ScanSession(setting)
    session.begin(0)
    rows = RowAssembler(RowSpec('gray8' if layout == 1 else 'brg8-lines', 3, 4))
    pixels = []
    commands = [WireHeader((MAGIC, 6, 0, 0, 0, 0, 0, 0)).to_wire()]

    def send():
        if session.send_pending:
            intent = session.intent
            commands.append(WireHeader((MAGIC, int(intent.operation), 0, 0, 0, len(intent.payload), 0, 0)).to_wire())
            if intent.payload:
                commands.append(intent.payload)
            session.record_send(intent.ticket, SendResult.FULL, 0)
    send()
    try:
        for index, item in enumerate(frames):
            if index == cancel_before:
                session.request_cancel(0)
                send()
            delivery = session.receive(item, 0)
            if delivery.kind in ('event', 'image'):
                if item.header.operation == 9:
                    reported = item.settings()
                    if (reported.resolution_dpi, reported.layout_code, reported.color_flag, reported.requested_rect) != (
                        setting.resolution_dpi, setting.layout_code, setting.color_flag, setting.requested_rect):
                        raise ValueError('Reported settings differ')
                elif item.header.operation == 5:
                    rows.push_frame(item)
                    while (row := rows.pop_row()) is not None:
                        pixels.append(row.pixels)
                elif item.header.operation == 14:
                    rows.finish(expected_rows=2)
            send()
        complete = session.phase == Phase.DONE and session.ownership.value == 'none'
        if cancel_before is not None and complete:
            assert session.outcome.value == 'cancelled'
    except ValueError:
        complete = False
    return complete, b''.join(pixels), commands


class Reference(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix='m1136-acquire-reference-')
        native = ROOT/'driver_reimplementation/native'
        library = Path(cls.temporary.name)/'oracle.so'
        args = [shutil.which('cc'), '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', '-shared', '-fPIC',
                '-I'+str(native), str(native/'scanner_acquire.c'), str(ROOT/'test_scanner_acquire_bridge.c'), '-o', str(library)]
        result = subprocess.run(args, capture_output=True, timeout=45)
        if result.returncode:
            raise RuntimeError(result.stderr.decode())
        cls.library = C.CDLL(str(library))
        cls.oracle = cls.library.acquisition_oracle
        cls.oracle.argtypes = [C.c_void_p, C.c_uint32, C.c_uint32, C.c_void_p, C.c_void_p, C.c_void_p,
                               C.c_void_p, C.c_void_p, C.c_void_p, C.c_void_p]
        cls.oracle.restype = C.c_int

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def native(self, layout, frames, cancel_before=None):
        data = frame(6, template().to_wire()).to_wire()+b''.join(item.to_wire() for item in frames)
        input_buffer = C.create_string_buffer(data)
        pixel_buffer = C.create_string_buffer(4096)
        source_buffer = C.create_string_buffer(4096)
        command_buffer = C.create_string_buffer(1024)
        sizes = (C.c_uint32*16)()
        stats = (C.c_uint32*16)()
        settings = C.create_string_buffer(100)
        config = Config(150, layout, 0, 0, 100, 100, 3, 2, 30000, 30000, 180000)
        cancel_at = 0xffffffff if cancel_before is None else 132+sum(len(item.to_wire()) for item in frames[:cancel_before])
        length = self.oracle(input_buffer, len(data), cancel_at, C.byref(config), pixel_buffer, source_buffer,
                             command_buffer, sizes, stats, settings)
        self.assertGreaterEqual(length, 0)
        self.assertEqual(settings.raw, desired(layout).to_wire())
        return list(stats), pixel_buffer.raw[:stats[6]], source_buffer.raw[:stats[7]], command_buffer.raw[:length], list(sizes)[:stats[14]]

    def test_gray_brg_fragmentation_and_events_before_start_ack(self):
        gray = b'abcXdefY'
        brg = bytes([1, 2, 3, 99, 11, 12, 13, 98, 21, 22, 23, 97, 4, 5, 6, 96, 14, 15, 16, 95, 24, 25, 26, 94])
        for layout, data in ((1, gray), (2, brg)):
            for split in (1, 5, len(data)):
                for late in (False, True):
                    with self.subTest(layout=layout, split=split, late=late):
                        chunks = [data[i:i+split] for i in range(0, len(data), split)]
                        items = packets(layout, chunks, late_start=late)
                        complete, expected, commands = reference(layout, items)
                        self.assertTrue(complete)
                        stats, pixels, source, sent, sizes = self.native(layout, items)
                        self.assertEqual((stats[0], stats[2], stats[3], stats[4], stats[5]), (3, 0, 0, 3, 2))
                        self.assertEqual((pixels, source, sent, sizes), (expected, data, b''.join(commands), list(map(len, commands))))

    def test_rejected_settings_rows_format_and_event_order(self):
        cases = []
        missing = packets(1, [b'abcXdef'])
        cases.append(missing)
        changed = packets(1, [b'abcXdefY'])
        changed[3] = frame(9, desired(1).with_words({12: 300}).to_wire())
        cases.append(changed)
        wrong_format = packets(1, [b'abcXdefY'])
        wrong_format[6] = frame(5, ImageDataHeader((10, 99, 77, 1, 3, 4)).to_wire()+b'abcXdefY')
        cases.append(wrong_format)
        wrong_order = packets(1, [b'abcXdefY'])
        wrong_order[4] = frame(14)
        cases.append(wrong_order)
        rejected = packets(1, [b'abcXdefY'])
        rejected[1] = frame(7, status=1)
        cases.append(rejected)
        for index, items in enumerate(cases):
            with self.subTest(case=index):
                complete, _, _ = reference(1, items)
                self.assertFalse(complete)
                stats, _, _, _, _ = self.native(1, items)
                self.assertEqual(stats[0], 5)
                self.assertEqual(stats[2], 2)

    def test_cancel_accepts_ack_or_abort_before_release(self):
        base = packets(1, [b'abcXdefY'])
        for reply in (3, 4):
            with self.subTest(reply=reply):
                items = base[:7]+[frame(reply), frame(1)]
                complete, expected, commands = reference(1, items, cancel_before=6)
                self.assertTrue(complete)
                stats, pixels, source, sent, sizes = self.native(1, items, cancel_before=6)
                self.assertEqual((stats[0], stats[2], stats[3]), (4, 0, 0))
                self.assertEqual((pixels, source, expected), (b'', b'', b''))
                self.assertEqual((sent, sizes), (b''.join(commands), list(map(len, commands))))


if __name__ == '__main__':
    unittest.main()
