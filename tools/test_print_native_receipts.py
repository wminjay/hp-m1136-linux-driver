"""Data-only native receipts. Synthetic failure streams are NOT native runs."""
import ast
from copy import deepcopy
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from driver_reimplementation import print_native_receipts as receipts
from driver_reimplementation.print_native_plan import inspect_native_journal, FRAME
BASE = ROOT/'analysis/reimplementation/print-usb/pi-v2-build/20261114-052202-412301/remote-evidence-reviewed/build-evidence'
CASES = ('complete','lost-bulk-return','lost-final-checkpoint','startup-sync-failure','partial-header','uncertain-log-close')
META = {'kind','operation','edge','offset','length','has_native_result','native_result','has_raw_count','raw_count',
        'candidate_result','audit_callbacks','audit_delivered'}


def fixture(case):
    prefix='example-'+case;caps=(BASE/prefix/'bundle/plan.bin').read_bytes()
    journal=(BASE/prefix/'registry'/(caps[168:200].hex()+'.pjt')).read_bytes()
    out=(BASE/(prefix+'.stdout')).read_bytes();err=(BASE/(prefix+'.stderr')).read_bytes()
    commands=json.loads((BASE/'report.json').read_bytes())['commands']
    command=next(c for c in commands if c['label']==prefix)
    if command['state']!='returned':raise AssertionError('No historical exit receipt')
    return caps,journal,out,err,command['exit']


def wire(caps,records):
    header=b'M1136J1\x00'+caps;chain=hashlib.sha256(header).digest();data=header+chain
    for index,r in enumerate(records):
        payload=(json.dumps(r,separators=(',',':'))+'\n').encode()
        prefix=struct.pack('>II',index,len(payload));chain=hashlib.sha256(chain+prefix+payload).digest()
        data+=prefix+chain+payload
    return data


def normalize(records):
    count=0
    for r in records:
        r['audit_delivered']=count
        if r['kind']=='event':count+=1
        r['audit_callbacks']=count
    return records


def append_event(records,state,op,edge,*,offset=0,length=0,result=0,raw=-1,candidate=-1):
    has=int(edge==1 and 1<=op<=14)
    records.append(dict(state,kind='event',operation=op,edge=edge,offset=offset,length=length,
                        has_native_result=has,native_result=result if has else 0,
                        has_raw_count=int(op==13 and edge==1),raw_count=raw if op==13 and edge==1 else -1,
                        candidate_result=candidate,audit_callbacks=len(records)+1,audit_delivered=len(records)))


def finish(records,size,code,*,release_rc=0,final_code=None,extra_cleanup=()):
    records=deepcopy(records);state={k:v for k,v in records[-1].items() if k not in META}
    returned={r['operation'] for r in records if r['edge']==1}
    clean=set(extra_cleanup)
    if state['claimed']:clean.add(14)
    if state['device_opened']:clean.add(15)
    if 4 in returned:clean.add(16)
    if 2 in returned:clean.add(17)
    if state['context_opened']:clean.add(18)
    for op in sorted(clean):
        append_event(records,state,op,0)
        if op==14:state.update(release_attempted=1,release_returned=1,release_rc=release_rc)
        elif op==15:state['close_returned']=1
        elif op==18:state['exit_returned']=1
        append_event(records,state,op,1,result=release_rc if op==14 else 0)
    append_event(records,state,19,1,length=size,candidate=code)
    count=len(records)
    records.append(dict(state,kind='function-returned',operation=-1,edge=-1,offset=0,length=0,
                        has_native_result=0,native_result=0,has_raw_count=0,raw_count=0,
                        candidate_result=code if final_code is None else final_code,
                        audit_callbacks=count,audit_delivered=count))
    return records


