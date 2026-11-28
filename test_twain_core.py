"""Compile and execute actual native TWAIN code with synthetic snapshot owners."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parent


class Native(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-twain-') as td:
            binary=Path(td)/'test';source=ROOT/'driver_reimplementation/native'
            args=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-I'+str(source),*flags,
                str(source/'twain_core.c'),str(source/'twain_scan_settings.c'),str(source/'twain_dib.c'),str(source/'twain_file.c'),str(ROOT/'test_twain_core.c'),'-o',str(binary)]
            r=subprocess.run(args,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode(errors='replace'))
            r=subprocess.run([str(binary)],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode(errors='replace'))
            self.assertEqual(r.stdout,b'12 native TWAIN groups passed; synthetic snapshots only\n');self.assertFalse(r.stderr)
    def test_optimized(self):self.check(['-O2'])
    def test_asan_ubsan(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])


if __name__=='__main__':unittest.main()
