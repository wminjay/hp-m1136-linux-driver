"""Device-free replay of the wide, plane-padded RGB8 1200 dpi bottom strip."""
from contextlib import redirect_stderr
import hashlib
from io import StringIO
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
from driver_reimplementation.scanner_capture_run import plan, run
from driver_reimplementation.scanner_configure import plan as configure_plan
from driver_reimplementation.scanner_settings import ScanRect
from driver_reimplementation.scanner_transport_simulation import ManualClock
from driver_reimplementation.scanner_wire import ImageDataHeader
from test_scan_capture_gray1200_strip import FileBackedCapture, TEMPLATE
from test_scan_capture_verify import RecordedBackend
from test_scanner_capture import frame, stream
from tools import scan_capture_once, scan_capture_package as package, scan_capture_verify as verify

STRIP = profiles.RGB_1200_STRIP
RECT = ScanRect(*STRIP.rect)
WIDTH, ROWS, STRIDE = 10200, 1200, 11264
FRAGMENT = 65009
PPM_HEADER = f'P6\n{WIDTH} {ROWS}\n255\n'.encode()


def requested_settings():
    words = bytearray(TEMPLATE)
    for offset, value in {0x0c:1200, 0x3c:10, 0x40:1069, 0x44:0, 0x48:1169, 0x4c:850, 0x60:1}.items():
        struct.pack_into('>I', words, offset, value)
    return bytes(words)


def model_frames(wire, requested):
    controls = stream(())
    controls[3] = frame(9, requested)
    for event in controls[:6]:
        wire.write(event.to_wire())
    pattern = random.Random(1200)
    expected = hashlib.sha256(PPM_HEADER)
    image = ImageDataHeader((10, 99, 77, 1, WIDTH, STRIDE)).to_wire()
    raster = bytearray(WIDTH * 3)
    pending = bytearray()
    for _ in range(ROWS):
        blue, red, green = (pattern.randbytes(STRIDE) for _ in range(3))
        raster[0::3] = red[:WIDTH]
        raster[1::3] = green[:WIDTH]
        raster[2::3] = blue[:WIDTH]
        expected.update(raster)
        pending.extend(blue + red + green)
        if len(pending) >= FRAGMENT:
            wire.write(frame(5, image + pending[:FRAGMENT]).to_wire())
            del pending[:FRAGMENT]
    if pending:
        wire.write(frame(5, image + pending).to_wire())
    for event in controls[6:]:
        wire.write(event.to_wire())
    wire.seek(0)
    return expected.hexdigest()


def model_capture(output, clock, authorize_start):
    query = RecordedBackend(clock, incoming=frame(6, TEMPLATE).to_wire())
    with TemporaryFile(dir=output.parent) as wire:
        expected = model_frames(wire, requested_settings())
        capture = FileBackedCapture(clock, wire, profile=STRIP)
        result = run(output, TEMPLATE, RECT, lambda: query, clock=clock, mode='RGB8', dpi=1200,
                     profile=STRIP.capture, authorize_start=authorize_start,
                     capture_backend_factory=lambda: capture)
    return result, expected, capture


