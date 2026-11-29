"""Fixed job exactly once, truthful counter outcomes and restore conditions."""
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from driver_reimplementation.print_copies_run import run,plan
from driver_reimplementation.management_protocol import PJL_REQUESTS
from driver_reimplementation.scanner_capture_files import encoded
from driver_reimplementation.scanner_transport import ClaimResult,ReadResult,WriteResult,CloseResult
from tools.print_copies_verify import verify

ROOT=Path(__file__).resolve().parent
JOB=(ROOT/'analysis/reimplementation/print-copies/candidate-v2/job.bin').read_bytes()
COLLATED=(ROOT/'analysis/reimplementation/print-collate-pi/job.bin').read_bytes()
CUPS_COLLATED=(ROOT/'analysis/reimplementation/print-cups-usb/job.bin').read_bytes()


class Fake:
    def __init__(self,mode,job):
        self.mode=mode;self.history=[];self.closed=False;self.possibly_inflight=False;self.response=b''
        self.job=job;self.delta=plan(job)['expected_counter_delta']
        self.count_queries=0;self.jobs=0
    def record(self,op,data=b'',count=-1,result=0,known=1):
        facts=dict(result=result,native_rc=0 if not result else -7,raw_count=count,count_known=known if op in ('read','write') else 0,
            claim_attempted=1,claimed=1,release_attempted=int(op=='close'),release_returned=int(op=='close'),release_rc=0,
            close_returned=int(op=='close'),exit_returned=int(op=='close'))
        self.history.append(SimpleNamespace(operation=op,result=result,native=facts,data=data))
    def claim(self,timeout):self.record('open');return ClaimResult(self,True)
    def write(self,handle,data,timeout):
        if data==self.job:
            self.jobs+=1
            if self.mode=='lost':self.possibly_inflight=True;raise KeyboardInterrupt('lost synthetic native return')
            if self.mode in ('partial','unknown'):
                self.record('write',count=17,result=6,known=int(self.mode=='partial'))
                return WriteResult(17 if self.mode=='partial' else None,error='timeout')
        elif data==PJL_REQUESTS['STATUS']:
            code=10023 if self.mode=='warming' else 10407
            self.response=('@PJL INFO STATUS\r\nCODE=%d\r\nONLINE=TRUE\r\n\x0c'%code).encode()
        elif data==PJL_REQUESTS['PAGECOUNT']:
            self.count_queries+=1;count=6000
            if self.count_queries>=3:count+=1 if self.mode=='one' or self.count_queries==3 else self.delta
            if self.mode=='unstable' and self.count_queries==2:count+=1
            self.response=('@PJL INFO PAGECOUNT\r\n%d\r\n\x0c'%count).encode()
        else:raise AssertionError('unreviewed outbound bytes')
        self.record('write',count=len(data));return WriteResult(len(data))
    def read(self,handle,size,timeout):
        data=self.response;self.response=b'';self.record('read',data=data,count=len(data));return ReadResult(data)
    def close(self,handle,timeout):self.closed=True;self.record('close');return CloseResult(True)


class Once(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.output=Path(self.temp.name)/'output'
    def perform(self,mode='normal',job=JOB):
        self.backend=Fake(mode,job)
        return run(self.output,job,lambda:self.backend,clock=lambda:0,sleep=lambda seconds:None)
    def check(self,result):return verify(self.output,encoded(result),b'',0 if result['counter_confirmed'] else 2,
        plan(self.backend.job),expected_ids=(os.getuid(),os.getgid()))
    def test_one_job_observed_increment_and_known_close(self):
        result=self.perform();self.assertEqual(self.backend.jobs,1);self.assertEqual(result['counter_delta'],2)
        self.assertTrue(result['counter_confirmed']);self.assertFalse(result['paper_verified'])
        self.assertEqual(self.check(result)['classification'],'two-copy-device-counter-confirmed')
    def test_one_count_never_becomes_two_or_an_automatic_extra_job(self):
        result=self.perform('one');self.assertEqual(self.backend.jobs,1);self.assertEqual(len(result['observations']),30)
        self.assertFalse(result['counter_confirmed']);self.assertEqual(result['counter_delta'],1)
        self.assertEqual(self.check(result)['classification'],'whole-fixed-job-closed-counter-unconfirmed')
    def test_warming_or_unstable_before_count_sends_no_job(self):
        for mode in ('warming','unstable'):
            self.output=Path(self.temp.name)/mode;result=self.perform(mode)
            self.assertEqual(self.backend.jobs,0);self.assertEqual(self.check(result)['classification'],'query-only-closed')
    def test_partial_or_unknown_print_count_cannot_restore_or_resume(self):
        for mode in ('partial','unknown'):
            self.output=Path(self.temp.name)/mode;result=self.perform(mode)
            self.assertEqual(self.backend.jobs,1);self.assertTrue(self.backend.closed)
            with self.assertRaises(ValueError):self.check(result)
    def test_lost_native_return_retains_context_and_refuses_restore(self):
        result=self.perform('lost');self.assertEqual(self.backend.jobs,1);self.assertFalse(self.backend.closed)
        self.assertTrue(result['context']['pending'])
        with self.assertRaises(ValueError):self.check(result)
    def test_job_or_receipt_tampering_rejected(self):
        with self.assertRaises(ValueError):plan(JOB+b'X')
        result=self.perform();(self.output/'after-count-01.response').write_bytes(b'changed')
        with self.assertRaises(ValueError):self.check(result)
    def test_collated_job_requires_six_count_and_only_one_write(self):
        result=self.perform(job=COLLATED)
        self.assertEqual(self.backend.jobs,1);self.assertEqual(result['counter_delta'],6)
        verdict=self.check(result)
        self.assertEqual(verdict['classification'],'collated-device-counter-confirmed')
        self.assertEqual(verdict['job_bytes_confirmed'],len(COLLATED));self.assertFalse(verdict['paper_verified'])
    def test_collated_short_count_and_changed_fixed_plan(self):
        result=self.perform('one',job=COLLATED)
        self.assertEqual(self.backend.jobs,1);self.assertEqual(len(result['observations']),60)
        self.assertEqual(self.check(result)['classification'],'whole-fixed-job-closed-counter-unconfirmed')
        with self.assertRaises(ValueError):plan(COLLATED[:-1]+bytes([COLLATED[-1]^1]))
    def test_cups_capture_requires_its_own_pinned_bytes(self):
        result=self.perform(job=CUPS_COLLATED)
        self.assertEqual(self.backend.jobs,1)
        self.assertEqual(result['counter_delta'],6)
        self.assertNotEqual(plan(CUPS_COLLATED)['job_sha256'],plan(COLLATED)['job_sha256'])
        self.assertEqual(self.check(result)['classification'],'collated-device-counter-confirmed')
        with self.assertRaises(ValueError):
            verify(self.output,encoded(result),b'',0,plan(COLLATED),expected_ids=(os.getuid(),os.getgid()))


if __name__=='__main__':unittest.main()
