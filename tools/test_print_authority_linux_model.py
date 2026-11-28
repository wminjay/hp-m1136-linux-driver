"""Compile the original Linux authority with exclusively in-memory OS facts.

The 64-bit local host must refuse at its unchanged word-size guard. Full
positive/fault cases run only on a 32-bit Linux host; no Pi access is made by
this module. It neither creates root files nor links a USB transport.
"""
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import unittest

from driver_reimplementation import print_first_page_authority as wire

ROOT=Path(__file__).resolve().parents[1]
NATIVE=ROOT/'driver_reimplementation/native'


def payload():
    capsule=bytes(280);session=hashlib.sha256(b'isolated syscall model session').digest()
    scope=hashlib.sha256(b'NO AUTHORITY: test data only').digest()
    grant=wire.Grant(hashlib.sha256(capsule).digest(),hashlib.sha256(b'authority-model-image').digest(),session,scope,
        hashlib.sha256(b'11111111-2222-3333-4444-555555555555').digest(),3385,1000,22720552,10000,50000,45826,131774).encode()
    ready=wire.ready_packet(child_pid=3333,parent_pid=3385,registry_dev=45826,registry_ino=131774,capsule=capsule,session=session)
    packet=wire.admission_request(ready,grant_sha256=hashlib.sha256(grant).digest(),scope_sha256=scope)
    return grant+packet+(ROOT/'tools/fixtures/print-parent-d.stat').read_bytes()


class LinuxAuthorityModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory=tempfile.TemporaryDirectory();cls.addClassCleanup(directory.cleanup)
        cls.exe=Path(directory.name)/'authority-memory-model'
        result=subprocess.run(('/usr/bin/cc','-std=c11','-D_POSIX_C_SOURCE=200809L','-O1','-Wall','-Wextra','-Werror',
            '-I'+str(NATIVE),str(ROOT/'tools/test_print_authority_linux_model.c'),'-o',str(cls.exe)),
            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        if result.returncode:
            raise RuntimeError('authority model compilation failed: '+result.stderr.decode('ascii','replace'))

    def test_public_entry_guard_and_no_unwrapped_file_symbols(self):
        result=subprocess.run((str(self.exe),),input=payload(),stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        self.assertEqual((result.returncode,result.stderr),(0,b''))
        row=json.loads(result.stdout)
        type(self).last_model_output=result.stdout
        if struct.calcsize('P')==4 and sys.platform.startswith('linux'):
            self.assertEqual(row['profile'],'linux32-full-authority-syscall-model')
            self.assertEqual(row['positive_cases'],3);self.assertGreater(row['fault_positions'],30)
        else:
            self.assertEqual(row['profile'],'unsupported-word-size-refused');self.assertEqual(row['positive_cases'],0)
        self.assertEqual(row['authority_os_file_calls'],0);self.assertFalse(row['device_opened'])
        symbols=subprocess.check_output(('/usr/bin/nm','-u',str(self.exe)),text=True,stdin=subprocess.DEVNULL)
        forbidden=r'\b_?(open|openat|fstat|fstatat|stat|read|pread|close|fsync|uname|getuid|geteuid|getppid|clock_gettime)(?:@\S+)?$'
        self.assertFalse(any(re.search(forbidden,line) for line in symbols.splitlines()),symbols)

    def test_incomplete_model_input_fails_without_entering_authority(self):
        result=subprocess.run((str(self.exe),),input=payload()[:100],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        self.assertEqual(result.returncode,1);self.assertEqual(result.stdout,b'')


if __name__=='__main__':unittest.main()
