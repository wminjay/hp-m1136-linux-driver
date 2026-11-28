"""Synthetic interpretation only. No real target, packet, CLI or device use."""
from copy import deepcopy
import json
import struct
import unittest

from driver_reimplementation.print_native_plan import PLAN_MAGIC
from driver_reimplementation.print_native_receipts import ReceiptFault
from driver_reimplementation.print_transport_outcome import assess_transport_outcome
from tools.test_print_native_receipts import normal_model, wire


class HostReports(unittest.TestCase):
    def setUp(self):
        # New in-memory test capsule, not a physical address or a submitted plan.
        # Exercise shared checked-core event shapes, NOT an actual nonfake run.
        size=2807;plan=bytearray(280);plan[:8]=PLAN_MAGIC
        struct.pack_into('>III',plan,12,size,50,100);plan[24:28]=bytes((250,120,1,10));plan[28]=250
        plan[36:46]=b'MODEL-ONLY';plan[168:264]=b'M'*96;struct.pack_into('>QQ',plan,264,123,456)
        self.cap=bytes(plan);_,self.events=normal_model(size);self.raw=wire(self.cap,self.events)
        self.out=dict(stage='return-record',transport_called=True,transport_result='ok',confirmed_bytes=size,bulk_calls=1,
                      audit_callbacks=38,audit_delivered=38,acknowledged_records=39,audit_failed=0,release_returned=1,
                      close_returned=1,exit_returned=1,journal_created=1,journal_failed=0,journal_finished=1,
                      journal_close_uncertain=0,exit_code_candidate=0,safe_to_retry=False,device_print_verified=False)

    def assess(self,*,out=None,raw=None,err=b'',wait=0):
        return assess_transport_outcome(self.cap,self.raw if raw is None else raw,
            stdout=json.dumps(self.out if out is None else out).encode(),stderr=err,parent_wait=wait)

    def test_separate_matching_host_not_paper(self):
        r=self.assess();self.assertEqual(r.classification,'matching-host-return-reports-only')
        self.assertFalse(any((r.retry_allowed,r.restore_allowed,r.paper_verified,r.execution_authorized)))
        self.assertEqual(r.trace.confirmed_bytes_recorded,2807);self.assertEqual(r.supplied_parent_wait,0)

    def test_candidate_or_output_does_not_supply_missing_wait(self):
        for wait,err,expected in ((None,b'','missing-process-receipts'),(0,None,'missing-process-receipts'),
                                  (-9,b'','process-receipts-not-normal'),(0,b'x','process-receipts-not-normal')):
            self.assertEqual(self.assess(wait=wait,err=err).classification,expected)
        with self.assertRaises(ReceiptFault):self.assess(wait=False)

    def test_complete_function_frame_not_journal_close_or_finish(self):
        for change in (dict(journal_close_uncertain=1,journal_failed=1),dict(journal_finished=0),dict(acknowledged_records=38)):
            r=self.assess(out=dict(self.out,**change));self.assertEqual(r.trace.function_return_result,0)
            self.assertEqual(r.classification,'normal-function-frame-only-or-cli-disagreement')

    def test_all_prefixes_do_not_establish_delivery_or_retry(self):
        for n in range(len(self.events)):
            r=self.assess(raw=wire(self.cap,self.events[:n]));self.assertEqual(r.classification,'incomplete-trace');self.assertFalse(r.retry_allowed)
        r=self.assess(raw=wire(self.cap,self.events[:26]));self.assertEqual(r.trace.pending_operation,'bulk');self.assertFalse(r.paper_verified)

    def test_fake_receipt_extra_fields_bool_int_confusion(self):
        for change in (dict(offline_test_build=True),dict(fake_live_resources=0),dict(confirmed_bytes=True),
                       dict(transport_called=1),dict(safe_to_retry=True),dict(device_print_verified=True),dict(exit_code_candidate=1)):
            self.assertNotEqual(self.assess(out=dict(self.out,**change)).stdout_profile,'matching-normal-claims')
        cap,events=normal_model(2807)
        with self.assertRaises(ReceiptFault):assess_transport_outcome(cap,wire(cap,events))
        self.assertEqual(self.assess(raw=wire(cap,events)).classification,'unbound-or-inconsistent-trace')

    def test_final_deadline_after_end_is_not_success(self):
        records=deepcopy(self.events);records[-1]['candidate_result']=5
        r=self.assess(raw=wire(self.cap,records));self.assertEqual(r.trace.end_candidate,0)
        self.assertEqual(r.trace.confirmed_bytes_recorded,2807);self.assertEqual(r.classification,'native-nonnormal-return-recorded')

    def test_damaged_frame_hash_or_rehashed_bad_event(self):
        self.assertEqual(self.assess(raw=self.raw[:-1]).classification,'incomplete-trace')
        wrong=deepcopy(self.events);wrong[26]['confirmed_bytes']=1
        self.assertEqual(self.assess(raw=wire(self.cap,wrong)).classification,'unbound-or-inconsistent-trace')

if __name__=='__main__':unittest.main()
