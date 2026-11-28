"""Synthetic status XML only. No reads of previous personal scans."""
import unittest
from driver_reimplementation.print_maintenance_scanner import reduce_scanner_status as reduce

def xml(state='Idle',jobs=()):
    rows=''.join(f'<s:JobInfo><p:JobUri>private-value</p:JobUri><p:JobUuid>private-uuid</p:JobUuid><s:Age>0</s:Age><p:JobState>{v}</p:JobState><p:ImagesCompleted>1</p:ImagesCompleted><p:JobStateReasons><p:JobStateReason>reason</p:JobStateReason></p:JobStateReasons></s:JobInfo>' for v in jobs)
    return ("<?xml version='1.0' encoding='UTF-8'?>"+'<s:ScannerStatus xmlns:s="http://schemas.hp.com/imaging/escl/2011/05/03" xmlns:p="http://www.pwg.org/schemas/2010/12/sm">'+f'<p:Version>2.0</p:Version><p:State>{state}</p:State><s:Jobs>{rows}</s:Jobs></s:ScannerStatus>').encode()

class ReducerTests(unittest.TestCase):
    def test_empty_and_terminal_only(self):
        for jobs in ((),('Aborted','Completed','Canceled')):
            r=reduce(xml(jobs=jobs));self.assertEqual(r['classification'],'reported-idle-no-nonterminal-jobs');self.assertEqual(r['terminal_jobs'],len(jobs));self.assertFalse(r['submit_permitted']);self.assertNotIn('private',str(r))
    def test_idle_with_pending_or_processing_is_not_idle(self):
        r=reduce(xml(jobs=('Completed','Pending','Processing')));self.assertEqual(r['classification'],'reported-busy');self.assertEqual(r['nonterminal_jobs'],2)
    def test_processing_even_without_jobs(self):self.assertEqual(reduce(xml('Processing'))['classification'],'reported-busy')
    def test_unknown_new_states(self):
        for b in (xml('Stopped'),xml(jobs=('Completed','NewState'))):self.assertIsNone(reduce(b)['terminal_jobs']);self.assertEqual(reduce(b)['classification'],'unknown')
    def test_no_false_idle_on_missing_duplicate_unexpected_or_partial(self):
        b=xml();job=xml(jobs=('Completed',))
        for v in (b[:-1],b.replace(b'<s:Jobs></s:Jobs>',b''),b.replace(b'</p:State>',b'</p:State><p:State>Idle</p:State>'),job.replace(b'<p:JobState>Completed</p:JobState>',b''),job.replace(b'<s:JobInfo>',b'<s:JobInfo a="1">'),b.replace(b'<s:Jobs>',b'<s:Jobs><s:Other/>')):self.assertEqual(reduce(v)['classification'],'unknown')
    def test_nonprofile_envelope(self):
        b=xml()
        for v in (b'<!DOCTYPE x>'+b,b.replace(b'<s:Jobs>',b'<?hidden data?><s:Jobs>'),b.decode().encode('utf-16'),b'x'*65537,bytearray(b)):self.assertEqual(reduce(v)['classification'],'unknown')

if __name__=='__main__':unittest.main()
