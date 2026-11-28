"""Integration of a trusted self-built native lab executable; no live provider.
Each scenario runs in a dedicated process. No fork is performed inside CPython.
A test timeout is a FAILURE, never a native resource-release receipt.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import unittest

CASES=('roundtrip','held','ack-not-exit','lease-blocks-write','stale-lease','foreign-lease',
       'lease-budget','bounds','stop-not-exit','reap-with-lease','stop-held','kill-child','interrupt',
       'wrong-thread','wrong-process','stolen-reap','reinit','readonly','stress','single-owner',
       'sequence-limit','killed-pending','reap-idempotent','uncertain-close')


class MappingIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        name=os.environ.get('M1136_MAPPED_TEST_BIN'); expected=os.environ.get('M1136_MAPPED_TEST_SHA256')
        if not name or not expected: raise RuntimeError('Explicit trusted M1136_MAPPED_TEST_BIN and SHA256 required')
        cls.binary=Path(name).resolve(); cls.expected=expected
        if hashlib.sha256(cls.binary.read_bytes()).hexdigest()!=expected: raise RuntimeError('Native lab executable changed')

    def scenario(self,name):
        self.assertIn(name,CASES)
        self.assertEqual(hashlib.sha256(self.binary.read_bytes()).hexdigest(),self.expected)
        p=subprocess.run([str(self.binary),name],capture_output=True,text=True,timeout=15)
        self.assertEqual(p.returncode,0,p.stdout+p.stderr)
        self.assertEqual(p.stderr,'')
        result=json.loads(p.stdout); self.assertEqual(result['case'],name)
        if name in ('stolen-reap','uncertain-close'):
            self.assertEqual((result['reaped'],result['disposed'],result['retained_until_process_exit']),(int(name=='uncertain-close'),0,1))
        else:
            self.assertEqual((result['reaped'],result['disposed'],result['retained_until_process_exit']),(1,1,0))
        return result

    def test_real_mapping_copy_bounds_and_200_generations(self):
        for name in ('roundtrip','bounds','stress'):
            with self.subTest(name=name): self.assertEqual(self.scenario(name)['iterations'],200 if name=='stress' else 1)
    def test_lease_tokens_budgets_and_single_owner(self):
        for name in ('lease-blocks-write','stale-lease','foreign-lease','lease-budget','single-owner','sequence-limit','reinit'):
            with self.subTest(name=name): self.scenario(name)
    def test_hold_shutdown_and_ack_are_not_exit(self):
        for name in ('held','ack-not-exit','stop-not-exit','stop-held'):
            with self.subTest(name=name): self.scenario(name)
    def test_waitpid_and_lease_barriers_are_both_required(self):
        for name in ('reap-with-lease','reap-idempotent','kill-child','killed-pending'):
            with self.subTest(name=name): self.scenario(name)
    def test_wrong_thread_and_process(self):
        for name in ('wrong-thread','wrong-process'):
            with self.subTest(name=name): self.scenario(name)
    def test_real_signal_interrupt_keeps_pending_failed(self):
        self.assertEqual(self.scenario('interrupt')['failed'],1)
    def test_parent_mapping_really_read_only(self):
        self.scenario('readonly')
    def test_echild_and_failed_close_never_guess_or_retry(self):
        self.scenario('stolen-reap'); self.scenario('uncertain-close')


if __name__=='__main__': unittest.main()
