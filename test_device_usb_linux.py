"""Native SCAN lifecycle/count tests. Every USB symbol is a link-time fake."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parent


class DeviceLinux(unittest.TestCase):
    def run_profile(self,flags):
        cc=shutil.which('cc')
        self.assertIsNotNone(cc)
        with tempfile.TemporaryDirectory(prefix='m1136-scan-fake-') as directory:
            executable=Path(directory)/'fake'
            command=[cc,'-std=c11','-Wall','-Wextra','-Werror','-DDU_OFFLINE_TEST',
                '-I'+str(ROOT/'driver_reimplementation/native'),
                '-I'+str(ROOT/'analysis/reference-source/libusb-1.0.26/libusb'),*flags,
                str(ROOT/'driver_reimplementation/native/device_usb_linux.c'),
                str(ROOT/'test_device_usb_linux.c'),'-o',str(executable)]
            r=subprocess.run(command,capture_output=True,timeout=45)
            self.assertEqual(r.returncode,0,r.stderr.decode(errors='replace'))
            r=subprocess.run([str(executable)],capture_output=True,timeout=30)
            self.assertEqual(r.returncode,0,r.stderr.decode(errors='replace'))
            self.assertEqual(r.stdout,b'123 fixed-profile USB and 7 CUPS usblp scenarios passed; fake USB only\n')
            self.assertFalse(r.stderr)

    def test_optimized_lifecycle_identity_and_transfer_faults(self):
        self.run_profile(['-O2'])

    def test_address_and_undefined_behavior_sanitizers(self):
        self.run_profile(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])


if __name__=='__main__':unittest.main()
