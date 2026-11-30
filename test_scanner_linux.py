"""Python/channel integration against OUR compiled C and fake USB symbols."""
import ctypes as C
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock,patch

from driver_reimplementation.scanner_linux import Library,LinuxBackend
from driver_reimplementation.scanner_capture_run import run as capture
from driver_reimplementation.scanner_configure import run as configure
from driver_reimplementation.scanner_settings import ScanRect
from driver_reimplementation.scanner_transport import BoundedChannel,Policy
from driver_reimplementation.scanner_wire import Frame,WireHeader
from test_scanner_capture import settings

ROOT=Path(__file__).resolve().parent


class NativeBinding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory=tempfile.TemporaryDirectory(prefix='m1136-scan-binding-')
        cls.addClassCleanup(cls.directory.cleanup)
        cls.path=Path(cls.directory.name)/'backend.so'
        headers=ROOT/'analysis/reference-source/libusb-1.0.26/libusb'
        if not (headers/'libusb.h').is_file():headers=Path('/usr/include/libusb-1.0')
        command=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DSU_OFFLINE_TEST','-fPIC','-shared',
            '-I'+str(ROOT/'driver_reimplementation/native'),'-I'+str(headers),
            str(ROOT/'driver_reimplementation/native/scanner_usb_linux.c'),str(ROOT/'test_scanner_usb_linux.c'),'-o',str(cls.path)]
        r=subprocess.run(command,capture_output=True,timeout=45)
        if r.returncode:raise AssertionError(r.stderr.decode(errors='replace'))
        cls.path.chmod(0o500);cls.pin=hashlib.sha256(cls.path.read_bytes()).hexdigest()
        cls.library=Library(cls.path,cls.pin)
        cls.library.api.su_fake_scenario.argtypes=[C.c_int];cls.library.api.su_fake_scenario.restype=None
        cls.library.api.su_fake_input.argtypes=[C.c_void_p,C.c_int];cls.library.api.su_fake_input.restype=None

    def setUp(self):
        self.library.api.su_fake_scenario(0);self.library.api.su_fake_input(C.c_char_p(b''),0)
        self.backend=LinuxBackend(self.library,4);self.handle=self.backend.claim(5000).handle
        self.addCleanup(self.finish)

    def finish(self):
        if not self.backend.closed:self.backend.close(self.handle,5000)

    def test_coalesced_header_payload_reaches_existing_channel_and_codec(self):
        frame=Frame(WireHeader((0x41535001,6,0,0,0,100,0,0)),bytes(range(100)))
        data=frame.to_wire();self.library.api.su_fake_input(C.c_char_p(data),len(data))
        # The channel owns its own claim, so use a fresh backend after closing
        # this fixture's one. All 132 native bytes must survive a 32-byte read.
        self.backend.close(self.handle,5000)
        backend=LinuxBackend(self.library,4)
        channel=BoundedChannel(backend,lambda:0,policy=Policy(chunk=32))
        channel.claim(10000)
        got=channel.read_frame(10000)
        self.assertEqual(got,frame);self.assertEqual(len([e for e in backend.history if e.operation=='read']),1)
        self.assertFalse(backend.retained_spill);channel.close(10000)

    def test_buffered_input_prevents_out_and_retains_original_bytes(self):
        self.assertEqual(len(self.backend.read(self.handle,32,5000).data),32)
        self.assertEqual(len(self.backend.retained_spill),100)
        result=self.backend.write(self.handle,b'X',5000)
        self.assertEqual(result.count,0);self.assertEqual(result.error,'pending-input-before-write')
        self.assertEqual([e.operation for e in self.backend.history],['open','read'])
        self.assertEqual(len(self.backend.history[-1].data),132)

    def test_extra_bytes_after_settings_block_both_scan_and_configuration(self):
        template = settings().to_wire()
        reply = Frame(WireHeader((0x41535001,6,0,0,0,100,0,0)), template).to_wire()
        tail = Frame(WireHeader((0x41535001,2,0,0,0,0,0,0)), b'').to_wire()
        incoming = reply + tail
        self.backend.close(self.handle,5000)
        for run in (capture, configure):
            with self.subTest(runner=run.__module__), tempfile.TemporaryDirectory() as directory:
                self.library.api.su_fake_input(C.c_char_p(incoming),len(incoming))
                backend = LinuxBackend(self.library,4)
                factory = Mock(side_effect=[backend])
                output = Path(directory) / 'result'
                receipt = run(output, template, ScanRect(0,0,100,100), factory, clock=lambda:0)
                factory.assert_called_once_with()
                self.assertEqual(receipt['result'], 'scan-not-completed')
                self.assertEqual(receipt['reason'], 'Unexpected bytes after settings reply')
                self.assertTrue(receipt['local_closed'] and receipt['query_local_closed'])
                self.assertFalse(receipt['protocol_complete'] or receipt['scan_may_have_started'] or receipt['native_pending'])
                self.assertEqual(receipt['protocol_ownership'], 'none')
                self.assertEqual((output/'query-reply.bin').read_bytes(), reply)
                self.assertEqual((output/'query-native-000002.bin').read_bytes(), incoming)
                events = [json.loads(line) for line in (output/'events.jsonl').read_bytes().splitlines()]
                records = [entry for entry in events if entry['event'] == 'native-return']
                self.assertEqual([(entry['context'], entry['index'], entry['operation']) for entry in records],
                                 [('query', 0, 'open'), ('query', 1, 'write'),
                                  ('query', 2, 'read'), ('query', 3, 'close')])
                if run is capture:
                    self.assertEqual(backend.history, ())
                self.assertEqual([entry['bytes'] for entry in events if entry['event']=='unexpected-settings-tail'], [len(tail)])
                self.assertFalse(any(entry['event']=='command-intent' for entry in events))

    def test_large_read_uses_one_usbfs_bulk_block(self):
        native_read=self.library.api.su_read
        with patch.object(self.library.api,'su_read',wraps=native_read) as observed:
            result=self.backend.read(self.handle,55440,90000)
        self.assertEqual(observed.call_args.args[2],16*1024)
        self.assertEqual(observed.call_args.args[3],30000)
        self.assertEqual(len(result.data),132)
        self.assertIsNone(result.error)
        self.finish()
        with patch.object(self.library.api,'su_read_first_image',None), self.assertRaisesRegex(ValueError,'first-image'):
            LinuxBackend(self.library,4,first_image_ms=90000)
        backend=LinuxBackend(self.library,4,first_image_ms=90000)
        handle=backend.claim(5000).handle
        with patch.object(backend,'_first_image_read',wraps=backend._first_image_read) as observed:
            try:
                self.assertEqual(len(backend.read(handle,55440,45000).data),132)
                self.assertEqual(observed.call_args.args[2:4],(16*1024,45000))
            finally:
                backend.close(handle,5000)

    def test_timeout_count_is_preserved_and_write_is_not_resumed(self):
        self.library.api.su_fake_scenario(22)
        result=self.backend.write(self.handle,bytes(32),5000)
        self.assertEqual(result.count,17);self.assertIsNotNone(result.error)
        with self.assertRaises(RuntimeError):self.backend.write(self.handle,bytes(15),5000)
        self.assertEqual(len([e for e in self.backend.history if e.operation=='write']),1)

    def test_discarding_saved_evidence_keeps_unconsumed_input(self):
        first = self.backend.read(self.handle,32,5000)
        saved = self.backend.history
        self.backend.discard_history(len(saved))
        self.assertEqual(self.backend.history, ())
        self.assertEqual(saved[-1].data[:32], first.data)
        self.assertEqual(self.backend.read(self.handle,100,5000).data, saved[-1].data[32:])
        self.assertEqual(self.backend.history, ())
        with self.assertRaises(ValueError):
            self.backend.discard_history(1)

    def test_discard_does_not_reset_native_byte_or_call_budgets(self):
        self.finish()
        for byte_budget, max_calls, call_budget in ((512, 65536, None), (65536, 2, None), (65536, 65536, 2)):
            with self.subTest(byte_budget=byte_budget, max_calls=max_calls, call_budget=call_budget), \
                 patch('driver_reimplementation.scanner_linux.MAX_CALLS', max_calls):
                backend = LinuxBackend(self.library,4,byte_budget=byte_budget,call_budget=call_budget)
                handle = backend.claim(5000).handle
                try:
                    self.assertEqual(len(backend.read(handle,132,5000).data),132)
                    backend.discard_history(2)
                    self.assertEqual(backend.read(handle,132,5000).error,'native-evidence-budget')
                finally:
                    self.assertTrue(backend.close(handle,5000).released)

    def test_unknown_error_count_is_not_exposed_as_known(self):
        self.library.api.su_fake_scenario(24)
        result=self.backend.write(self.handle,bytes(32),5000)
        self.assertIsNone(result.count);self.assertIsNotNone(result.error)
        self.assertEqual(self.backend.history[-1].native['raw_count'],17)

    def test_library_hash_and_native_close_are_not_implicitly_retried(self):
        with self.assertRaises(ValueError):Library(self.path,'0'*64)
        result=self.backend.close(self.handle,5000);self.assertTrue(result.released)
        with self.assertRaises(ValueError):self.backend.close(self.handle,5000)
        self.assertEqual([e.operation for e in self.backend.history],['open','close'])

    def test_unobserved_native_return_retains_buffers_and_refuses_close(self):
        # Own process so the deliberately unresolved fake context is retained
        # until that process exits, without contaminating another model case.
        code='''
from driver_reimplementation.scanner_linux import Library,LinuxBackend
import sys
library=Library(sys.argv[1],sys.argv[2]);backend=LinuxBackend(library,4);handle=backend.claim(5000).handle
original=library.api.su_read
def lost(*args):
 original(*args)
 raise KeyboardInterrupt()
library.api.su_read=lost
try:backend.read(handle,32,5000)
except KeyboardInterrupt:pass
else:raise AssertionError('missing interrupt')
assert backend.possibly_inflight
try:backend.close(handle,5000)
except RuntimeError:pass
else:raise AssertionError('unsafe close')
assert backend.possibly_inflight
'''
        r=subprocess.run([sys.executable,'-B','-c',code,str(self.path),self.pin],cwd=ROOT,capture_output=True,timeout=30)
        self.assertEqual(r.returncode,0,r.stderr.decode(errors='replace'))


if __name__=='__main__':unittest.main()
