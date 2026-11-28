import copy
import json
import struct
import unittest
from tools.scan_settings_root import native_result


def fixture(counts=(132,)):
    base=dict(result='ok',native_rc=0,raw_count=-1,count_known=0,claimed=1,
              release_returned=0,release_rc=0,close_returned=0,exit_returned=0)
    rows=[]
    def add(stage,**kw):rows.append(dict(base,stage=stage,**kw))
    add('open-intent');add('open-return');add('get-settings-write-intent')
    add('get-settings-write-return',raw_count=32,count_known=1)
    for count in counts:
        add('get-settings-read-intent');add('get-settings-read-return',raw_count=count,count_known=1)
    add('close-intent');add('close-return',release_returned=1,close_returned=1,exit_returned=1)
    raw=struct.pack('>8I',0x41535001,6,11,12,0,100,13,14)+bytes(range(100))
    return raw,rows


class QueryResult(unittest.TestCase):
    def assess(self,raw,rows,code=0):return native_result(raw,b'\n'.join(json.dumps(r).encode() for r in rows)+b'\n',code)
    def test_one_read_and_fragmented_reads_preserve_unknown_words(self):
        for counts in ((132,),(32,100),(0,32,100)):
            raw,rows=fixture(counts);r=self.assess(raw,rows)
            self.assertEqual(r['read_calls'],len(counts));self.assertEqual(r['header_words'][2:4],[11,12])
            self.assertEqual(struct.pack('>25I',*r['settings_words']),raw[32:]);self.assertFalse(r['scan_started'])
    def test_partial_extra_wrong_operation_and_wrong_length_are_rejected(self):
        raw,rows=fixture()
        for changed in (raw[:-1],raw+b'X',raw[:7]+b'\x07'+raw[8:],raw[:23]+b'\x63'+raw[24:]):
            with self.assertRaises(ValueError):self.assess(changed,rows)
    def test_nonzero_child_wait_does_not_become_success(self):
        raw,rows=fixture()
        with self.assertRaises(ValueError):self.assess(raw,rows,2)
    def test_timeout_partial_write_unknown_count_and_cleanup_failure(self):
        raw,rows=fixture()
        for index,key,value in ((3,'raw_count',31),(3,'count_known',0),(5,'native_rc',-7),(5,'raw_count',131),
                                (7,'release_returned',0),(7,'release_rc',-1),(7,'close_returned',0),(7,'exit_returned',0)):
            changed=copy.deepcopy(rows);changed[index][key]=value
            with self.assertRaises(ValueError):self.assess(raw,changed)
    def test_missing_or_reordered_records_do_not_authorize_restore(self):
        raw,rows=fixture()
        for changed in (rows[:-1],rows[:5]+rows[6:],rows[:4]+rows[5:6]+rows[4:5]+rows[6:]):
            with self.assertRaises(ValueError):self.assess(raw,changed)


if __name__=='__main__':unittest.main()