class RGB1200Strip(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.parent = Path(temporary.name)
        self.output = self.parent / 'capture'
        self.clock = ManualClock()

    def assess(self, result, prepared):
        return verify.verify_evidence(self.output, result, prepared,
                                      expected_ids=(os.geteuid(), os.getegid()))

    def test_padded_brg_planes_and_independent_ppm_receipt(self):
        prepared = plan(TEMPLATE, RECT, mode='RGB8', dpi=1200, profile=STRIP.capture)
        authorization = Mock()
        requested = requested_settings()
        self.assertEqual(hashlib.sha256(requested).hexdigest(), STRIP.set_sha256)
        result, expected, capture = model_capture(self.output, self.clock, authorization)

        authorization.assert_called_once_with()
        self.assertFalse(capture.spill)
        self.assertEqual((result['width'],result['height']), (WIDTH,ROWS))
        self.assertEqual(result['rows']['pixel_bytes'], WIDTH*ROWS*3)
        self.assertEqual(result['rows']['padding_bytes'], (STRIDE-WIDTH)*ROWS*3)
        self.assertGreater(WIDTH*3, 16*1024)
        self.assertGreater(WIDTH*ROWS*3, 32*profiles.MIB)
        self.assertEqual(result['ppm_sha256'],expected)
        self.assertEqual(result['protocol_ownership'],'none')
        self.assertTrue(result['local_closed'] and result['query_local_closed'])
        path=self.output/'image.ppm'
        with path.open('rb') as stored:
            self.assertEqual(stored.read(len(PPM_HEADER)),PPM_HEADER)
            stored.seek(0)
            self.assertEqual(hashlib.file_digest(stored,'sha256').hexdigest(),expected)
        checked=self.assess(result,prepared)
        self.assertEqual(checked['classification'],'known-scan-normal')
        self.assertEqual(checked['ppm_sha256'],expected)
        self.assertEqual((checked['width'],checked['height']),(WIDTH,ROWS))
        self.assertFalse(checked['physical_roi_verified'])
        self.assertGreater(self.clock.value,300_000)
        self.assertLess(self.clock.value,STRIP.total_ms)
        manifest_path=self.output/'manifest.json'
        inventory=json.loads(manifest_path.read_bytes())
        archived_bytes=sum(item['bytes'] for item in inventory['files'].values())
        print(f'{WIDTH}×{ROWS}, {WIDTH*ROWS*3} RGB bytes, {STRIDE*ROWS*3} padded source bytes, '
              f'{checked["file_count"]} files/{archived_bytes} archived bytes, {capture.calls} calls, '
              f'{capture.reserved} reserved bytes, {self.clock.value} ms modeled, {expected}')

        # Change the last blue sample and rebind the artifacts. The verifier
        # must compare it to the original B plane, even with matching hashes.
        with path.open('r+b') as stored:
            stored.seek(-1,os.SEEK_END)
            value=stored.read(1)
            stored.seek(-1,os.SEEK_END)
            stored.write(bytes([value[0]^1]))
            stored.seek(0)
            digest=hashlib.file_digest(stored,'sha256').hexdigest()
        archived_result=self.output/'result.json'
        internal=json.loads(archived_result.read_bytes())
        internal['ppm_sha256']=digest
        data=package.encoded(internal)
        archived_result.write_bytes(data)
        inventory['files']['image.ppm']['sha256']=digest
        inventory['files']['result.json']=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        modified=package.encoded(inventory)
        manifest_path.write_bytes(modified)
        external=dict(result,ppm_sha256=digest,manifest_sha256=hashlib.sha256(modified).hexdigest())
        with self.assertRaisesRegex(ValueError,'lossless PPM pixels'):
            self.assess(external,prepared)

    def test_exact_offline_scope_and_live_configure_rejection(self):
        for selected,mode,dpi,rect in (
            (None, 'RGB8', 1200, RECT),
            (profiles.RGB_1200.capture, 'RGB8', 1200, RECT),
            (profiles.GRAY_1200_STRIP.capture, 'RGB8', 1200, RECT),
            (STRIP.capture, 'Gray8', 1200, RECT),
            (STRIP.capture, 'RGB8', 600, RECT),
            (STRIP.capture, 'RGB8', 1200, ScanRect(1068,0,1169,850)),
        ):
            with self.subTest(profile=selected,mode=mode,dpi=dpi,rect=rect),self.assertRaises(ValueError):
                plan(TEMPLATE,rect,mode=mode,dpi=dpi,profile=selected)
        self.assertNotIn(STRIP.capture,profiles.CAPTURES_1200)
        with self.assertRaisesRegex(ValueError,'configuration-only profile'):
            configure_plan(TEMPLATE,RECT,profile=STRIP.capture)
        with self.assertRaisesRegex(ValueError,'Measure actual dimensions'):
            plan(TEMPLATE,RECT,expected_width=WIDTH,mode='RGB8',dpi=1200,profile=STRIP.capture)
        stderr=StringIO()
        with redirect_stderr(stderr), self.assertRaises(SystemExit) as status:
            scan_capture_once.main(['--template','absent','--template-sha256','0'*64,
                '--library','absent','--library-sha256','0'*64,'--address','4','--output',str(self.output),
                '--roi','1069','0','1169','850','--mode','RGB8','--dpi','1200','--profile',STRIP.capture])
        self.assertEqual(status.exception.code,2)
        self.assertIn('invalid choice',stderr.getvalue())

    def test_receipt_and_space_checks_precede_open(self):
        factory=Mock()
        kwargs=dict(clock=self.clock,mode='RGB8',dpi=1200,profile=STRIP.capture)
        with self.assertRaisesRegex(ValueError,'independent configuration receipt'):
            run(self.output,TEMPLATE,RECT,factory,**kwargs)
        for bavail,favail in ((61439,8600),(61440,8599)):
            info=SimpleNamespace(f_frsize=4096,f_bavail=bavail,f_favail=favail)
            with (self.subTest(info=info),patch.object(profiles.os,'fstatvfs',return_value=info),
                  self.assertRaisesRegex(OSError,'space or inodes')):
                run(self.output,TEMPLATE,RECT,factory,authorize_start=lambda:None,**kwargs)
        factory.assert_not_called()
        self.assertFalse(self.output.exists())


if __name__=='__main__':
    unittest.main()
