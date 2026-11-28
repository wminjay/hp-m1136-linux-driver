"""Link-time no-USB failure fixture; never a production receipt or directory."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from driver_reimplementation import print_first_page_prelaunch as page
from driver_reimplementation.print_native_plan import inspect_native_journal
from driver_reimplementation.print_transport_outcome import assess_transport_outcome
from tools.test_print_first_page_inputs import BUNDLE, ROOT, NATIVE

class Transaction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=tempfile.TemporaryDirectory(); cls.addClassCleanup(tmp.cleanup)
        cls.exe=Path(tmp.name)/'failure-only'
        flags=['-fsanitize=address,undefined','-fno-sanitize-recover=all'] if getattr(cls,'sanitize',False) else []
        subprocess.run(['/usr/bin/cc','-std=c11','-D_POSIX_C_SOURCE=200809L','-Wall','-Wextra','-Werror','-O1',*flags,
                        '-I',str(NATIVE),str(ROOT/'tools/test_print_first_page_transaction.c'),
                        *(str(NATIVE/n) for n in ('print_first_page_transaction.c','print_first_page_handoff.c',
                          'print_first_page_inputs.c','print_usb_journal.c')),'-o',cls.exe],check=True)
        cls.m=(BUNDLE/'manifest.json').read_bytes(); cls.j=(BUNDLE/'offline-only.job').read_bytes()
        cls.fixed=page.VerifiedJob(cls.m,cls.j,page.MANIFEST,page.JOB,2807)

    def exercise(self,case,stage,rc):
        base=Path(self.enterContext(tempfile.TemporaryDirectory())); fd=os.open(base,os.O_RDONLY|os.O_DIRECTORY)
        self.addCleanup(os.close,fd)
        label=hashlib.sha256(b'NOT APPROVAL: integration failure fixture').digest()
        p=page._bind(self.fixed,fd,page.NativeTarget(1,23,(1,3),'000000000QHDAGR6PR1a',100,1000),label)
        leaf=base/(label.hex()+'.pjt')
        # Test-only consumer fixture; the record alone cannot assert a checkpoint return.
        if case!='no-seal':
            seal=base/page.ONCE;seal.write_bytes(p.record);seal.chmod(0o600)
        if case=='occupied': leaf.write_bytes(b'untouched')
        with tempfile.TemporaryFile() as inp,tempfile.TemporaryFile() as out,tempfile.TemporaryFile() as err:
            inp.write(p.capsule+self.m+(bytes(2807) if case=='wrong-job' else self.j));inp.seek(0)
            child=subprocess.Popen([self.exe,str(fd),case],pass_fds=(fd,),close_fds=True,stdin=inp,stdout=out,stderr=err)
            actual=child.wait();err.seek(0);stderr=err.read(); self.assertEqual((actual,stderr),(rc,b''));out.seek(0);stdout=out.read();r=json.loads(stdout)
        self.assertEqual((r['stage'],r['exit_code_candidate']),(stage,actual));self.assertIs(r['transport_called'],case=='return')
        self.assertIs(r['safe_to_retry'],False);self.assertIs(r['device_print_verified'],False)
        self.assertEqual(r['confirmed_bytes'],0);self.assertEqual(r['bulk_calls'],0)
        if case=='return':
            self.assertEqual((r['transport_result'],r['journal_created'],r['journal_finished'],r['acknowledged_records']),('platform',1,1,1))
            data=leaf.read_bytes();j=inspect_native_journal(data)
            self.assertEqual(j['plan_sha256'],hashlib.sha256(p.capsule).hexdigest());self.assertTrue(j['structurally_complete'])
            self.assertEqual([v['kind'] for v in j['records']],['function-returned'])
            result=assess_transport_outcome(p.capsule,data,stdout=stdout,stderr=stderr,parent_wait=actual)
            self.assertNotEqual(result.classification,'matching-host-return-reports-only');self.assertFalse(result.paper_verified)
        elif case=='occupied': self.assertEqual(leaf.read_bytes(),b'untouched')
        else:self.assertFalse(leaf.exists())

    def test_pre_stop(self): self.exercise('pre-stop','start',2)
    def test_missing_seal(self): self.exercise('no-seal','handoff',2)
    def test_wrong_actual_bytes(self): self.exercise('wrong-job','handoff',2)
    def test_admission_denied(self): self.exercise('deny','admission',2)
    def test_unrecognized_decision_is_denied(self): self.exercise('other-code','admission',2)
    def test_stop_during_admission(self): self.exercise('stop','admission',2)
    def test_job_changes_while_waiting(self): self.exercise('changed-job','recheck',2)
    def test_seal_disappears_while_waiting(self): self.exercise('lost-seal','recheck',2)
    def test_existing_journal(self): self.exercise('occupied','reservation',3)
    def test_failed_transport_returns_through_journal_and_stdout(self): self.exercise('return','return-record',1)

if __name__=='__main__':unittest.main()
