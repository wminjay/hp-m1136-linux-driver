"""Broker context -> real decoder/controller; fake Windows effects and pthread I/O."""
from pathlib import Path
import json
import shutil
import struct
import subprocess
import tempfile
import unittest
from test_language_monitor_ipc import SOURCES as IPC_SOURCES, NATIVE, ROOT

SOURCES = (*IPC_SOURCES, 'status_message.c', 'status_controller.c')
CASES = ('normal','unicode','max','invalid','late','copy','replace','multi-binding',
         'disable','clear-job','other-job','broken-header','broken-payload',
         'short-context','overcount','timeout','cancel-pending','close-fail',
         'late-broken','late-cancel-pending','late-stop','late-stop-last',
         'concurrent','descriptor-free-fail')


class Context(unittest.TestCase):
    def scenarios(self, flags, cases=CASES):
        with tempfile.TemporaryDirectory(prefix='m1136-context-') as directory:
            exe = Path(directory)/'fixture'
            argv = [shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror',
                    '-DLM_TEST_API','-pthread','-ffp-contract=off',*flags,
                    '-I'+str(NATIVE),*(str(NATIVE/n) for n in SOURCES),
                    str(ROOT/'test_language_monitor_context.c'),'-o',str(exe)]
            result = subprocess.run(argv,capture_output=True,timeout=90)
            self.assertEqual(result.returncode,0,result.stderr.decode())
            for case in cases:
                with self.subTest(case=case):
                    result = subprocess.run([str(exe),case],capture_output=True,timeout=15)
                    self.assertEqual(result.returncode,0,result.stderr.decode())
                    self.assertFalse(result.stderr)
                    row = json.loads(result.stdout)
                    self.assertEqual(row['case'],case)
                    if 'body' in row:
                        port, printer = ('USB中001','打印机 "Demo"') if case=='unicode' else ('P'*259,'Q'*259) if case=='max' else ('USB001','Printer')
                        expected = (port+'\0'+printer+'\0').encode('utf-16le')+bytes(4)
                        self.assertEqual(bytes.fromhex(row['body']),expected)
                        self.assertEqual(bytes.fromhex(row['header']),struct.pack('<5I',0x534d4c5a,0,1,0x98765432,len(expected)))
                        self.assertEqual((row['queries'],row['shown']),(1,1))

    def test_optimized(self):
        self.scenarios(['-O2'])

    def test_sanitizers(self):
        self.scenarios(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])

    def test_thread_sanitizer(self):
        self.scenarios(['-O1','-fsanitize=thread'],('concurrent','multi-binding','late-cancel-pending','late-stop','late-stop-last'))


if __name__=='__main__':
    unittest.main()
