"""Synthetic binary IPP only. No service endpoints, real queues or job data."""
from dataclasses import replace
import struct
import unittest
from driver_reimplementation import print_maintenance_ipp as m


def attr(tag,name,val):
    if isinstance(val,int):val=val.to_bytes(4,'big',signed=True)
    return struct.pack('>BH',tag,len(name))+name+struct.pack('>H',len(val))+val


def printer(name=b'HP_M1136',ptype=0,state=3,count=0,accept=b'\1'):
    return (b'\4'+attr(0x42,b'printer-name',name)+attr(0x23,b'printer-state',state)+attr(0x21,b'queued-job-count',count)+
            attr(0x22,b'printer-is-accepting-jobs',accept)+attr(0x23,b'printer-type',ptype))


def response(rid,groups):
    return (struct.pack('>BBHI',2,0,0,rid)+b'\1'+attr(0x47,b'attributes-charset',b'utf-8')+
            attr(0x48,b'attributes-natural-language',b'en')+b''.join(groups)+b'\3')


def inventory(rows,after=False):
    q=m.inventory_request(after=after);return m.Exchange(q,200,'application/ipp',response(34 if after else 1,rows))


def job(q,i,states):return m.Exchange(q,200,'application/ipp',response(2+i,[b'\2'+attr(0x23,b'job-state',s) for s in states]))


def global_jobs(states=()):
    return m.Exchange(m.server_jobs_request(),200,'application/ipp',response(35,[bytes([2])+attr(0x23,b'job-state',s) for s in states]))


def fixture(rows=None,states=((),())):
    rows=rows if rows is not None else [printer(),printer(b'OtherClass',1)];a=inventory(rows);queries=m.job_requests(a)
    jobs=tuple(job(q,i,st) for i,(q,st) in enumerate(zip(queries,states,strict=True)))
    return a,jobs,inventory(list(reversed(rows)),True)


class Scope(unittest.TestCase):
    def test_fixed_inventory_has_no_filter_or_pagination(self):
        first=m.inventory_request();last=m.inventory_request(after=True)
        self.assertEqual(first.resource,'/');self.assertEqual(first.body[:8],bytes.fromhex('0200400200000001'));self.assertEqual(first.body[8:],last.body[8:]);self.assertNotEqual(first.body[:8],last.body[:8])
        for k in (b'limit',b'printer-type-mask',b'printer-uri',b'first-printer-name',b'requesting-user-name',b'device-uri',b'job-name'):self.assertNotIn(k,first.body)
        # Four RFC continuation values, zero-length attribute name.
        self.assertEqual(first.body.count(b'\x44\x00\x00'),4)
    def test_class_and_regular_job_paths_false_my_jobs(self):
        a,j,_=fixture();self.assertEqual([e.request.resource for e in j],['/printers/HP_M1136','/classes/OtherClass'])
        for i,e in enumerate(j):
            q=e.request;self.assertEqual(q.body[:8],struct.pack('>BBHI',2,0,10,2+i));self.assertIn(b'ipp://localhost:631'+q.resource.encode(),q.body)
            self.assertIn(attr(0x22,b'my-jobs',b'\0'),q.body);self.assertIn(b'not-completed',q.body);self.assertNotIn(b'job-id',q.body);self.assertNotIn(b'job-originating-user-name',q.body)
    def test_refuse_empty_target_missing_class_target_and_duplicates(self):
        for rows in ([],[printer(b'Other')],[printer(ptype=1)],[printer(),printer(b'hp_m1136')],[printer(),printer()]):
            with self.subTest(rows=rows),self.assertRaises(ValueError):m.job_requests(inventory(rows))
    def test_names_do_not_become_foreign_urls_or_paths(self):
        for name in (b'',b'..',b'../x',b'//host',b'https://host',b'bad%2fpath',b'a?b',b'bad\r\n',b'non\xffascii'):
            with self.assertRaises(ValueError):m.job_requests(inventory([printer(),printer(name)]))

