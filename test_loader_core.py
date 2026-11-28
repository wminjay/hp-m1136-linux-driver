"""Compile/run the independent C callback fixture, including sanitizers."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parent


class Core(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-loader-c-') as directory:
            path=Path(directory)/'fixture';source=ROOT/'driver_reimplementation/native'
            command=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-I'+str(source),*flags,
                str(source/'loader_core.c'),str(ROOT/'test_loader_core.c'),'-o',str(path)]
            r=subprocess.run(command,capture_output=True,timeout=45)
            self.assertEqual(r.returncode,0,r.stderr.decode(errors='replace'))
            r=subprocess.run([str(path)],capture_output=True,timeout=30)
            self.assertEqual(r.returncode,0,r.stderr.decode(errors='replace'))
            self.assertEqual(r.stdout,b'358 native loader cases passed; synthetic callbacks only\n');self.assertFalse(r.stderr)
    def test_optimized(self):self.check(['-O2'])
    def test_asan_ubsan(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])


if __name__=='__main__':unittest.main()
