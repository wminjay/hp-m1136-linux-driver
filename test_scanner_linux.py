"""Python/channel integration against OUR compiled C and fake USB symbols."""
import ctypes as C
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from driver_reimplementation.scanner_linux import Library,LinuxBackend
from driver_reimplementation.scanner_transport import BoundedChannel,Policy
from driver_reimplementation.scanner_wire import Frame,WireHeader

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

    def test_large_read_uses_one_usbfs_bulk_block(self):
        native_read=self.library.api.su_read
        with patch.object(self.library.api,'su_read',wraps=native_read) as observed:
            result=self.backend.read(self.handle,55440,5000)
        self.assertEqual(observed.call_args.args[2],16*1024)
        self.assertEqual(len(result.data),132)
        self.assertIsNone(result.error)

    def test_timeout_count_is_preserved_and_write_is_not_resumed(self):
        self.library.api.su_fake_scenario(22)
        result=self.backend.write(self.handle,bytes(32),5000)
        self.assertEqual(result.count,17);self.assertIsNotNone(result.error)
        with self.assertRaises(RuntimeError):self.backend.write(self.handle,bytes(15),5000)
        self.assertEqual(len([e for e in self.backend.history if e.operation=='write']),1)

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
