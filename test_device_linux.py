"""Exercise profile selection and evidence across the real ctypes boundary."""
import ctypes as C
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from driver_reimplementation.device_linux import DeviceLibrary,DeviceBackend

ROOT=Path(__file__).resolve().parent


def build_fake_library(path):
    headers=ROOT/'analysis/reference-source/libusb-1.0.26/libusb'
    if not (headers/'libusb.h').is_file():headers=Path('/usr/include/libusb-1.0')
    command=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DDU_OFFLINE_TEST','-fPIC','-shared',
        '-I'+str(ROOT/'driver_reimplementation/native'),'-I'+str(headers),
        str(ROOT/'driver_reimplementation/native/device_usb_linux.c'),str(ROOT/'test_device_usb_linux.c'),'-o',str(path)]
    result=subprocess.run(command,capture_output=True,timeout=45)
    if result.returncode:raise AssertionError(result.stderr.decode(errors='replace'))
    path.chmod(0o500)
    library=DeviceLibrary(path,hashlib.sha256(path.read_bytes()).hexdigest())
    for name,args in (('du_fake_scenario',[C.c_int]),('du_fake_channel',[C.c_uint]),('du_fake_input',[C.c_void_p,C.c_int])):
        function=getattr(library.api,name);function.argtypes=args;function.restype=None
    return library


class Binding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory=tempfile.TemporaryDirectory(prefix='m1136-device-binding-')
        cls.addClassCleanup(cls.directory.cleanup)
        cls.path=Path(cls.directory.name)/'backend.so'
        cls.library=build_fake_library(cls.path)

    def open(self,channel):
        self.library.api.du_fake_scenario(0);self.library.api.du_fake_channel(channel)
        backend=DeviceBackend(self.library,4,channel);handle=backend.claim(5000).handle
        self.addCleanup(lambda:None if backend.closed else backend.close(handle,5000))
        return backend,handle

    def test_all_three_channels_retain_one_native_read_when_split_logically(self):
        for channel in range(3):
            with self.subTest(channel=channel):
                backend,handle=self.open(channel);data=bytes(range(132))
                self.library.api.du_fake_input(C.c_char_p(data),len(data))
                self.assertEqual(backend.read(handle,32,5000).data,data[:32])
                self.assertEqual(backend.read(handle,100,5000).data,data[32:])
                self.assertEqual([e.data for e in backend.history if e.operation=='read'],[data])
                self.assertTrue(backend.close(handle,5000).released)

    def test_partial_timeout_is_preserved_and_never_resubmitted(self):
        backend,handle=self.open(0);self.library.api.du_fake_scenario(22)
        result=backend.write(handle,b'X'*32,5000)
        self.assertEqual(result.count,17);self.assertIsNotNone(result.error)
        with self.assertRaises(RuntimeError):backend.write(handle,b'X'*15,5000)
        self.assertEqual(len([e for e in backend.history if e.operation=='write']),1)

    def test_unknown_count_and_buffered_input_block_following_write(self):
        backend,handle=self.open(1)
        self.assertEqual(len(backend.read(handle,32,5000).data),32)
        self.assertEqual(backend.write(handle,b'X',5000).error,'pending-input-before-write')
        self.assertEqual([e.operation for e in backend.history],['open','read'])
        backend.close(handle,5000)
        backend,handle=self.open(1);self.library.api.du_fake_scenario(24)
        result=backend.write(handle,b'X'*32,5000)
        self.assertIsNone(result.count);self.assertIsNotNone(result.error)
        self.assertEqual(backend.history[-1].native['raw_count'],17)

    def test_profile_argument_and_hash_reject_before_open(self):
        with self.assertRaises(ValueError):DeviceBackend(self.library,4,3)
        with self.assertRaises(ValueError):DeviceBackend(self.library,4,True)
        with self.assertRaises(ValueError):DeviceLibrary(self.path,'0'*64)

    def test_failed_claim_distinguishes_verified_release_from_cleanup_error(self):
        self.library.api.du_fake_channel(0)
        for scenario, released, claimed in ((12, True, 0), (20, True, 1), (41, False, 1)):
            with self.subTest(scenario=scenario):
                self.library.api.du_fake_scenario(scenario)
                backend=DeviceBackend(self.library,4,0)
                result=backend.claim(5000)
                self.assertIs(result.acquired,False)
                self.assertTrue(result.error and backend.closed and not backend.possibly_inflight)
                self.assertEqual(backend.history[-1].native['claimed'],claimed)
                self.assertIs(backend.failed_claim_released,released)

    def test_cups_claim_failure_requires_restoring_detached_driver(self):
        self.library.api.du_fake_channel(0)
        for scenario, restored in ((53, True), (55, False)):
            with self.subTest(scenario=scenario):
                self.library.api.du_fake_scenario(scenario)
                backend = DeviceBackend(self.library, 4, 0, cups_print=True)
                result = backend.claim(5000)
                self.assertFalse(result.acquired)
                self.assertTrue(result.error and backend.closed)
                self.assertEqual(backend.history[-1].native['claimed'], 0)
                self.assertIs(backend.failed_claim_released, restored)

    def test_released_open_error_requires_native_error_and_verified_cleanup(self):
        self.library.api.du_fake_channel(0)
        for scenario, expected in ((4, None), (12, -6), (43, -4), (53, -6), (55, None)):
            with self.subTest(scenario=scenario):
                self.library.api.du_fake_scenario(scenario)
                backend = DeviceBackend(self.library, 4, 0, cups_print=True)
                self.assertFalse(backend.claim(5000).acquired)
                self.assertEqual(backend.released_open_error, expected)


if __name__=='__main__':unittest.main()