class Accounting(unittest.TestCase):
    def test_empty_means_only_visible_empty(self):
        v=m.reduce_queue_status(*fixture(),server=global_jobs());self.assertEqual(v['classification'],'no-work-reported-in-visible-scope');self.assertTrue(v['complete_visible_exchange_set']);self.assertEqual((v['validated_job_queries'],v['classes_before'],v['accepting_before']),(2,1,2));self.assertEqual(v['all_users_visibility'],'unverified');self.assertEqual(v['all_destinations_visibility'],'unverified');self.assertFalse(v['submit_permitted'])
    def test_all_four_nonterminal_states(self):
        rows=[printer(count=3),printer(b'OtherClass',1,count=1)];v=m.reduce_queue_status(*fixture(rows,((3,4,5),(6,))),server=global_jobs((3,4,5,6)));self.assertEqual(v['classification'],'reported-work');self.assertEqual(v['nonterminal_groups_observed'],4);self.assertTrue(v['complete_visible_exchange_set'])
    def test_processing_or_stopped_but_empty(self):
        for state,cl in ((4,'reported-work'),(5,'unknown')):
            v=m.reduce_queue_status(*fixture([printer(state=state)],((),)),server=global_jobs());self.assertEqual(v['classification'],cl);self.assertTrue(v['complete_visible_exchange_set'])
    def test_global_view_required_and_no_per_printer_standin(self):
        a,j,b=fixture()
        for server in (None,j[0],replace(global_jobs(),http_status=401)):
            v=m.reduce_queue_status(a,j,b,server);self.assertEqual(v['classification'],'unknown');self.assertFalse(v['complete_visible_exchange_set']);self.assertIsNone(v['server_nonterminal_groups'])
    def test_global_work_with_no_visible_destination_jobs(self):
        a,j,b=fixture();v=m.reduce_queue_status(a,j,b,global_jobs((4,)));self.assertEqual(v['classification'],'reported-work');self.assertEqual(v['server_nonterminal_groups'],1);self.assertEqual(v['nonterminal_groups_observed'],0);self.assertEqual(v['coverage_reason'],'server-and-destinations-disagree')
    def test_global_work_survives_invalid_inventory(self):
        a,j,b=fixture();v=m.reduce_queue_status(replace(a,http_status=403),j,b,global_jobs((5,)));self.assertEqual(v['classification'],'reported-work');self.assertFalse(v['complete_visible_exchange_set'])
    def test_no_false_global_empty_on_partial_transcript(self):
        a,j,b=fixture();v=m.reduce_queue_status(a,j[:1],b,global_jobs());self.assertEqual(v['classification'],'unknown');self.assertEqual(v['coverage_reason'],'missing-destination-exchange')
    def test_work_survives_later_missing_or_invalid_response(self):
        a,j,b=fixture([printer(count=1),printer(b'OtherClass',1)],((4,),()))
        for jobs in (j[:1],(j[0],replace(j[1],response=b'invalid'))):
            v=m.reduce_queue_status(a,jobs,b);self.assertEqual(v['classification'],'reported-work');self.assertEqual(v['nonterminal_groups_observed'],1);self.assertFalse(v['complete_visible_exchange_set'])
    def test_no_single_queue_shortcut(self):
        a,j,b=fixture()
        for bad in ((),j[:1],j[::-1],(j[0],j[0]),j+(j[1],),list(j)):
            v=m.reduce_queue_status(a,bad,b);self.assertEqual(v['classification'],'unknown');self.assertFalse(v['complete_visible_exchange_set'])
    def test_request_body_and_resource_binding(self):
        a,j,b=fixture();q=j[0].request
        for wrong in (m.Query('/jobs/',q.body),m.Query(q.resource,q.body.replace(b'not-completed',b'all')),m.Query(q.resource,q.body.replace(b'my-jobs\x00\x01\x00',b'my-jobs\x00\x01\x01')),m.Query(q.resource,q.body+b'\x00')):
            v=m.reduce_queue_status(a,(replace(j[0],request=wrong),j[1]),b);self.assertEqual(v['coverage_reason'],'request-scope-or-order')
    def test_filtered_denied_unsupported_and_success_warning(self):
        a,j,b=fixture();raw=j[0].response
        for ex in (replace(j[0],http_status=403),replace(j[0],media_type='text/html'),replace(j[0],response=raw[:2]+b'\x00\x01'+raw[4:]),replace(j[0],response=raw[:2]+b'\x04\x01'+raw[4:]),replace(j[0],response=raw[:-1]+b'\x05\x03')):
            self.assertEqual(m.reduce_queue_status(a,(ex,j[1]),b)['classification'],'unknown')
    def test_wrong_id_trailing_truncated_and_oversized(self):
        a,j,b=fixture();raw=j[0].response
        for v in (j[1].response,raw[:-1],raw+b'x',raw[:-1]+b'\x02\x03',raw+b'x'*m.MAX_BODY,raw.replace(b'utf-8',b'other'),b''):
            self.assertEqual(m.reduce_queue_status(a,(replace(j[0],response=v),j[1]),b)['classification'],'unknown')
    def test_every_truncation_of_inventory_is_unknown(self):
        a,j,b=fixture()
        for cut in range(len(a.response)):
            self.assertEqual(m.reduce_queue_status(replace(a,response=a.response[:cut]),j,b)['classification'],'unknown')
    def test_membership_or_state_changed_even_if_both_empty(self):
        a,j,b=fixture()
        for rows in ([printer()],[printer(),printer(b'OtherClass')],[printer(accept=b'\0'),printer(b'OtherClass',1)]):
            v=m.reduce_queue_status(a,j,inventory(rows,True));self.assertEqual(v['coverage_reason'],'destination-set-or-state-changed');self.assertEqual(v['classification'],'unknown')
    def test_visibility_count_disagrees(self):
        for c,st in ((1,()),(0,(4,))):
            v=m.reduce_queue_status(*fixture([printer(count=c)],(st,)));self.assertEqual(v['classification'],'reported-work');self.assertEqual(v['coverage_reason'],'queue-count-and-job-groups-disagree');self.assertFalse(v['complete_visible_exchange_set'])
    def test_terminal_wrong_tag_malformed_or_private_attribute(self):
        a,j,b=fixture();q=j[0].request
        for g in (b'\2'+attr(0x23,b'job-state',9),b'\2'+attr(0x21,b'job-state',3),b'\2'+attr(0x23,b'job-state',b'\3'),b'\2'+attr(0x42,b'job-name',b'personal-title'),b'\2'+attr(0x23,b'job-state',3)*2):
            v=m.reduce_queue_status(a,(replace(j[0],response=response(2,[g])),j[1]),b);self.assertEqual(v['classification'],'unknown');self.assertNotIn('personal-title',str(v))
    def test_destination_and_job_group_caps(self):
        with self.assertRaises(ValueError):m.job_requests(inventory([printer()]+[printer(str(i).encode()) for i in range(m.MAX_DEST)]))
        a,j,b=fixture();v=m.reduce_queue_status(a,(job(j[0].request,0,[3]*(m.MAX_JOB_GROUPS+1)),j[1]),b);self.assertEqual(v['coverage_reason'],'unexpected-or-too-many-groups')
    def test_optional_status_message_never_leaves_reducer(self):
        a,j,b=fixture();ex=j[0];v=m.reduce_queue_status(a,(replace(ex,response=ex.response[:-1]+attr(0x41,b'status-message',b'private-value')+b'\3'),j[1]),b,global_jobs());self.assertEqual(v['classification'],'no-work-reported-in-visible-scope');self.assertNotIn('private-value',str(v));self.assertNotIn('HP_M1136',str(v));self.assertNotIn('OtherClass',str(v))

if __name__=='__main__':unittest.main()
