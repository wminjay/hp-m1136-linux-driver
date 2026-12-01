"""Bounded, device-free replay of a tall padded 1200 dpi Gray8 scan."""
import hashlib
import json
import os
from pathlib import Path
import random
import struct
from tempfile import TemporaryDirectory, TemporaryFile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from driver_reimplementation import scanner_capture_profile as profiles
from driver_reimplementation.scanner_capture import SinglePageCapture
from driver_reimplementation.scanner_capture_run import plan, run
from driver_reimplementation.scanner_settings import ScanJobSettings, ScanRect
from driver_reimplementation.scanner_transport import ReadResult
from driver_reimplementation.scanner_transport_simulation import ManualClock
from driver_reimplementation.scanner_wire import ImageDataHeader
from test_scan_capture_verify import RecordedBackend
from test_scanner_capture import frame, stream
from tools import scan_capture_package as package, scan_capture_verify as verify

STRIP = profiles.GRAY_1200_STRIP
RECT = ScanRect(*STRIP.rect)
TEMPLATE = struct.pack('>25I', 24,6,6,600,1,1,1,1,0,0,8,0,0,0,0,2,0,0,1100,850,0,0,1500,850,1)
WIDTH, ROWS, STRIDE = 1200, 14028, 1536
FRAGMENT = 65009
PGM_HEADER = f'P5\n{WIDTH} {ROWS}\n255\n'.encode()


def requested_settings():
    words = bytearray(TEMPLATE)
    for offset, value in {0x0c:1200, 0x3c:6, 0x40:0, 0x44:750, 0x48:1169, 0x4c:850, 0x60:0}.items():
        struct.pack_into('>I', words, offset, value)
    return bytes(words)


def model_frames(wire, requested):
    """Write bounded frame fragments and hash generated pixels independently."""
    controls = stream(())
    controls[3] = frame(9, requested)
    for event in controls[:6]:
        wire.write(event.to_wire())
    pattern = random.Random(1200)
    expected = hashlib.sha256(PGM_HEADER)
    image = ImageDataHeader((6, 99, 77, 1, WIDTH, STRIDE)).to_wire()
    pending = bytearray()
    for _ in range(ROWS):
        row = pattern.randbytes(STRIDE)
        expected.update(row[:WIDTH])
        pending.extend(row)
        if len(pending) >= FRAGMENT:
            wire.write(frame(5, image + pending[:FRAGMENT]).to_wire())
            del pending[:FRAGMENT]
    if pending:
        wire.write(frame(5, image + pending).to_wire())
    for event in controls[6:]:
        wire.write(event.to_wire())
    wire.seek(0)
    return expected.hexdigest()