def normal_model(size):
    caps,raw,*_=fixture('complete');caps=bytearray(caps);struct.pack_into('>I',caps,12,size)
    caps[232:264]=hashlib.sha256(b'x'*size).digest();caps=bytes(caps)
    records=deepcopy(inspect_native_journal(raw)['records'][:25])
    for r in records:r['requested_bytes']=size
    records[0]['length']=size
    state={k:v for k,v in records[-1].items() if k not in META}
    for offset in range(0,size,65536):
        count=min(65536,size-offset);append_event(records,state,13,0,offset=offset,length=count)
        state.update(confirmed_bytes=offset+count,bulk_calls=state['bulk_calls']+1,last_requested=count,
                     last_raw_count=count,last_count_known=1,bulk_attempted=1,all_bytes_confirmed=int(offset+count==size))
        append_event(records,state,13,1,offset=offset,length=count,raw=count)
    return caps,finish(records,size,0)


class NativeReceiptTests(unittest.TestCase):
    def setUp(self):
        self.caps,self.data,self.out,self.err,self.code=fixture('complete')
        self.records=inspect_native_journal(self.data)['records'];self.size=struct.unpack_from('>I',self.caps,12)[0]

    def assess(self,records,**kw):return receipts.assess_native_receipts(self.caps,wire(self.caps,records),**kw)
    def reject(self,records):
        raw=wire(self.caps,normalize(records));self.assertTrue(inspect_native_journal(raw)['header_valid'])
        result=receipts.assess_native_receipts(self.caps,raw)
        self.assertEqual(result.classification,'rejected-trace-accounting');self.assertIsNotNone(result.trace.semantic_problem)
        return result

    def test_six_actual_pi_data_cases_separate_receipts(self):
        expected=('selected-normal-receipts-consistent','reported-audit-failure','reported-final-record-incomplete',
                  'reported-not-called','reported-not-called','reported-close-unknown')
        for case,label in zip(CASES,expected):
            with self.subTest(case=case):
                caps,raw,out,err,code=fixture(case)
                result=receipts.assess_native_receipts(caps,raw,stdout=out,stderr=err,reported_returncode=code)
                self.assertEqual(result.classification,label);self.assertIsNone(result.trace.semantic_problem)
                self.assertEqual(result.process.selected_receipt_issues,())
                self.assertFalse(result.safe_to_retry);self.assertFalse(result.execution_authorized)

    def test_function_return_is_not_checkpoint_or_close_success(self):
        for case in ('complete','lost-final-checkpoint','uncertain-log-close'):
            caps,raw,out,err,code=fixture(case)
            r=receipts.assess_native_receipts(caps,raw,stdout=out,stderr=err,reported_returncode=code)
            self.assertTrue(r.trace.accounting_complete);self.assertEqual(r.trace.function_return_result,0)
            self.assertEqual(r.trace.confirmed_bytes_recorded,self.size);self.assertFalse(r.durability_proven)
        caps,raw,out,err,code=fixture('lost-bulk-return')
        r=receipts.assess_native_receipts(caps,raw,stdout=out,stderr=err,reported_returncode=code)
        self.assertEqual(r.trace.bulk_return_records,1);self.assertEqual(r.trace.audit_delivered_in_last_record,26)
        self.assertIsNone(r.trace.function_return_result);self.assertEqual(r.trace.cleanup_return_records,())
        self.assertTrue(json.loads(out)['release_returned']) # Cleanup happened beyond the failed journal callback.

    def test_missing_external_receipts_never_fabricates_exit(self):
        r=receipts.assess_native_receipts(self.caps,self.data)
        self.assertEqual(r.classification,'native-return-record-only');self.assertIsNone(r.process.caller_reported_returncode)
        for kw in ({'stdout':self.out},{'stdout':self.out,'stderr':b''},{'reported_returncode':0}):
            self.assertEqual(receipts.assess_native_receipts(self.caps,self.data,**kw).classification,'native-return-record-only')

    def test_exit_candidate_differs_or_signal_is_separate(self):
        for code in (3,-9,255):
            r=receipts.assess_native_receipts(self.caps,self.data,stdout=self.out,stderr=b'',reported_returncode=code)
            self.assertEqual(r.classification,'reported-exit-differs-from-candidate');self.assertTrue(r.trace.accounting_complete)
            self.assertEqual(r.process.selected_receipt_issues,());self.assertFalse(r.process.exit_candidate_matches)
        r=receipts.assess_native_receipts(self.caps,self.data,stdout=self.out,stderr=b'bounded message',reported_returncode=0)
        self.assertEqual(r.classification,'stderr-present')

    def test_all_actual_frame_boundaries_are_consistent_prefixes(self):
        for n in range(len(self.records)+1):
            r=self.assess(self.records[:n]);self.assertIsNone(r.trace.semantic_problem)
            self.assertEqual(r.trace.accepted_records,n)
            self.assertEqual(r.trace.accounting_complete,n==len(self.records))
            self.assertFalse(r.no_device_activity_proven)

    def test_partial_headers_payloads_and_corrupt_chain_preserve_prefix(self):
        for cut in (0,7,319,320,321,359,len(self.data)-1):
            r=receipts.assess_native_receipts(self.caps,self.data[:cut]);self.assertFalse(r.trace.accounting_complete)
            self.assertIsNotNone(r.trace.structure_problem)
        bad=bytearray(self.data);bad[-1]^=1
        r=receipts.assess_native_receipts(self.caps,bytes(bad));self.assertEqual(r.trace.accepted_records,38)
        self.assertIsNone(r.trace.function_return_result)
        r=receipts.assess_native_receipts(self.caps,self.data+b'trailing');self.assertFalse(r.trace.accounting_complete)

    def test_capsule_binding_and_offline_profile(self):
        other=bytearray(self.caps);other[168]^=1
        r=receipts.assess_native_receipts(bytes(other),self.data)
        self.assertEqual(r.trace.semantic_problem,'capsule-header-mismatch');self.assertEqual(r.trace.accepted_records,0)
        other[8]=0
        with self.assertRaises(receipts.ReceiptFault):receipts.assess_native_receipts(bytes(other),self.data)
        for cap in (b'',bytearray(self.caps),self.caps[:-1]):
            with self.assertRaises(receipts.ReceiptFault):receipts.assess_native_receipts(cap,self.data)

    def test_input_types_sizes_and_returncode_bounds(self):
        for raw in (None,bytearray(self.data),memoryview(self.data),b'x'*(2*1024*1024+1)):
            with self.assertRaises(receipts.ReceiptFault):receipts.assess_native_receipts(self.caps,raw)
        for key,value in [('stdout',bytearray(self.out)),('stderr',b'x'*65537),('stdout',b'x'*65537),
                          ('reported_returncode',True),('reported_returncode',256),('reported_returncode',-256)]:
            with self.assertRaises(receipts.ReceiptFault):receipts.assess_native_receipts(self.caps,self.data,**{key:value})

    def test_rehashed_wrong_order_duplicate_and_missing_returns(self):
        for edit in ('return-first','swap','duplicate','missing-forward-return','missing-cleanup-return','after-end'):
            r=deepcopy(self.records)
            if edit=='return-first':del r[1]
            elif edit=='swap':r[3],r[5]=r[5],r[3]
            elif edit=='duplicate':r.insert(3,deepcopy(r[1]))
            elif edit=='missing-forward-return':del r[18]
            elif edit=='missing-cleanup-return':del r[28]
            else:r.insert(-1,deepcopy(r[1]))
            with self.subTest(edit=edit):self.reject(r)

    def test_rehashed_all_snapshot_fields_and_metadata_mutations(self):
        for index in (0,1,2,18,20,25,26,27,28,37,38):
            for field,value in self.records[index].items():
                if field in ('kind','operation','edge','device_print_verified'):continue
                altered=deepcopy(self.records);altered[index][field]=value+1
                # For malformed schema as well as semantic mismatches, never accept completion.
                result=self.assess(altered)
                self.assertFalse(result.trace.accounting_complete,(index,field))
                self.assertFalse(result.execution_authorized)

    def test_rejected_transition_does_not_contaminate_prefix_facts(self):
        r=deepcopy(self.records);r[26]['confirmed_bytes']+=1
        out=self.reject(r);self.assertEqual(out.trace.rejected_index,26)
        self.assertEqual(out.trace.confirmed_bytes_recorded,0);self.assertEqual(out.trace.bulk_return_records,0)
        self.assertEqual(out.trace.pending_operation,'bulk')

    def test_multichunk_and_maximum_job_accounting(self):
        for size in (1,65536,65537,131073,16*1024*1024):
            caps,records=normal_model(size);r=receipts.assess_native_receipts(caps,wire(caps,records))
            self.assertTrue(r.trace.accounting_complete);self.assertEqual(r.trace.confirmed_bytes_recorded,size)
            self.assertEqual(r.trace.bulk_return_records,(size+65535)//65536)

    def test_bulk_short_timeout_unknown_and_invalid_counts(self):
        for rc,count,known,total,error in [(0,0,True,0,10),(0,17,True,17,10),(-7,17,True,17,9),
                (-7,self.size,True,self.size,9),(-9,17,False,0,9),(0,-1,False,0,11),
                (0,self.size+1,False,0,11),(-7,-1,False,0,11),(-9,-1,False,0,9)]:
            prefix=deepcopy(self.records[:27]);last=prefix[-1]
            last.update(native_result=rc,native_rc=rc,raw_count=count,last_raw_count=count,
                        confirmed_bytes=total,last_count_known=int(known),uncertain_delivery=int(not known),
                        all_bytes_confirmed=int(total==self.size))
            result=self.assess(finish(prefix,self.size,error))
            self.assertTrue(result.trace.accounting_complete,(rc,count,result))
            self.assertEqual(result.trace.function_return_result,error)
            self.assertEqual(result.trace.confirmed_bytes_recorded,total)
            self.assertEqual(result.trace.uncertain_delivery_recorded,not known)

    def test_no_bulk_continuation_after_short_or_native_failure(self):
        prefix=deepcopy(self.records[:27]);prefix[-1].update(raw_count=17,last_raw_count=17,confirmed_bytes=17,all_bytes_confirmed=0)
        state={k:v for k,v in prefix[-1].items() if k not in META}
        append_event(prefix,state,13,0,offset=17,length=self.size-17)
        self.reject(prefix)

    def test_no_bulk_after_complete_and_offsets_are_exact(self):
        prefix=deepcopy(self.records[:27]);state={k:v for k,v in prefix[-1].items() if k not in META}
        append_event(prefix,state,13,0,offset=self.size,length=1);self.reject(prefix)
        for index,key in ((25,'offset'),(26,'length')):
            altered=deepcopy(self.records);altered[index][key]+=1;self.reject(altered)

    def test_claim_open_init_failures_and_historical_flags(self):
        for op,field in ((1,'context_opened'),(5,'device_opened'),(10,'claimed')):
            prefix=deepcopy(self.records[:2*op+1]);prefix[-1].update(native_result=-6,native_rc=-6)
            prefix[-1][field]=0
            if op==10:prefix[-1]['claim_rc']=-6
            result=self.assess(finish(prefix,self.size,9))
            self.assertTrue(result.trace.accounting_complete,result)
            self.assertNotIn(field,result.trace.historical_acquisitions)
        result=self.assess(self.records)
        self.assertIn('claimed',result.trace.historical_acquisitions)
        self.assertIn('release',result.trace.cleanup_return_records) # claimed never clears in the C report.
        self.assertFalse(result.cleanup_completeness_proven)

    def test_failed_acquisition_may_still_have_cleanup_pointer(self):
        prefix=deepcopy(self.records[:3]);prefix[-1].update(native_result=-6,native_rc=-6,context_opened=0)
        r=self.assess(finish(prefix,self.size,9,extra_cleanup=(18,)))
        self.assertTrue(r.trace.accounting_complete);self.assertEqual(r.trace.historical_acquisitions,())
        self.assertEqual(r.trace.cleanup_return_records,('exit',))

    def test_release_error_does_not_overwrite_prior_transport_failure(self):
        prefix=deepcopy(self.records[:27])
        self.assertTrue(self.assess(finish(prefix,self.size,12,release_rc=-9)).trace.accounting_complete)
        prefix[-1].update(native_result=-7,native_rc=-7)
        self.assertTrue(self.assess(finish(prefix,self.size,9,release_rc=-9)).trace.accounting_complete)
        self.reject(finish(prefix,self.size,12,release_rc=-9))

    def test_intent_can_be_vetoed_before_call_with_cleanup_afterwards(self):
        for op in (1,3,5,10,13):
            prefix=deepcopy(self.records[:2*op])
            result=self.assess(finish(prefix,self.size,6))
            self.assertTrue(result.trace.accounting_complete,(op,result))
            self.assertEqual(result.trace.unreturned_forward_intents,(receipts.OPERATIONS[op],))
            self.assertIsNone(result.trace.pending_operation);self.assertFalse(result.no_device_activity_proven)
        self.reject(finish(deepcopy(self.records[:26]),self.size,0))

    def test_cleanup_is_ordered_and_required_resources_not_skipped(self):
        for op in (14,15,16,17,18):
            altered=[deepcopy(r) for r in self.records if r['operation']!=op]
            self.reject(altered)
        altered=deepcopy(self.records);altered[27:31]=altered[29:31]+altered[27:29];self.reject(altered)

    def test_identity_transition_may_occur_between_serial_and_cleanup(self):
        prefix=deepcopy(self.records[:17]) # serial RETURN; identity flag not updated until validation completes
        records=finish(prefix,self.size,6)
        for r in records[len(prefix):]:r['identity_checked']=1
        result=self.assess(records);self.assertTrue(result.trace.accounting_complete,result)
        bad=deepcopy(self.records);bad[1]['identity_checked']=1;self.reject(bad)

    def test_descriptor_and_serial_return_counts_constrain_progress(self):
        for op,rc,error in ((2,0,7),(7,3,7),(8,0,7),(9,1,9),(12,0,8)):
            prefix=deepcopy(self.records[:2*op+1]);prefix[-1]['native_result']=rc
            prefix[-1]['native_rc']=rc if op==9 else 0
            result=self.assess(finish(prefix,self.size,error));self.assertTrue(result.trace.accounting_complete,(op,result))
            bad=deepcopy(self.records);bad[2*op]=prefix[-1];self.reject(bad)

    def test_end_candidate_and_actual_return_may_differ_after_budget_check(self):
        for code in (0,4,5,6):
            r=deepcopy(self.records);r[-1]['candidate_result']=code
            out=self.assess(r);self.assertTrue(out.trace.accounting_complete)
            self.assertEqual(out.trace.end_candidate,0);self.assertEqual(out.trace.function_return_result,code)
        for code in (9,12,14):
            r=deepcopy(self.records);r[-1]['candidate_result']=code;self.reject(r)

    def test_prebegin_return_profiles_without_fabricated_begin_or_usb(self):
        for code,pair in ((1,(0,0)),(2,(0,0)),(3,(1,1)),(4,(0,0)),(4,(1,1)),(5,(1,1)),(6,(1,1)),(13,(1,0)),(15,(0,0))):
            state={k:v for k,v in self.records[0].items() if k not in META};state.update(digest_checked=pair[0],digest_match=pair[1])
            frame=dict(state,kind='function-returned',operation=-1,edge=-1,offset=0,length=0,has_native_result=0,
                       native_result=0,has_raw_count=0,raw_count=0,candidate_result=code,audit_callbacks=0,audit_delivered=0)
            r=self.assess([frame]);self.assertTrue(r.trace.accounting_complete);self.assertEqual(r.trace.event_records,0)
            self.assertFalse(r.no_device_activity_proven)
        frame['candidate_result']=0;self.reject([frame])

    def test_stdout_schema_types_duplicates_and_unknown_fields(self):
        payloads=[b'',b'{',b'{"stage":1,"stage":2}',b'[]',b'NaN']
        base=json.loads(self.out)
        for key,value in [('transport_called',1),('audit_failed',False),('confirmed_bytes',True),('confirmed_bytes',1.5),
                          ('offline_test_build',False),('safe_to_retry',True),('unknown',0),('stage','transport')]:
            payloads.append(json.dumps({**base,key:value}).encode())
        for payload in payloads:
            r=receipts.assess_native_receipts(self.caps,self.data,stdout=payload)
            self.assertEqual(r.process.stdout_status,'invalid');self.assertEqual(r.classification,'receipt-disagreement')

    def test_stdout_terminal_disagreements_and_unverified_fault_counters(self):
        out=json.loads(self.out)
        for key,value in [('confirmed_bytes',self.size-1),('bulk_calls',0),('fake_claims',0),('fake_live_resources',1)]:
            r=receipts.assess_native_receipts(self.caps,self.data,stdout=json.dumps({**out,key:value}).encode())
            self.assertEqual(r.classification,'receipt-disagreement');self.assertTrue(r.trace.accounting_complete)
        out['test_write_calls']=1234
        r=receipts.assess_native_receipts(self.caps,self.data,stdout=json.dumps(out).encode(),stderr=b'',reported_returncode=0)
        self.assertEqual(r.classification,'selected-normal-receipts-consistent')
        self.assertIn('test_write_calls',r.process.unverified_test_counter_fields)

    def test_stdout_audit_and_checkpoint_accounting(self):
        out=json.loads(self.out)
        for changes in ({'audit_delivered':37},{'acknowledged_records':38},{'journal_close_uncertain':1},
                        {'journal_finished':0},{'exit_code_candidate':3},{'transport_result':'audit'},
                        {'journal_failed':1,'exit_code_candidate':3}):
            r=receipts.assess_native_receipts(self.caps,self.data,stdout=json.dumps({**out,**changes}).encode())
            self.assertEqual(r.classification,'receipt-disagreement')

    def test_prefix_never_limits_later_cleanup_but_counters_cannot_regress(self):
        caps,raw,out,err,code=fixture('lost-bulk-return');value=json.loads(out)
        r=receipts.assess_native_receipts(caps,raw,stdout=out,stderr=err,reported_returncode=code)
        self.assertEqual(r.process.selected_receipt_issues,());self.assertEqual(r.trace.cleanup_return_records,())
        value['confirmed_bytes']=0
        r=receipts.assess_native_receipts(caps,raw,stdout=json.dumps(value).encode())
        self.assertIn('stdout-below-prefix-confirmed_bytes',r.process.selected_receipt_issues)

    def test_claimed_finish_with_partial_journal_is_disagreement_not_retry(self):
        r=receipts.assess_native_receipts(self.caps,self.data[:-1],stdout=self.out,stderr=b'',reported_returncode=0)
        self.assertEqual(r.classification,'receipt-disagreement');self.assertFalse(r.safe_to_retry)
        self.assertIn('stdout-finished-without-matching-terminal',r.process.selected_receipt_issues)

    def test_stdout_not_called_placeholder_is_not_native_argument_return(self):
        for case in ('startup-sync-failure','partial-header'):
            caps,raw,out,err,code=fixture(case)
            r=receipts.assess_native_receipts(caps,raw,stdout=out,stderr=err,reported_returncode=code)
            self.assertEqual(r.process.transport_result_reported,'argument');self.assertIsNone(r.trace.function_return_result)
            self.assertFalse(r.no_device_activity_proven)

    def test_stdout_stage_and_cleanup_prerequisites_without_a_trace(self):
        caps,raw,out,*_=fixture('startup-sync-failure');base=json.loads(out)
        for changes in ({'stage':'inputs'}, {'journal_failed':0,'exit_code_candidate':2},
                        {'confirmed_bytes':1}, {'fake_closes':1}, {'close_returned':1}):
            r=receipts.assess_native_receipts(caps,b'',stdout=json.dumps({**base,**changes}).encode())
            self.assertEqual(r.process.stdout_status,'invalid');self.assertFalse(r.no_device_activity_proven)
        # A genuine pre-reservation error has no journal activity; argument is just a placeholder.
        base.update(stage='inputs',journal_created=0,journal_failed=0,exit_code_candidate=2,
                    test_write_calls=0,test_fsync_calls=0,test_close_calls=0)
        r=receipts.assess_native_receipts(caps,b'',stdout=json.dumps(base).encode(),stderr=b'',reported_returncode=2)
        self.assertEqual(r.classification,'reported-not-called');self.assertIsNone(r.trace.function_return_result)

    def test_selected_failure_receipts_and_partial_fault_counter_schema(self):
        prefix=deepcopy(self.records[:27]);prefix[-1].update(native_result=-7,native_rc=-7,raw_count=17,
            last_raw_count=17,confirmed_bytes=17,all_bytes_confirmed=0)
        records=finish(prefix,self.size,9);out=json.loads(self.out)
        out.update(transport_result='native',confirmed_bytes=17,exit_code_candidate=1)
        r=self.assess(records,stdout=json.dumps(out).encode(),stderr=b'',reported_returncode=1)
        self.assertEqual(r.classification,'selected-failure-receipts-consistent');self.assertFalse(r.safe_to_retry)
        del out['test_close_calls']
        self.assertEqual(self.assess(records,stdout=json.dumps(out).encode()).process.stdout_status,'invalid')

    def test_end_checkpoint_failure_keeps_candidate_separate_from_reported_audit_return(self):
        out=json.loads(self.out)
        out.update(transport_result='audit',audit_delivered=37,audit_failed=1,journal_failed=1,
                   journal_finished=0,acknowledged_records=37,exit_code_candidate=3)
        r=self.assess(self.records[:-1],stdout=json.dumps(out).encode(),stderr=b'',reported_returncode=3)
        self.assertEqual(r.classification,'reported-audit-failure')
        self.assertEqual(r.trace.end_candidate,0);self.assertIsNone(r.trace.function_return_result)
        self.assertEqual(r.trace.audit_delivered_in_last_record,37)
        self.assertFalse(r.trace.accounting_complete);self.assertFalse(r.durability_proven)

    def test_source_pins_are_fixed_and_results_are_only_diagnostics(self):
        for name,pin in receipts.SOURCE_PINS.items():
            self.assertEqual(hashlib.sha256((ROOT/'driver_reimplementation/native'/name).read_bytes()).hexdigest(),pin)
        with self.assertRaises(TypeError):receipts.SOURCE_PINS['other']='0'*64
        r=receipts.assess_native_receipts(self.caps,self.data,stdout=self.out,stderr=b'',reported_returncode=0)
        with self.assertRaises(AttributeError):r.classification='authorized'
        for key,value in asdict(r).items():
            if type(value) is bool:self.assertFalse(value,key)

    def test_no_io_process_network_or_assert_guards(self):
        import builtins,os,socket,subprocess
        with patch.object(builtins,'open',side_effect=AssertionError('file')),patch.object(os,'open',side_effect=AssertionError('fd')),\
             patch.object(socket,'socket',side_effect=AssertionError('network')),patch.object(subprocess,'Popen',side_effect=AssertionError('process')):
            self.assertTrue(receipts.assess_native_receipts(self.caps,self.data).trace.accounting_complete)
        source=(ROOT/'driver_reimplementation/print_native_receipts.py').read_text();tree=ast.parse(source,feature_version=(3,11))
        self.assertFalse(any(isinstance(n,ast.Assert) for n in ast.walk(tree)))
        imports={n.names[0].name for n in ast.walk(tree) if isinstance(n,ast.Import)}
        self.assertFalse(imports & {'os','socket','subprocess','ctypes','pathlib'})
        self.assertIs(type(self).fail,unittest.TestCase.fail)


if __name__=='__main__':unittest.main()
