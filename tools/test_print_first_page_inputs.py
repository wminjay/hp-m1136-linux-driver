"""Exercise the candidate byte check as a local C DATA test, never a backend."""
import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT/'driver_reimplementation/native'
BUNDLE = ROOT/'analysis/reimplementation/print-usb/first-paper/20261115-042641/candidate/bundle'


def run_check(work, *, sanitized=False):
    exe=Path(work)/('page-check-sanitized' if sanitized else 'page-check')
    if exe.exists():raise FileExistsError(exe)
    flags=['-fsanitize=address,undefined','-fno-sanitize-recover=all','-fno-omit-frame-pointer'] if sanitized else []
    cmd=['/usr/bin/cc','-std=c11','-D_POSIX_C_SOURCE=200809L','-O1','-Wall','-Wextra','-Werror',*flags,
         '-I',str(NATIVE),str(ROOT/'tools/test_print_first_page_inputs.c'),str(NATIVE/'print_first_page_inputs.c'),
         str(NATIVE/'print_usb_journal.c'),'-o',str(exe)]
    subprocess.run(cmd,check=True,stdin=subprocess.DEVNULL)
    assets=[]
    for name,pin in (('manifest.json','2dc06d8992cace8d331654711c02cd788f7c1f3e416b88f9b10ee21c07492b4d'),
                     ('offline-only.job','5fdd2ce82d546594c6ea2332176c30d5fe8803450bb4eb6627211ad3c8428623')):
        data=(BUNDLE/name).read_bytes()
        if hashlib.sha256(data).hexdigest()!=pin:raise ValueError('candidate asset changed')
        assets.append(data)
    return subprocess.run([str(exe)],input=b''.join(assets),check=True,stdout=subprocess.PIPE).stdout


class FixedAssets(unittest.TestCase):
    def test_native_candidate_and_mutations(self):
        with tempfile.TemporaryDirectory() as work:
            self.assertRegex(run_check(work),rb'^\d+ counted cases passed; fixed inputs only, no transport\n$')

if __name__=='__main__':unittest.main()
