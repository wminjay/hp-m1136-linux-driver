"""SANE worker frame and receipt tests with a synthetic scan provider."""
import hashlib
from io import BytesIO
import os
from pathlib import Path
import signal
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from driver_reimplementation.scanner_capture_profile import GRAY_1200_STRIP, RGB_1200_STRIP
from driver_reimplementation.usb_lease import UsbUnavailable
from test_scanner_capture import settings
from tools import scan_sane_worker as worker


class SaneWorkerTest(unittest.TestCase):
    def test_strip_profiles_are_excluded_from_the_live_worker_command(self):
        for stripe in (GRAY_1200_STRIP, RGB_1200_STRIP):
            argv = [stripe.mode, '1200', *map(str, stripe.rect), '--profile', stripe.capture,
                    '--library', '/pinned.so', '--library-sha256', '0'*64, '--device-lock', '/lease']
            with self.subTest(profile=stripe.capture), patch.object(worker, 'configured_pin') as configured, \
                    patch('sys.stderr'), self.assertRaises(SystemExit) as stopped:
                worker.main(argv)
            self.assertEqual(stopped.exception.code, 2)
            configured.assert_not_called()

    def test_frame_contains_exact_pixels_and_matching_dimensions(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for mode, extension, magic, components in (('Gray8', 'pgm', 'P5', 1), ('RGB8', 'ppm', 'P6', 3)):
                with self.subTest(mode=mode):
                    pixels = bytes(range(6 * components))
                    pnm = f'{magic}\n3 2\n255\n'.encode() + pixels
                    path = root / f'image.{extension}'
                    path.write_bytes(pnm)
                    receipt = {'width': 3, 'height': 2, f'{extension}_sha256': hashlib.sha256(pnm).hexdigest()}
                    stream = BytesIO()
                    worker.send_pixels(root, receipt, mode, stream)
                    self.assertEqual(stream.getvalue(), struct.pack('>4sIII', b'M113', 3, 2, components) + pixels)
                    for changed in (pnm[:-1], pnm + b'x', pnm[:-1] + b'x'):
                        path.write_bytes(changed)
                        stream = BytesIO()
                        with self.assertRaisesRegex(OSError, 'differs from its receipt'):
                            worker.send_pixels(root, receipt, mode, stream)
                        self.assertEqual(stream.getvalue(), b'')

    def test_multi_block_images_are_verified_before_the_header_and_streamed_exactly(self):
        class RecordingStream(BytesIO):
            def __init__(self):
                super().__init__()
                self.sizes = []

            def write(self, data):
                self.sizes.append(len(data))
                return super().write(data)

        width, height = 513, 257
        for mode, extension, magic, components in (('Gray8', 'pgm', 'P5', 1), ('RGB8', 'ppm', 'P6', 3)):
            with self.subTest(mode=mode), TemporaryDirectory() as directory:
                root = Path(directory)
                pixel_bytes = width * height * components
                pixels = (bytes(range(256)) * ((pixel_bytes + 255) // 256))[:pixel_bytes]
                pnm = f'{magic}\n{width} {height}\n255\n'.encode('ascii') + pixels
                path = root / f'image.{extension}'
                path.write_bytes(pnm)
                receipt = dict(width=width, height=height, **{f'{extension}_sha256': hashlib.sha256(pnm).hexdigest()})
                stream = RecordingStream()
                worker.send_pixels(root, receipt, mode, stream)
                self.assertEqual(stream.getvalue(), struct.pack('>4sIII', b'M113', width, height, components) + pixels)
                full, tail = divmod(pixel_bytes, worker.PIXEL_BLOCK_BYTES)
                self.assertEqual(stream.sizes, [16, *([worker.PIXEL_BLOCK_BYTES] * full), tail])

                path.write_bytes(pnm[:-1] + bytes([pnm[-1] ^ 1]))
                stream = RecordingStream()
                with self.assertRaisesRegex(OSError, 'differs from its receipt'):
                    worker.send_pixels(root, receipt, mode, stream)
                self.assertEqual(stream.sizes, [])

    def test_pixels_changed_after_the_header_are_not_forwarded(self):
        width, height = 512, 256
        prefix = b'P5\n512 256\n255\n'
        pixels = b'A' * (width * height)
        pnm = prefix + pixels
        receipt = dict(width=width, height=height, pgm_sha256=hashlib.sha256(pnm).hexdigest())
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / 'image.pgm'
            path.write_bytes(pnm)

            class MutatingStream(BytesIO):
                def write(self, data):
                    if not self.tell():
                        with path.open('r+b') as file:
                            file.seek(len(prefix) + worker.PIXEL_BLOCK_BYTES)
                            file.write(b'B')
                    return super().write(data)

            stream = MutatingStream()
            with self.assertRaisesRegex(OSError, 'changed during delivery'):
                worker.send_pixels(root, receipt, 'Gray8', stream)
            self.assertEqual(stream.getvalue(), struct.pack('>4sIII', b'M113', width, height, 1)
                             + pixels[:worker.PIXEL_BLOCK_BYTES])

    def test_delivery_cancellation_before_header_writes_nothing(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            pnm = b'P5\n512 256\n255\n' + bytes(512 * 256)
            (root / 'image.pgm').write_bytes(pnm)
            receipt = dict(width=512, height=256, pgm_sha256=hashlib.sha256(pnm).hexdigest())
            output = BytesIO()
            stopped = Mock(side_effect=(False, False, True))
            with self.assertRaises(worker.DeliveryCancelled):
                worker.send_pixels(root, receipt, 'Gray8', output, stopped=stopped)
            self.assertEqual(output.getvalue(), b'')

    def test_term_during_delivery_exits_canceled_without_a_complete_frame(self):
        width, height = 512, 256
        pixels = bytes(width * height)
        pnm = b'P5\n512 256\n255\n' + pixels

        class TerminatingStream(BytesIO):
            def write(self, data):
                result = super().write(data)
                if result == worker.PIXEL_BLOCK_BYTES:
                    signal.raise_signal(signal.SIGTERM)
                return result

        def provider(output, *args, **kwargs):
            output.mkdir()
            (output / 'image.pgm').write_bytes(pnm)
            return dict(result='scan-complete-and-closed', width=width, height=height,
                        pgm_sha256=hashlib.sha256(pnm).hexdigest())

        def unexpected_term(*_):
            self.fail('Delivery used the preceding SIGTERM handler')

        preceding = signal.signal(signal.SIGTERM, unexpected_term)
        self.addCleanup(signal.signal, signal.SIGTERM, preceding)
        with TemporaryDirectory() as directory:
            root = Path(directory)
            stream = TerminatingStream()
            with patch.object(worker, 'STATE', root), patch.object(worker, 'MAINTENANCE_UID', os.geteuid()), \
                    patch.object(worker, 'configured_pin', return_value='1' * 64), \
                    patch.object(worker, 'read_template', return_value=settings().to_wire()), \
                    patch.object(worker, 'device_address', return_value=6), \
                    patch.object(worker, 'execute_capture', side_effect=provider) as capture, \
                    patch.object(worker, 'sys', SimpleNamespace(stdout=SimpleNamespace(buffer=stream))):
                self.assertEqual(worker.main(self.service_args()), worker.CANCEL)
            capture.assert_called_once()
            self.assertIs(signal.getsignal(signal.SIGTERM), unexpected_term)
            self.assertEqual(stream.getvalue(), struct.pack('>4sIII', b'M113', width, height, 1)
                             + pixels[:worker.PIXEL_BLOCK_BYTES])

    def test_worker_uses_existing_capture_and_maps_busy_cancel_and_failure(self):
        template = settings().to_wire()
        cases = [
            ({'result': 'scan-complete-and-closed'}, 0),
            ({'result': 'scan-cancelled-and-closed'}, worker.CANCEL),
            ({'result': 'scan-not-completed'}, worker.IO_ERROR),
            (UsbUnavailable('unresolved'), worker.BUSY),
            (worker.ScanWindowBusy('legacy scanner'), worker.BUSY),
        ]
        with TemporaryDirectory() as directory:
            root = Path(directory)
            argv = ['RGB8','300','20','10','70','110','--library','/pinned.so',
                    '--library-sha256','0'*64,'--device-lock','/lease']
            for outcome, expected in cases:
                def provider(output, *_args, **_kwargs):
                    if isinstance(outcome, Exception):
                        raise outcome
                    if expected != 0:
                        return outcome
                    output.mkdir()
                    pnm = b'P6\n3 2\n255\n' + bytes(range(18))
                    (output/'image.ppm').write_bytes(pnm)
                    return dict(outcome,width=3,height=2,ppm_sha256=hashlib.sha256(pnm).hexdigest())
                with self.subTest(outcome=outcome), patch.object(worker,'STATE',root), \
                        patch.object(worker,'MAINTENANCE_UID',os.geteuid()), \
                        patch.object(worker,'configured_pin',return_value='1'*64), \
                        patch.object(worker,'read_template',return_value=template), \
                        patch.object(worker,'device_address',return_value=6), \
                        patch.object(worker,'execute_capture',side_effect=provider) as capture, \
                        patch.object(worker,'sys',SimpleNamespace(stdout=SimpleNamespace(buffer=BytesIO()))):
                    self.assertEqual(worker.main(argv), expected)
                    args, kwargs = capture.call_args
                    self.assertEqual(args[1:2], (template,))
                    self.assertEqual((args[2].top,args[2].left,args[2].bottom,args[2].right), (20,10,70,110))
                    self.assertEqual((args[3],args[4],args[6]), (6,Path('/pinned.so'),Path('/lease')))
                    self.assertEqual(kwargs, {'mode':'RGB8','dpi':300,'admit':None,'profile':None})
                    output = struct.pack('>4sIII', b'M113', 3, 2, 3) + bytes(range(18)) if expected == 0 else b''
                    self.assertEqual(worker.sys.stdout.buffer.getvalue(), output)

    def test_network_account_is_bound_to_the_service_group_and_cgroup(self):
        with TemporaryDirectory() as directory:
            cgroup = Path(directory) / 'cgroup'
            check = Mock()
            with patch.object(worker,'CGROUP_FILE',cgroup), patch.object(worker,'require_pi_account',check), \
                    patch.object(worker.pwd,'getpwnam',return_value=SimpleNamespace(pw_uid=106,pw_gid=114)), \
                    patch.object(worker.os,'getgid',return_value=114), patch.object(worker.os,'getegid',return_value=114):
                cgroup.write_text('0::/system.slice/airsaned.service\n')
                with self.assertRaises(PermissionError):
                    worker.require_scan_service()
                cgroup.write_text(worker.SERVICE_CGROUP+'\n')
                worker.require_scan_service()
                check.assert_called_with(106)
                with patch.object(worker.os,'getegid',return_value=7), self.assertRaises(PermissionError):
                    worker.require_scan_service()

    def test_service_holds_legacy_boundary_inside_capture_path_without_creating_busy_directories(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(worker,'SERVICE_STATE',root), patch.object(worker,'MAINTENANCE_UID',-1), \
                    patch.object(worker,'require_scan_service'), patch.object(worker,'configured_pin',return_value='1'*64), \
                    patch.object(worker,'read_template',return_value=settings().to_wire()), \
                    patch.object(worker,'device_address',return_value=6), \
                    patch.object(worker,'execute_capture',side_effect=worker.ScanWindowBusy('legacy active')) as capture:
                self.assertEqual(worker.main(self.service_args()),worker.BUSY)
                self.assertIs(capture.call_args.kwargs['admit'],worker.admit_service)
                self.assertFalse(capture.call_args.args[0].exists())
                self.assertEqual(list(root.iterdir()),[])

    @staticmethod
    def service_args():
        return ['Gray8','150','0','0','100','100','--library','/pinned.so',
                '--library-sha256','0'*64,'--device-lock','/lease']
