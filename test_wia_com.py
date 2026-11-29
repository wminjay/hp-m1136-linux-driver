"""Actual COM core, Windows facade and WIA property adapter using synthetic APIs."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parent
STEMS=('wia_properties','wia_services_win32','wia_formats','wia_capabilities','wia_tree','wia_tree_win32','wia_init','wia_init_win32','wia_hardware','wia_hardware_win32','wia_acquire','wia_acquire_win32','wia_item_actions','wia_item_actions_win32','wia_com','wia_com_win32')


class Com(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-wia-com-') as temporary:
            native=ROOT/'driver_reimplementation/native';binary=Path(temporary)/'test'
            args=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-pthread','-DWA_TEST_API','-I'+str(native),*flags,
                  *[str(native/(stem+'.c')) for stem in STEMS],str(ROOT/'test_wia_com.c'),'-o',str(binary)]
            result=subprocess.run(args,capture_output=True,timeout=45)
            self.assertEqual(result.returncode,0,result.stderr.decode(errors='replace'))
            result=subprocess.run([str(binary)],capture_output=True,timeout=45)
            self.assertEqual(result.returncode,0,result.stderr.decode(errors='replace'))
            self.assertEqual(result.stdout,b'12 WIA hardware groups passed; registry, device port and event lifecycle; synthetic services only\n12 WIA initialization groups passed; root, flatbed, feeder, film, file and folder; synthetic services only\n12 WIA tree groups passed; 9 string faults; synthetic services only\n12 WIA capability groups passed; 25 allocation and 25 release faults; synthetic services only\n13 WIA format groups passed; synthetic services only\n13 WIA property groups passed; 198 requests; synthetic services only\n12 WIA COM groups passed; 33 method routes; 4000 concurrent reference cycles; synthetic services only\n')
            self.assertFalse(result.stderr)

    def test_optimized(self):self.check(['-O2'])
    def test_asan_ubsan(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])


if __name__=='__main__':unittest.main()