class FileBackedCapture(RecordedBackend):
    """Model native 512-byte rounding and retained spill without a page buffer."""
    def __init__(self, clock, source, *, profile=STRIP):
        super().__init__(clock)
        self.source = source
        self.profile = profile
        size = source.seek(0, os.SEEK_END)
        source.seek(0)
        self.readable = 0
        self.reply_ends = iter((32, 64, size - 32, size))
        self.reserved = 0
        self.calls = 0
        self.spill = b''

    def record(self, operation, count=-1, data=b''):
        self.calls += 1
        if self.calls > self.profile.native_calls + 1:
            raise AssertionError('Modeled native call budget exceeded')
        super().record(operation, count, data)

    def reserve(self, amount):
        self.reserved += amount
        if self.reserved > self.profile.native_bytes:
            raise AssertionError('Modeled native reservation exceeded')

    def write(self, handle, data, timeout_ms):
        if self.spill or self.source.tell() != self.readable:
            raise AssertionError('Modeled reply remained before command write')
        self.reserve(len(data))
        result = super().write(handle, data, timeout_ms)
        if len(data) == 100 or struct.unpack_from('>I', data, 4)[0] != 7:
            self.readable = next(self.reply_ends)
        return result

    def read(self, handle, size, timeout_ms):
        if handle is not self.handle:
            raise AssertionError('Wrong modeled capture handle')
        if self.spill:
            data, self.spill = self.spill[:size], self.spill[size:]
            return ReadResult(data)
        capacity = min(((size + 511) // 512) * 512, 16 * 1024)
        self.reserve(capacity)
        self.clock.value += min(timeout_ms,160)
        if timeout_ms < 160:
            return ReadResult(b'',error='modeled native deadline')
        received = self.source.read(min(capacity, self.readable - self.source.tell()))
        self.record('read', len(received), received)
        data, self.spill = received[:size], received[size:]
        return ReadResult(data, eof=not received)

    @property
    def retained_spill(self):
        return self.spill

    def discard_history(self, count):
        del self.history[:count]


def model_capture(output, clock, authorize_start):
    query = RecordedBackend(clock, incoming=frame(6, TEMPLATE).to_wire())
    with TemporaryFile(dir=output.parent) as wire:
        expected = model_frames(wire, requested_settings())
        capture = FileBackedCapture(clock, wire)
        result = run(output, TEMPLATE, RECT, lambda: query, clock=clock, mode='Gray8', dpi=1200,
                     profile=STRIP.capture, authorize_start=authorize_start,
                     capture_backend_factory=lambda: capture)
    return result, expected, capture


class Gray1200Strip(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.parent = Path(temporary.name)
        self.output = self.parent / 'capture'
        self.clock = ManualClock()

    def plan(self):
        return plan(TEMPLATE, RECT, mode='Gray8', dpi=1200, profile=STRIP.capture)

    def assess(self, result, prepared):
        return verify.verify_evidence(self.output, result, prepared,
                                      expected_ids=(os.geteuid(), os.getegid()))

    def test_padded_nominal_scan_and_independent_receipt(self):
        authorization = Mock()
        prepared = self.plan()
        requested = requested_settings()
        self.assertEqual(hashlib.sha256(requested).hexdigest(), STRIP.set_sha256)
        result, expected, capture = model_capture(self.output, self.clock, authorization)
        authorization.assert_called_once_with()
        self.assertFalse(capture.spill)
        result_summary = result['rows']
        self.assertEqual((result['width'],result['height']), (WIDTH,ROWS))
        self.assertEqual(result_summary['pixel_bytes'], WIDTH*ROWS)
        self.assertEqual(result_summary['padding_bytes'], (STRIDE-WIDTH)*ROWS)
        self.assertGreater(WIDTH*ROWS,16*profiles.MIB)
        self.assertEqual(result['pgm_sha256'],expected)
        path=self.output/'image.pgm'
        with path.open('rb') as stored:
            self.assertEqual(hashlib.file_digest(stored,'sha256').hexdigest(),expected)
        checked=self.assess(result,prepared)
        self.assertEqual(checked['classification'],'known-scan-normal')
        self.assertEqual(checked['pgm_sha256'],expected)
        self.assertEqual(checked['height'],ROWS)
        self.assertFalse(checked['physical_roi_verified'])
        self.assertEqual(result['protocol_ownership'],'none')
        self.assertTrue(result['local_closed'] and result['query_local_closed'])
        self.assertGreater(self.clock.value,180_000)
        self.assertLess(self.clock.value,STRIP.total_ms)
        inventory=json.loads((self.output/'manifest.json').read_bytes())
        archived_bytes=sum(item['bytes'] for item in inventory['files'].values())
        print(f'{WIDTH}×{ROWS}, {WIDTH*ROWS} pixels, {STRIDE*ROWS} source bytes, '
              f'{checked["file_count"]} files/{archived_bytes} archived bytes, {capture.calls} calls, '
              f'{capture.reserved} reserved bytes, {self.clock.value} ms modeled, {expected}')

        # Reseal a truncated raster so file hashes alone cannot hide a lost row.
        size=path.stat().st_size-WIDTH
        with path.open('r+b') as stored:
            stored.truncate(size)
            digest=hashlib.file_digest(stored,'sha256').hexdigest()
        archived_result=self.output/'result.json'
        internal=json.loads(archived_result.read_bytes())
        internal['pgm_sha256']=digest
        data=package.encoded(internal)
        archived_result.write_bytes(data)
        manifest_path=self.output/'manifest.json'
        inventory=json.loads(manifest_path.read_bytes())
        inventory['files']['image.pgm']=dict(bytes=size,sha256=digest)
        inventory['files']['result.json']=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        modified=package.encoded(inventory)
        manifest_path.write_bytes(modified)
        external=dict(result,pgm_sha256=digest,manifest_sha256=hashlib.sha256(modified).hexdigest())
        with self.assertRaisesRegex(ValueError,'lossless PGM pixels'):
            self.assess(external,prepared)

    def test_only_exact_model_profile_accepts_the_extended_region_and_sinks(self):
        for profile,mode,dpi,rect in (
            (None, 'Gray8', 1200, RECT),
            (profiles.CAPTURE_1200, 'Gray8', 1200, RECT),
            (profiles.GRAY_NAME, 'Gray8', 1200, RECT),
            (STRIP.capture, 'RGB8', 1200, RECT),
            (STRIP.capture, 'Gray8', 600, RECT),
            (STRIP.capture, 'Gray8', 1200, ScanRect(0, 749, 1169, 850)),
        ):
            with self.subTest(profile=profile,mode=mode,dpi=dpi,rect=rect),self.assertRaises(ValueError):
                plan(TEMPLATE,rect,mode=mode,dpi=dpi,profile=profile)
        self.assertNotIn(STRIP.capture,profiles.CAPTURES_1200)
        self.assertIs(profiles.CONFIGURATIONS_1200[STRIP.configuration],STRIP)
        with self.assertRaisesRegex(ValueError,'requires spooled frames and pixels'):
            SinglePageCapture(ScanJobSettings.from_wire(requested_settings()),None,self.clock,profile=STRIP.capture)
        factory=Mock()
        with self.assertRaisesRegex(ValueError,'independent configuration receipt'):
            run(self.output,TEMPLATE,RECT,factory,clock=self.clock,mode='Gray8',dpi=1200,profile=STRIP.capture)
        factory.assert_not_called()

    def test_free_bytes_inodes_and_block_overhead_checked_before_open(self):
        factory=Mock()
        for frsize,bavail,favail in ((4096,40959,8600),(4096,40960,8599),(65536,2560,8600)):
            info=SimpleNamespace(f_frsize=frsize,f_bavail=bavail,f_favail=favail)
            with (self.subTest(info=info),patch.object(profiles.os,'fstatvfs',return_value=info),
                  self.assertRaisesRegex(OSError,'space or inodes')):
                run(self.output,TEMPLATE,RECT,factory,clock=self.clock,mode='Gray8',dpi=1200,
                    profile=STRIP.capture,authorize_start=lambda:None)
        factory.assert_not_called()
        self.assertFalse(self.output.exists())


if __name__=='__main__':
    unittest.main()
